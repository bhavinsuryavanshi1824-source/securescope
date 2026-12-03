import datetime
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any

from backend.app.supabase_client import (
    insert_scan,
    select_scans,
    update_scan as supabase_update_scan,
    delete_scan as supabase_delete_scan,
)
from backend.app.auth import get_current_user
from backend.risk_engine.engine import assess_finding
from backend.risk_engine.explanations import explain_finding
from backend.scanner.scanner import validate_target, run_nmap_scan

router = APIRouter(prefix="/scans", tags=["scans"])

class RealScanRequest(BaseModel):
    target: str = Field(..., description="Target IP or hostname for the real scan")

def enrich_finding(finding: Dict[str, Any]) -> Dict[str, Any]:
    """Add risk assessment, explanation, remediation, and priority to a raw finding."""
    assessed = assess_finding(finding)
    return explain_finding(assessed)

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

def build_summary(findings: List[Dict[str, Any]]) -> Dict[str, Any]:
    levels = [str(item.get("risk_level", "INFO")).upper() for item in findings]
    return {
        "total_findings": len(findings),
        "high": sum(level in ("HIGH", "CRITICAL") for level in levels),
        "medium": levels.count("MEDIUM"),
        "low": levels.count("LOW"),
        "info": sum(level in ("INFO", "INFORMATIONAL") for level in levels),
    }

@router.get("/", response_model=List[Dict[str, Any]])
def list_scans(current_user: dict = Depends(get_current_user)):
    scans = select_scans(token=current_user["token"])
    if current_user.get("role") == "admin":
        return scans
    return [s for s in scans if s.get("owner_id") == current_user["id"]]

@router.get("/{scan_id}", response_model=dict)
def get_scan(scan_id: int, current_user: dict = Depends(get_current_user)):
    scans = select_scans(token=current_user["token"])
    scan = next((s for s in scans if s["id"] == scan_id), None)
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")
    if scan.get("owner_id") != current_user["id"] and current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Forbidden")
    return scan

@router.post("/demo")
def demo_scan(current_user: dict = Depends(get_current_user)):
    raw_findings = [
        {"port": 80, "service": "http", "encrypted": False},
        {"port": 443, "service": "https", "encrypted": True},
    ]
    findings = [enrich_finding(f) for f in raw_findings]
    payload = {
        "target": "demo-target",
        "findings": findings,
        "summary": build_summary(findings),
        "owner_id": current_user["id"],
    }
    return insert_scan(payload, token=current_user["token"])
    raw_findings = [
        {"port": 80, "service": "http", "encrypted": False},
        {"port": 443, "service": "https", "encrypted": True},
    ]
    findings = [enrich_finding(f) for f in raw_findings]
    payload = {
        "target": "demo-target",
        "findings": findings,
        "summary": build_summary(findings),
        "owner_id": current_user["id"],
    }
    return insert_scan(payload, token=current_user["token"])

@router.post("/real", response_model=dict)
def real_scan(request: RealScanRequest, current_user: dict = Depends(get_current_user)):
    target = get_loopback_target(request.target)
    try:
        raw_findings = run_nmap_scan(target)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    findings = [enrich_finding(f) for f in raw_findings]
    payload = {
        "target": target,
        "findings": findings,
        "summary": build_summary(findings),
        "owner_id": current_user["id"],
    }
    return insert_scan(payload, token=current_user["token"])

@router.patch("/{scan_id}", response_model=dict)
def update_scan(scan_id: int, payload: Dict[str, Any], current_user: dict = Depends(get_current_user)):
    scans = select_scans(token=current_user["token"])
    scan = next((s for s in scans if s["id"] == scan_id), None)
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")
    if scan.get("owner_id") != current_user["id"] and current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Forbidden")
    return supabase_update_scan(scan_id, payload, token=current_user["token"])

@router.delete("/{scan_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_scan(scan_id: int, current_user: dict = Depends(get_current_user)):
    scans = select_scans(token=current_user["token"])
    scan = next((s for s in scans if s["id"] == scan_id), None)
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")
    if scan.get("owner_id") != current_user["id"] and current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Forbidden")
    supabase_delete_scan(scan_id, token=current_user["token"])
    return None
