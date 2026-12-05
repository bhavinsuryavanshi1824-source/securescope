"""Scan jobs: the API routes and the background worker that executes scans.

A job is one attempt to produce a scan. The scan endpoints create it in the
``queued`` state; the worker then moves it to ``running`` and finally to
``completed`` (with the stored scan) or ``failed`` (with the reason). Only the
worker advances a job; the only other status change is that an unfinished job
whose worker is gone is marked ``failed`` when it is next read.
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status

from .auth import get_current_user
from . import scan_limits
from .supabase_client import (
    SupabaseError,
    delete_job,
    insert_job,
    insert_scan,
    select_active_jobs,
    select_job,
    select_jobs,
    update_job,
)
from backend.risk_engine.engine import assess_finding
from backend.risk_engine.explanations import explain_finding
from backend.scanner.scanner import run_nmap_scan, validate_target

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/jobs", tags=["jobs"])

JOB_STATUSES = ("queued", "running", "completed", "failed")

# Nmap gives up after 90 seconds. A job that still says "running" long after
# it started was orphaned by a restart and is no longer executing. A job that
# is still "queued" that long after it was created lost the worker that was
# going to run it the same way.
STALE_JOB_SECONDS = 15 * 60
STALE_RUNNING_ERROR = "The scan worker stopped before this job finished."
STALE_QUEUED_ERROR = "The scan was queued but never started."

# A job is active from the moment it is queued until the worker records a
# result. Only these two states count towards a user's limit.
ACTIVE_STATUSES = ("queued", "running")

# Sample findings used by the demo scan. They are not real detections.
DEMO_FINDINGS = [
    {"port": 80, "service": "http", "encrypted": False},
    {"port": 443, "service": "https", "encrypted": True},
]

LOOPBACK_TARGETS = ("127.0.0.1", "::1")


def enrich_finding(finding: Dict[str, Any]) -> Dict[str, Any]:
    """Add risk assessment, explanation, remediation, and priority to a raw finding.

    The risk engine returns only the fields it scores, so the scanner's
    ``encrypted`` flag is carried over for the explanation and the report.
    """
    assessed = assess_finding(finding)
    if "encrypted" in finding:
        assessed["encrypted"] = finding["encrypted"]
    return explain_finding(assessed)


def build_summary(findings: List[Dict[str, Any]]) -> Dict[str, Any]:
    levels = [str(item.get("risk_level", "INFO")).upper() for item in findings]
    return {
        "total_findings": len(findings),
        "high": sum(level in ("HIGH", "CRITICAL") for level in levels),
        "medium": levels.count("MEDIUM"),
        "low": levels.count("LOW"),
        "info": sum(level in ("INFO", "INFORMATIONAL") for level in levels),
    }


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _loopback_target(target: str) -> str:
    """Re-check the target in the worker: only loopback is ever scanned."""
    validated = validate_target(target)
    if validated not in LOOPBACK_TARGETS:
        raise ValueError("Real scans are restricted to 127.0.0.1 or ::1.")
    return validated


def _failure_reason(exc: Exception) -> str:
    if isinstance(exc, (SupabaseError, RuntimeError, ValueError)):
        return str(exc)[:500]
    return f"Unexpected error: {type(exc).__name__}"


def _too_many_requests(detail: str, retry_after: int) -> HTTPException:
    """Return the 429 that refuses a scan request without creating a job."""
    return HTTPException(
        status_code=429,
        detail=detail,
        headers={"Retry-After": str(retry_after)},
    )


def _same_request(
    job: Dict[str, Any],
    kind: str,
    target: str,
    project_id: Optional[str],
) -> bool:
    """Tell whether an active job would run exactly the requested scan."""
    return (
        job.get("scan_type") == kind
        and job.get("target") == target
        and str(job.get("project_id")) == str(project_id)
    )


def _active_jobs(user_id: str, token: str) -> List[Dict[str, Any]]:
    """Return the caller's queued and running jobs, after failing stale ones.

    Stale jobs are failed first so that a job orphaned by a restart cannot
    keep its owner from starting new scans for the rest of its life.
    """
    own = [
        job
        for job in select_active_jobs(token=token)
        if job.get("owner_id") == user_id
    ]
    return [
        job
        for job in mark_stale_jobs(own, token=token)
        if job.get("status") in ACTIVE_STATUSES
    ]


def enqueue_scan(
    kind: str,
    target: str,
    project_id: Optional[str],
    token: str,
    background_tasks: BackgroundTasks,
    user_id: str,
) -> Dict[str, Any]:
    """Create a queued job and schedule the worker that will execute it.

    Refuses with 429, and creates nothing, when the user has sent too many
    scan requests, already has enough scans in progress, already has the same
    scan in progress, or the process is already running as many scans as it
    accepts. The limits are described in ``backend.app.scan_limits``.
    """
    try:
        scan_limits.check_rate_limit(user_id)
    except scan_limits.RateLimitExceeded as exc:
        raise _too_many_requests(
            "Too many scan requests. Please wait "
            f"{exc.retry_after} seconds before starting another scan.",
            exc.retry_after,
        ) from None

    # Counting and inserting must not interleave with another request from
    # the same user, or two requests could both pass the per-user limit.
    with scan_limits.user_lock(user_id):
        if not scan_limits.reserve_slot():
            raise _too_many_requests(
                "The scanner is busy with other scans. Please try again in a minute.",
                60,
            )
        try:
            active = _active_jobs(user_id, token)
            if any(_same_request(job, kind, target, project_id) for job in active):
                raise _too_many_requests(
                    "An identical scan is already in progress. "
                    "Wait for it to finish before starting another.",
                    30,
                )
            if len(active) >= scan_limits.MAX_ACTIVE_SCANS_PER_USER:
                raise _too_many_requests(
                    f"You already have {scan_limits.MAX_ACTIVE_SCANS_PER_USER} "
                    "scans in progress. Wait for one to finish before starting another.",
                    30,
                )
            job = insert_job(
                {
                    "scan_type": kind,
                    "target": target,
                    "project_id": project_id,
                    "status": "queued",
                },
                token=token,
            )
            background_tasks.add_task(run_scan_job, job["id"], kind, target, project_id, token)
        except Exception:
            # Nothing will run for this request, so the slot is free again.
            scan_limits.release_slot()
            raise
    return job


def run_scan_job(
    job_id: Any,
    kind: str,
    target: str,
    project_id: Optional[str],
    token: str,
) -> None:
    """Execute one scan, recording every state change on its job row.

    The process-wide scan slot taken by :func:`enqueue_scan` is released
    whatever happens here, including when the job row was deleted meanwhile.
    """
    try:
        update_job(str(job_id), {"status": "running", "started_at": _now()}, token=token)
        if kind == "demo":
            raw_findings = list(DEMO_FINDINGS)
        else:
            raw_findings = run_nmap_scan(_loopback_target(target))
        findings = [enrich_finding(finding) for finding in raw_findings]
        scan = insert_scan(
            {
                "target": target,
                "findings": findings,
                "summary": build_summary(findings),
                "project_id": project_id,
            },
            token=token,
        )
        update_job(
            str(job_id),
            {"status": "completed", "scan_id": scan["id"], "finished_at": _now()},
            token=token,
        )
    except Exception as exc:
        logger.warning("Scan job %s failed: %s", job_id, exc)
        try:
            update_job(
                str(job_id),
                {"status": "failed", "error": _failure_reason(exc), "finished_at": _now()},
                token=token,
            )
        except Exception:
            logger.exception("Could not record the failure of scan job %s", job_id)
    finally:
        scan_limits.release_slot()


def _parse_timestamp(value: Any) -> Optional[datetime]:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _stale_error(job: Dict[str, Any], cutoff: datetime) -> Optional[str]:
    """Return why an unfinished job is stale, or None while it may be alive.

    A scan itself takes at most 90 seconds, so an unfinished job that has not
    moved for ``STALE_JOB_SECONDS`` was orphaned by a restart. A job without a
    usable timestamp is never judged: it may be a row written before the
    timestamp columns existed.
    """
    status = job.get("status")
    if status == "running":
        # The worker writes started_at together with "running"; created_at
        # only covers a row that was written straight to "running".
        reference = _parse_timestamp(job.get("started_at")) or _parse_timestamp(
            job.get("created_at")
        )
        error = STALE_RUNNING_ERROR
    elif status == "queued":
        reference = _parse_timestamp(job.get("created_at"))
        error = STALE_QUEUED_ERROR
    else:
        return None
    return error if reference is not None and reference < cutoff else None


def mark_stale_jobs(jobs: List[Dict[str, Any]], token: str) -> List[Dict[str, Any]]:
    """Fail jobs that are still queued or running although their worker is gone.

    This assumes a single API process, which is how the application is run.
    Completed and failed jobs are returned untouched.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=STALE_JOB_SECONDS)
    result = []
    for job in jobs:
        error = _stale_error(job, cutoff)
        if error is not None:
            try:
                job = update_job(
                    str(job["id"]),
                    {
                        "status": "failed",
                        "error": error,
                        "finished_at": _now(),
                    },
                    token=token,
                )
            except SupabaseError:
                logger.warning("Could not mark stale job %s as failed", job.get("id"))
        result.append(job)
    return result


