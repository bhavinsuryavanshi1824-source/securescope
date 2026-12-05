from typing import Any, Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, Body, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from backend.app.auth import get_current_user
from backend.app.jobs import enqueue_scan
from backend.app.supabase_client import (
    delete_jobs_for_scan,
    delete_scan as supabase_delete_scan,
    select_project,
    select_scan,
    select_scans,
    update_scan as supabase_update_scan,
)
from backend.scanner.scanner import validate_target

router = APIRouter(prefix="/scans", tags=["scans"])


class RealScanRequest(BaseModel):
    target: str = Field(..., description="Target IP or hostname for the real scan")
    project_id: Optional[str] = None


class DemoScanRequest(BaseModel):
    project_id: Optional[str] = None


class ScanUpdate(BaseModel):
    """The fields of a saved scan that can be changed."""

    target: Optional[str] = Field(default=None, min_length=1, max_length=255)
    project_id: Optional[str] = None


def get_loopback_target(target: str) -> str:
    """Validate that the target is a loopback address (127.0.0.1 or ::1)."""
    try:
        validated_target = validate_target(target)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=f"Invalid target: {exc}") from exc
    if validated_target not in ("127.0.0.1", "::1"):
        raise HTTPException(
            status_code=403,
            detail="Real scans are restricted to 127.0.0.1 or ::1.",
        )
    return validated_target


def _owned_scan(scan_id: str, current_user: dict) -> Dict[str, Any]:
    """Return the scan when the caller is allowed to use it."""
    scan = select_scan(scan_id, token=current_user["token"])
    if scan.get("owner_id") != current_user["id"] and current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Forbidden")
    return scan


def _resolve_project(project_id: Optional[str], current_user: dict) -> Optional[str]:
    """Check that the caller owns the project a scan is attached to."""
    if project_id is None:
        return None
    try:
        project = select_project(project_id, token=current_user["token"])
    except RuntimeError as exc:
        raise HTTPException(status_code=404, detail="Project not found") from exc
    if project.get("owner_id") != current_user["id"] and current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Forbidden")
    return str(project.get("id", project_id))


# Answered with and without the trailing slash, so a client that does not
# follow redirects never has to deal with a 307 for /scans.
@router.get("", response_model=List[Dict[str, Any]], include_in_schema=False)
@router.get("/", response_model=List[Dict[str, Any]])
def list_scans(
    project_id: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: dict = Depends(get_current_user),
):
    scans = select_scans(token=current_user["token"], project_id=project_id, limit=limit)
    if current_user.get("role") == "admin":
        return scans
    return [scan for scan in scans if scan.get("owner_id") == current_user["id"]]


@router.get("/{scan_id}", response_model=dict)
def get_scan(scan_id: str, current_user: dict = Depends(get_current_user)):
    return _owned_scan(scan_id, current_user)


@router.post("/demo", status_code=status.HTTP_202_ACCEPTED, response_model=dict)
def demo_scan(
    background_tasks: BackgroundTasks,
    payload: DemoScanRequest | None = Body(default=None),
    current_user: dict = Depends(get_current_user),
):
    """Queue a demo assessment and return its job."""
    project_id = _resolve_project(payload.project_id if payload else None, current_user)
    return enqueue_scan(
        "demo",
        "demo-target",
        project_id,
        current_user["token"],
        background_tasks,
        current_user["id"],
    )


@router.post("/real", status_code=status.HTTP_202_ACCEPTED, response_model=dict)
def real_scan(
    request: RealScanRequest,
    background_tasks: BackgroundTasks,
    current_user: dict = Depends(get_current_user),
):
    """Queue a scan of the local machine and return its job."""
    target = get_loopback_target(request.target)
    project_id = _resolve_project(request.project_id, current_user)
    return enqueue_scan(
        "real",
        target,
        project_id,
        current_user["token"],
        background_tasks,
        current_user["id"],
    )


@router.patch("/{scan_id}", response_model=dict)
def update_scan(
    scan_id: str,
    payload: ScanUpdate,
    current_user: dict = Depends(get_current_user),
):
    _owned_scan(scan_id, current_user)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=400, detail="No supported fields to update.")
    if "project_id" in changes:
        changes["project_id"] = _resolve_project(changes["project_id"], current_user)
    return supabase_update_scan(scan_id, changes, token=current_user["token"])


@router.delete("/{scan_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_scan(scan_id: str, current_user: dict = Depends(get_current_user)):
    scan = _owned_scan(scan_id, current_user)
    delete_jobs_for_scan(str(scan["id"]), token=current_user["token"])
    supabase_delete_scan(str(scan["id"]), token=current_user["token"])
    return None
