from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict

from backend.app.auth import get_current_user
from backend.app.supabase_client import select_scan

router = APIRouter(prefix="/scans/{scan_id}/findings", tags=["findings"])


class FindingRead(BaseModel):
    """A finding as stored on its scan. Extra scanner fields are preserved."""

    model_config = ConfigDict(extra="allow")

    port: Optional[int] = None
    service: Optional[str] = None
    encrypted: Optional[bool] = None
    risk_level: Optional[str] = None
    risk_score: Optional[int] = None
    severity: Optional[str] = None
    priority: Optional[str] = None
    explanation: Optional[str] = None
    remediation: Optional[str] = None
    reasons: Optional[List[str]] = None


def _get_scan_or_403(scan_id: str, current_user: dict) -> Dict[str, Any]:
    scan = select_scan(scan_id, token=current_user["token"])
    if scan.get("owner_id") != current_user["id"] and current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Forbidden")
    return scan


def _findings_of(scan: Dict[str, Any]) -> List[Dict[str, Any]]:
    findings = scan.get("findings") or []
    if not isinstance(findings, list):
        return []
    return [finding for finding in findings if isinstance(finding, dict)]


# Answered with and without the trailing slash, so a client that does not
# follow redirects never has to deal with a 307 for .../findings.
@router.get("", response_model=List[FindingRead], include_in_schema=False)
@router.get("/", response_model=List[FindingRead])
def list_findings(scan_id: str, current_user: dict = Depends(get_current_user)):
    return _findings_of(_get_scan_or_403(scan_id, current_user))


@router.get("/{finding_idx}", response_model=FindingRead)
def get_finding(scan_id: str, finding_idx: int, current_user: dict = Depends(get_current_user)):
    """Retrieve a specific finding by its index in the scan's findings list.

    ``finding_idx`` is zero-based. Returns 404 if out of range.
    """
    findings = _findings_of(_get_scan_or_403(scan_id, current_user))
    if finding_idx < 0 or finding_idx >= len(findings):
        raise HTTPException(status_code=404, detail="Finding not found")
    return findings[finding_idx]
