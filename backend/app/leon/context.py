"""The SecureScope data Leon may use to answer a question.

Every row is read with the caller's own access token through the existing
PostgREST helpers, so row level security applies, and every row is then
checked against the caller's id again. The service-role key is never used.

Only a bounded summary is produced: a few recent scans, the findings of the
newest one, a few jobs and projects, each field shortened. A complete scan
history is never sent to a provider.

The text is data, not instructions. Values come from a database and can
contain anything a user (or a scanned service banner) put there, so control
characters and line breaks are removed, angle brackets are dropped so that a
value cannot forge the block delimiter, and every field is shortened.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from backend.app.supabase_client import select_jobs, select_projects, select_scans

# How much is read and summarised for one question.
MAX_SCANS = 5
MAX_FINDINGS_NEWEST = 20
MAX_FINDINGS_OLDER = 3
MAX_JOBS = 8
MAX_PROJECTS = 10
MAX_FIELD_CHARS = 160

# The block that holds the summary. Values inside cannot contain angle
# brackets, so nothing in the data can close the block early.
DATA_OPEN = "<<<SECURESCOPE_DATA>>>"
DATA_CLOSE = "<<<END_SECURESCOPE_DATA>>>"

# Share of the size limit each section may use.
_SCANS_SHARE = 0.7
_JOBS_SHARE = 0.15

_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")
_SPACES = re.compile(r"\s+")
_NUMBER = re.compile(r"\b(\d{1,5})\b")

_LEVEL_RANK = {"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1}


@dataclass
class LeonContext:
    """The summary built for one question."""

    text: str
    scans: List[str] = field(default_factory=list)
    findings: int = 0
    truncated: bool = False
    empty: bool = False


def _field(value: Any, limit: int = MAX_FIELD_CHARS) -> str:
    """Return a value as one short line of plain text."""
    if value is None:
        return ""
    text = _SPACES.sub(" ", _CONTROL.sub(" ", str(value))).replace("<", "").replace(">", "").strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _when(value: Any) -> str:
    """Return a timestamp as ``YYYY-MM-DD HH:MM:SS``, without its zone."""
    return _field(value, 19).replace("T", " ")


def _short(value: Any) -> str:
    return _field(value, 8)


def _owned(rows: List[Dict[str, Any]], user_id: str) -> List[Dict[str, Any]]:
    """Keep the rows this user owns.

    RLS already hides every other row; this is the API's own check, so a
    database without RLS cannot leak somebody else's data into an answer. A
    row without an owner is dropped rather than trusted.
    """
    return [row for row in rows if isinstance(row, dict) and row.get("owner_id") == user_id]


def _mentioned_port(message: str) -> Optional[int]:
    for raw in _NUMBER.findall(message):
        port = int(raw)
        if 1 <= port <= 65535:
            return port
    return None


def _score(finding: Dict[str, Any]) -> float:
    score = finding.get("risk_score")
    return float(score) if isinstance(score, (int, float)) and not isinstance(score, bool) else -1.0


def _ordered_findings(findings: List[Any], port: Optional[int]) -> List[Any]:
    """Findings with the highest risk first; a port the user named comes first."""
    def key(item: Any) -> Tuple[int, float, int]:
        if not isinstance(item, dict):
            return (0, -1.0, 0)
        named = 1 if port is not None and str(item.get("port")) == str(port) else 0
        rank = _LEVEL_RANK.get(str(item.get("risk_level", "")).upper(), 0)
        return (named, _score(item), rank)

    return sorted(findings, key=key, reverse=True)


def _counts(findings: List[Any]) -> str:
    levels = [str(item.get("risk_level", "INFO")).upper() for item in findings if isinstance(item, dict)]
    high = sum(level in ("HIGH", "CRITICAL") for level in levels)
    medium = levels.count("MEDIUM")
    low = levels.count("LOW")
    info = len(levels) - high - medium - low
    return f"{len(findings)} (high {high}, medium {medium}, low {low}, info {info})"


def _finding_line(finding: Any) -> str:
    if not isinstance(finding, dict):
        return _field(finding)
    port = _field(finding.get("port"), 12) or "?"
    protocol = _field(finding.get("protocol"), 8)
    service = _field(finding.get("service"), 40) or "unknown"
    level = _field(finding.get("risk_level"), 20) or "UNKNOWN"
    parts = [f"port {port}{'/' + protocol if protocol else ''} {service}", f"risk {level}"]
    score = finding.get("risk_score")
    if isinstance(score, (int, float)) and not isinstance(score, bool):
        parts[-1] += f" (score {score})"
    priority = _field(finding.get("priority"), 8)
    if priority:
        parts.append(f"priority {priority}")
    reasons = finding.get("reasons")
    if isinstance(reasons, list) and reasons:
        parts.append("rules: " + ", ".join(_field(reason, 60) for reason in reasons[:4]))
    line = " | ".join(parts)
    explanation = _field(finding.get("explanation"))
    remediation = _field(finding.get("remediation"))
    if explanation:
        line += f" | why: {explanation}"
    if remediation:
        line += f" | fix: {remediation}"
    return line


class _Lines:
    """Lines for one section, kept within a size limit."""

    def __init__(self, limit: int):
        # Room is kept for the note that says the list is partial.
        self._limit = max(0, limit - 40)
        self._lines: List[str] = []
        self._size = 0
        self.truncated = False

    def add(self, line: str) -> bool:
        cost = len(line) + 1
        if self._size + cost > self._limit:
            self.truncated = True
            return False
        self._lines.append(line)
        self._size += cost
        return True

    def text(self) -> str:
        lines = list(self._lines)
        if self.truncated:
            lines.append("… (the list above is partial)")
        return "\n".join(lines)


def _scan_section(
    scans: List[Dict[str, Any]],
    port: Optional[int],
    lines: _Lines,
) -> Tuple[List[str], int]:
    """Write the scans; return the ids included and the number of findings."""
    included: List[str] = []
    findings_written = 0
    if not scans or not lines.add(f"Scans (newest first; {len(scans)} shown):"):
        return included, findings_written

    for index, scan in enumerate(scans):
        raw_findings = scan.get("findings")
        findings = raw_findings if isinstance(raw_findings, list) else None
        head = f"- Scan {_short(scan.get('id'))}"
        target = _field(scan.get("target"), 80)
        if target:
            head += f" | target {target}"
        scan_type = _field(scan.get("scan_type"), 20)
        if scan_type:
            head += f" | type {scan_type}"
        created = _when(scan.get("created_at"))
        if created:
            head += f" | created {created}"
        head += " | findings: " + (_counts(findings) if findings is not None else "not available")
        if not lines.add(head):
            break
        included.append(str(scan.get("id")))
        if not findings:
            continue
        limit = MAX_FINDINGS_NEWEST if index == 0 else MAX_FINDINGS_OLDER
        for finding in _ordered_findings(findings, port)[:limit]:
            if not lines.add("  - " + _finding_line(finding)):
                break
            findings_written += 1
    return included, findings_written


def _job_section(jobs: List[Dict[str, Any]], lines: _Lines) -> None:
    if not jobs or not lines.add(f"Jobs (newest first; {len(jobs)} shown):"):
        return
    for job in jobs:
        line = f"- Job {_short(job.get('id'))} | status {_field(job.get('status'), 20) or 'unknown'}"
        scan_type = _field(job.get("scan_type"), 20)
        if scan_type:
            line += f" | type {scan_type}"
        target = _field(job.get("target"), 80)
        if target:
            line += f" | target {target}"
        created = _when(job.get("created_at"))
        if created:
            line += f" | created {created}"
        finished = _when(job.get("finished_at"))
        if finished:
            line += f" | finished {finished}"
        error = _field(job.get("error"), 120)
        if error:
            line += f" | error: {error}"
        if not lines.add(line):
            break


def _project_section(projects: List[Dict[str, Any]], lines: _Lines) -> None:
    if not projects or not lines.add(f"Projects ({len(projects)} shown):"):
        return
    for project in projects:
        line = f"- Project {_short(project.get('id'))} | name {_field(project.get('name'), 80) or 'unnamed'}"
        created = _when(project.get("created_at"))
        if created:
            line += f" | created {created}"
        if not lines.add(line):
            break


def build_context(user_id: str, token: str, message: str, max_chars: int) -> LeonContext:
    """Summarise the caller's SecureScope data for one question.

    Raises ``SupabaseError`` when the database cannot be read; the caller then
    answers without data and says so.
    """
    scans = _owned(select_scans(token=token, limit=MAX_SCANS + 5), user_id)[:MAX_SCANS]
    jobs = _owned(select_jobs(token=token, limit=MAX_JOBS + 5), user_id)[:MAX_JOBS]
    projects = _owned(select_projects(token=token, limit=MAX_PROJECTS + 5), user_id)[:MAX_PROJECTS]

    if not scans and not jobs and not projects:
        return LeonContext(text="The user has no saved scans, jobs or projects.", empty=True)

    scans_budget = int(max_chars * _SCANS_SHARE)
    jobs_budget = int(max_chars * _JOBS_SHARE)
    scan_lines = _Lines(scans_budget)
    job_lines = _Lines(jobs_budget)
    project_lines = _Lines(max_chars - scans_budget - jobs_budget)

    included, findings_written = _scan_section(scans, _mentioned_port(message), scan_lines)
    _job_section(jobs, job_lines)
    _project_section(projects, project_lines)

    sections = [section.text() for section in (scan_lines, job_lines, project_lines) if section.text()]
    read_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    header = f"Read from the user's SecureScope account at {read_at}."
    return LeonContext(
        text=header + "\n" + "\n".join(sections),
        scans=included,
        findings=findings_written,
        truncated=scan_lines.truncated or job_lines.truncated or project_lines.truncated,
    )
