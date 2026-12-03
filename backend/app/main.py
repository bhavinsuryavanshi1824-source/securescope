
from fastapi import FastAPI, HTTPException, Depends

from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel

from backend.app.database_extended import get_scans, save_scan
from backend.app.supabase_client import insert_scan
from backend.risk_engine.engine import assess_finding
from typing import Dict, Any
from backend.risk_engine.explanations import explain_finding
from backend.scanner.scanner import validate_target, run_nmap_scan
from backend.reports.report_generator import generate_csv_report
from backend.reports.pdf_generator import generate_pdf_report


app = FastAPI(
    title="SecureScope AI",
    description=(
        "AI-Assisted Network Vulnerability Assessment "
        "and Security Reporting System"
    ),
    version="1.0.0",
)

# Include authentication routes
from backend.app.auth import router as auth_router, get_current_user
from backend.app.jobs import router as jobs_router
app.include_router(auth_router)
app.include_router(jobs_router)
from backend.app.routers.scans import router as scans_router
app.include_router(scans_router)
from backend.app.routers.projects import router as projects_router
app.include_router(projects_router)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class RealScanRequest(BaseModel):
    target: str


def enrich_finding(finding: dict) -> dict:
    """Add risk assessment, explanation, remediation, and priority."""
    assessed = assess_finding(finding)
    return explain_finding(assessed)


def get_loopback_target(target: str) -> str:
    """Restrict real scans to loopback addresses."""
    try:
        validated_target = validate_target(target)
    except (ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid target: {exc}",
        ) from exc

    if validated_target not in ("127.0.0.1", "::1"):
        raise HTTPException(
            status_code=403,
            detail="Real scans are restricted to 127.0.0.1 or ::1.",
        )

    return validated_target


def build_summary(findings: list[dict]) -> dict:
    """Count findings by risk level."""
    levels = [
        str(item.get("risk_level", "INFO")).upper()
        for item in findings
    ]

    return {
        "total_findings": len(findings),
        "high": sum(
            level in ("HIGH", "CRITICAL") for level in levels
        ),
        "medium": levels.count("MEDIUM"),
        "low": levels.count("LOW"),
        "info": sum(
            level in ("INFO", "INFORMATIONAL") for level in levels
        ),
    }


def save_and_return_scan(target: str, findings: list[dict], owner_id: int | None = None) -> dict:
    """Save scan results (with optional owner) and return the scan details."""
    if owner_id is not None:
        scan_id = save_scan(target, findings, owner_id=owner_id)
    else:
        scan_id = save_scan(target, findings)
    return {
        "id": scan_id,
        "target": target,
        "findings": findings,
        "summary": build_summary(findings),
    }


def find_saved_scan(scan_id: int) -> dict:
    """Find a saved scan by ID."""
    scans = get_scans()

    selected_scan = next(
        (
            scan for scan in scans
            if str(scan.get("id")) == str(scan_id)
        ),
        None,
    )

    if selected_scan is None:
        raise HTTPException(
            status_code=404,
            detail="Scan not found",
        )

    return selected_scan


@app.get("/")
def root():
    return {
        "project": "SecureScope AI",
        "message": (
            "AI-Assisted Network Vulnerability Assessment "
            "and Security Reporting System"
        ),
        "status": "running",
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}


@app.post("/scans/demo")
def demo_scan(current_user: dict = Depends(get_current_user)):
    """Demo scan endpoint used in tests. Creates a static demo scan."""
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
# The original inline /scans handler has been removed to avoid route conflicts.










@app.get("/scans/{scan_id}/report.csv")
def download_scan_report(scan_id: int):
    """Generate a CSV report for a saved scan."""
    selected_scan = find_saved_scan(scan_id)

    try:
        return generate_csv_report(
            selected_scan["target"],
            selected_scan["findings"],
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Could not generate CSV report: {exc}",
        ) from exc


@app.get("/scans/{scan_id}/report.pdf")
def download_scan_pdf(scan_id: int):
    """Generate and download a PDF report for a saved scan."""
    selected_scan = find_saved_scan(scan_id)

    try:
        pdf_bytes = generate_pdf_report(selected_scan)

        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": (
                    f'attachment; filename="securescope-report-{scan_id}.pdf"'
                )
            },
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Could not generate PDF report: {exc}",
        ) from exc