def _owned_job(job_id: str, current_user: dict) -> Dict[str, Any]:
    job = select_job(job_id, token=current_user["token"])
    if current_user.get("role") != "admin" and job.get("owner_id") != current_user["id"]:
        raise HTTPException(status_code=403, detail="Not authorized to view this job")
    return job


# The list answers with and without the trailing slash. A client that does
# not follow redirects (httpx and requests do not by default) would otherwise
# receive a 307 for /jobs and report it as a failure.
@router.get("", response_model=list[dict], include_in_schema=False)
@router.get("/", response_model=list[dict])
def list_jobs(current_user: dict = Depends(get_current_user)):
    jobs = select_jobs(token=current_user["token"])
    if current_user.get("role") != "admin":
        jobs = [job for job in jobs if job.get("owner_id") == current_user["id"]]
    return mark_stale_jobs(jobs, token=current_user["token"])


@router.get("/{job_id}", response_model=dict)
def get_job(job_id: str, current_user: dict = Depends(get_current_user)):
    job = _owned_job(job_id, current_user)
    return mark_stale_jobs([job], token=current_user["token"])[0]


@router.get("/status/{job_id}", response_model=dict)
def get_job_status(job_id: str, current_user: dict = Depends(get_current_user)):
    job = mark_stale_jobs([_owned_job(job_id, current_user)], token=current_user["token"])[0]
    return {
        "job_id": job["id"],
        "status": job.get("status"),
        "scan_id": job.get("scan_id"),
        "error": job.get("error"),
        "started_at": job.get("started_at"),
        "finished_at": job.get("finished_at"),
    }


@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_job_endpoint(job_id: str, current_user: dict = Depends(get_current_user)):
    job = _owned_job(job_id, current_user)
    delete_job(str(job["id"]), token=current_user["token"])
    return None
