import datetime
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional

from backend.app.supabase_client import select_scans
from backend.app.auth import get_current_user

router = APIRouter(prefix="/scans/{scan_id}/findings", tags=["findings"])

class FindingRead(BaseModel):
    # The exact fields depend on what the scanner returns; we keep it flexible.
    port: Optional[int] = None
    service: Optional[str] = None
    encrypted: Optional[bool] = None
    risk_level: Optional[str] = None
    severity: Optional[str] = None
    explanation: Optional[str] = None
    remediation: Optional[str] = None
    # Additional metadata can be captured via extra fields.
    class Config:
        extra = "allow"

def _get_scan_or_403(scan_id: int, current_user: dict) -> Dict[str, Any]:
    scans = select_scans(token=current_user["token"])
    scan = next((s for s in scans if s["id"] == scan_id), None)
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")
    if scan.get("owner_id") != current_user["id"] and current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Forbidden")
    return scan

@router.get("/", response_model=List[FindingRead])
def list_findings(scan_id: int, current_user: dict = Depends(get_current_user)):
    scan = _get_scan_or_403(scan_id, current_user)
    findings = scan.get("findings", [])
    return findings

@router.get("/{finding_idx}", response_model=FindingRead)
def get_finding(scan_id: int, finding_idx: int, current_user: dict = Depends(get_current_user)):
    """Retrieve a specific finding by its index in the scan's findings list.
    ``finding_idx`` is zero‑based. Returns 404 if out of range.
    """
    scan = _get_scan_or_403(scan_id, current_user)
    findings = scan.get("findings", [])
    if finding_idx < 0 or finding_idx >= len(findings):
        raise HTTPException(status_code=404, detail="Finding not found")
    return findings[finding_idx]
