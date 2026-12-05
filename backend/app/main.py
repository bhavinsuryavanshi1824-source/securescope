
import logging
import re

from fastapi import FastAPI, HTTPException, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

# backend.app.supabase_client loads .env on import, so it has to be imported
# before anything that reads the Supabase settings.
from backend.app.errors import supabase_http_error
from backend.app.leon.middleware import LeonBodyLimitMiddleware
from backend.app.supabase_client import SupabaseError, select_scan
from backend.reports.report_generator import generate_csv_report
from backend.reports.pdf_generator import generate_pdf_report

logger = logging.getLogger(__name__)


app = FastAPI(
    title="SecureScope AI",
    description=(
        "AI-Assisted Network Vulnerability Assessment "
        "and Security Reporting System"
    ),
    version="1.6.0",  # the value in the VERSION file; test_main.py checks it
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
from backend.app.routers.findings import router as findings_router
app.include_router(findings_router)
from backend.app.leon.router import router as leon_router
app.include_router(leon_router)

# Added before CORS so that the CORS middleware stays outermost and also adds
# its headers to a request the Leon body limit refuses.
app.add_middleware(LeonBodyLimitMiddleware)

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


@app.exception_handler(SupabaseError)
async def handle_supabase_error(request: Request, exc: SupabaseError) -> JSONResponse:
    """Return the HTTP status that matches a failed Supabase operation."""
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


_UNSAFE_FILENAME_CHARS = re.compile(r"[^A-Za-z0-9._-]")


def _safe_filename_part(value: object) -> str:
    """Return a value that is safe to embed in a Content-Disposition filename."""
    cleaned = _UNSAFE_FILENAME_CHARS.sub("_", str(value)).strip("._")
    return cleaned[:64] or "scan"


def find_saved_scan(scan_id: str, current_user: dict) -> dict:
    """Return the Supabase scan the caller is allowed to read.

    Mirrors GET /scans/{scan_id}: 404 when the scan is not visible to this
    user and 403 when it belongs to somebody else.
    """
    selected_scan = select_scan(scan_id, token=current_user["token"])

    if (
        selected_scan.get("owner_id") != current_user["id"]
        and current_user.get("role") != "admin"
    ):
        raise HTTPException(
            status_code=403,
            detail="Forbidden",
        )

    return selected_scan


def _scan_for_report(scan_id: str, current_user: dict) -> dict:
    """Return the scan a report is generated from, or a generic error.

    A failed lookup is answered with the status that matches it and a fixed
    message; the database's own wording is only written to the server log.
    """
    try:
        return find_saved_scan(scan_id, current_user)
    except SupabaseError as exc:
        raise supabase_http_error(exc, "report lookup", "Scan not found.") from exc


def _report_generation_failed(current_user: dict) -> HTTPException:
    """Log why a report could not be generated and answer without the reason.

    Must be called from inside the ``except`` block, so the log record
    carries the traceback.
    """
    logger.exception("Report generation failed for user %s", current_user.get("id"))
    return HTTPException(
        status_code=500,
        detail="Could not generate the report. Please try again.",
    )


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


@app.get("/scans/{scan_id}/report.csv")
def download_scan_report(scan_id: str, current_user: dict = Depends(get_current_user)):
    """Generate a CSV report for a saved scan."""
    selected_scan = _scan_for_report(scan_id, current_user)

    try:
        csv_report = generate_csv_report(
            selected_scan["target"],
            selected_scan["findings"],
        )
    except Exception as exc:
        raise _report_generation_failed(current_user) from exc

    filename = _safe_filename_part(selected_scan.get("id", scan_id))

    return Response(
        content=csv_report,
        media_type="text/csv",
        headers={
            "Content-Disposition": (
                f'attachment; filename="securescope-report-{filename}.csv"'
            )
        },
    )


@app.get("/scans/{scan_id}/report.pdf")
def download_scan_pdf(scan_id: str, current_user: dict = Depends(get_current_user)):
    """Generate and download a PDF report for a saved scan."""
    selected_scan = _scan_for_report(scan_id, current_user)

    try:
        pdf_bytes = generate_pdf_report(selected_scan)
    except Exception as exc:
        raise _report_generation_failed(current_user) from exc

    filename = _safe_filename_part(selected_scan.get("id", scan_id))

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="securescope-report-{filename}.pdf"'
            )
        },
    )
