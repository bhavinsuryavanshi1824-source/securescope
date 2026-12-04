"""Report download tests: authentication, ownership, Supabase data and headers."""

import csv
import io
import logging

import pytest
from fastapi.testclient import TestClient

from backend.app.main import _safe_filename_part, app
from backend.app.supabase_client import SupabaseError
from backend.reports.report_generator import generate_csv_report, neutralise_formula
from tests.test_jwt_verification import create_token

client = TestClient(app)

SCAN = {
    "id": 7,
    "target": "127.0.0.1",
    "owner_id": "user-123",
    "created_at": "2026-01-01T00:00:00+00:00",
    "findings": [
        {
            "port": 23,
            "service": "telnet",
            "encrypted": False,
            "risk_level": "HIGH",
            "risk_score": 4,
            "reasons": ["Service commonly requiring careful access controls"],
            "explanation": "Telnet does not encrypt its session by default.",
            "remediation": "Disable Telnet where it is not required.",
            "priority": "P1",
        }
    ],
}


@pytest.fixture
def token():
    return create_token()


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _supabase_scans(monkeypatch, rows):
    """Serve ``rows`` from the Supabase scan lookup used by the report routes."""
    tokens = []

    def fake_select_scan(scan_id, token):
        tokens.append(token)
        for row in rows:
            if str(row.get("id")) == scan_id:
                return dict(row)
        raise SupabaseError("Scan not found", status_code=404)

    monkeypatch.setattr("backend.app.main.select_scan", fake_select_scan)
    return tokens


@pytest.mark.parametrize("report_type", ["csv", "pdf"])
def test_report_requires_authentication(report_type):
    response = client.get(f"/scans/7/report.{report_type}")

    assert response.status_code == 401


@pytest.mark.parametrize("report_type", ["csv", "pdf"])
def test_report_of_another_user_is_forbidden(monkeypatch, token, report_type):
    _supabase_scans(monkeypatch, [{**SCAN, "owner_id": "user-999"}])

    response = client.get(f"/scans/7/report.{report_type}", headers=_auth(token))

    assert response.status_code == 403


@pytest.mark.parametrize("report_type", ["csv", "pdf"])
def test_report_of_unknown_scan_is_not_found(monkeypatch, token, report_type):
    _supabase_scans(monkeypatch, [])

    response = client.get(f"/scans/7/report.{report_type}", headers=_auth(token))

    assert response.status_code == 404


def test_csv_report_is_a_csv_download(monkeypatch, token):
    tokens = _supabase_scans(monkeypatch, [SCAN])

    response = client.get("/scans/7/report.csv", headers=_auth(token))

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert response.headers["content-disposition"] == (
        'attachment; filename="securescope-report-7.csv"'
    )
    assert response.text == generate_csv_report(SCAN["target"], SCAN["findings"])
    # The scan is read from Supabase with the caller's own token.
    assert tokens == [token]


def test_pdf_report_is_a_pdf_download(monkeypatch, token):
    _supabase_scans(monkeypatch, [SCAN])

    response = client.get("/scans/7/report.pdf", headers=_auth(token))

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == (
        'attachment; filename="securescope-report-7.pdf"'
    )
    assert response.content.startswith(b"%PDF")


def test_report_accepts_a_uuid_scan_id(monkeypatch, token):
    scan = {**SCAN, "id": "0f3c2b1a-1111-2222-3333-444455556666"}
    _supabase_scans(monkeypatch, [scan])

    response = client.get(f"/scans/{scan['id']}/report.csv", headers=_auth(token))

    assert response.status_code == 200
    assert response.headers["content-disposition"] == (
        'attachment; filename="securescope-report-0f3c2b1a-1111-2222-3333-444455556666.csv"'
    )


def test_report_filename_is_sanitised(monkeypatch, token):
    scan = {**SCAN, "id": '7" ; name="x'}
    _supabase_scans(monkeypatch, [scan])

    response = client.get("/scans/7%22%20%3B%20name=%22x/report.csv", headers=_auth(token))

    assert response.status_code == 200
    assert response.headers["content-disposition"] == (
        'attachment; filename="securescope-report-7____name__x.csv"'
    )


def test_admin_may_download_another_users_report(monkeypatch):
    admin_token = create_token(payload_overrides={"sub": "admin-1", "role": "admin"})
    _supabase_scans(monkeypatch, [{**SCAN, "owner_id": "user-999"}])

    response = client.get("/scans/7/report.csv", headers=_auth(admin_token))

    assert response.status_code == 200


def test_report_reports_a_supabase_failure(monkeypatch, token):
    def unreachable(scan_id, token):
        raise SupabaseError("Unable to reach Supabase.", status_code=502)

    monkeypatch.setattr("backend.app.main.select_scan", unreachable)

    response = client.get("/scans/7/report.csv", headers=_auth(token))

    assert response.status_code == 502
    assert response.json() == {
        "detail": "The service is temporarily unavailable. Please try again."
    }


def test_csv_report_generation_failure_is_a_server_error(monkeypatch, token):
    _supabase_scans(monkeypatch, [{**SCAN, "findings": None}])

    response = client.get("/scans/7/report.csv", headers=_auth(token))

    assert response.status_code == 500
    assert response.json() == {"detail": "Could not generate the report. Please try again."}


def test_report_lookup_failure_hides_database_details(monkeypatch, token, caplog):
    def missing_column(scan_id, token):
        raise SupabaseError(
            "Could not find the 'summary' column of 'scans' in the schema cache (PGRST204)",
            status_code=400,
        )

    monkeypatch.setattr("backend.app.main.select_scan", missing_column)

    with caplog.at_level(logging.WARNING, logger="backend.app.errors"):
        response = client.get("/scans/7/report.csv", headers=_auth(token))

    assert response.status_code == 400
    assert response.json() == {
        "detail": "The request could not be processed. Please try again."
    }
    for leaked in ("summary", "scans", "schema", "PGRST204"):
        assert leaked not in response.text
    # The cause is kept in the server log.
    assert "PGRST204" in caplog.text


def test_report_lookup_of_a_missing_scan_stays_a_not_found(monkeypatch, token):
    def not_found(scan_id, token):
        raise SupabaseError("Scan not found", status_code=404)

    monkeypatch.setattr("backend.app.main.select_scan", not_found)

    response = client.get("/scans/7/report.pdf", headers=_auth(token))

    assert response.status_code == 404
    assert response.json() == {"detail": "Scan not found."}


@pytest.mark.parametrize(
    "report_type, generator",
    [("csv", "generate_csv_report"), ("pdf", "generate_pdf_report")],
)
def test_report_generation_failure_is_generic_and_logged(
    monkeypatch, token, caplog, report_type, generator
):
    _supabase_scans(monkeypatch, [SCAN])

    def broken(*args, **kwargs):
        raise RuntimeError("token=eyJhbGciOi at /srv/app/secret.db")

    monkeypatch.setattr(f"backend.app.main.{generator}", broken)

    with caplog.at_level(logging.ERROR, logger="backend.app.main"):
        response = client.get(f"/scans/7/report.{report_type}", headers=_auth(token))

    assert response.status_code == 500
    assert response.json() == {"detail": "Could not generate the report. Please try again."}
    for leaked in ("secret", "/srv/app", "eyJhbGciOi", "Traceback", "RuntimeError"):
        assert leaked not in response.text
    # The cause and the traceback are kept in the server log.
    assert "secret.db" in caplog.text
    assert "Traceback" in caplog.text


def test_safe_filename_part():
    assert _safe_filename_part(7) == "7"
    assert _safe_filename_part("0f3c2b1a-1111") == "0f3c2b1a-1111"
    assert _safe_filename_part('a"\r\nb: c') == "a___b__c"
    assert not _safe_filename_part("../etc/passwd").startswith(".")
    assert "/" not in _safe_filename_part("../etc/passwd")
    assert _safe_filename_part("") == "scan"
    assert _safe_filename_part("x" * 200) == "x" * 64


# --- CSV formula injection ---------------------------------------------------
# A cell that begins with =, +, - or @ (after whitespace and control
# characters) is run as a formula by spreadsheet software. Such a cell is
# written with a leading apostrophe, which spreadsheets read as text.

FORMULA_VALUES = [
    "=1+1",
    "+1",
    "-1+1",
    "@SUM(A1:A2)",
    "=cmd|' /C calc'!A0",
    '=HYPERLINK("http://example.test")',
    " =1+1",
    "\t=1+1",
    "\n@SUM(A1)",
    "\r\n+1",
    "\x00=1+1",
    "\ufeff=1+1",
    "\u200b=1+1",
    "  \t\n -2+3",
]

ORDINARY_VALUES = [
    "127.0.0.1",
    "::1",
    "http",
    "INFO",
    "a=b",
    "1+1",
    "x = 1",
    "telnet; -",
    "'=1+1",
    "",
    "   ",
    "\t\n",
]


def _csv_rows(text):
    return list(csv.reader(io.StringIO(text)))


@pytest.mark.parametrize("value", FORMULA_VALUES)
def test_formula_values_are_neutralised(value):
    assert neutralise_formula(value) == "'" + value


@pytest.mark.parametrize("value", ORDINARY_VALUES)
def test_ordinary_values_are_unchanged(value):
    assert neutralise_formula(value) == value


@pytest.mark.parametrize("value", [80, 443, 0, -1, 1.5, None, True])
def test_values_that_are_not_strings_are_unchanged(value):
    assert neutralise_formula(value) is value


def test_csv_report_keeps_its_ordinary_output():
    rows = _csv_rows(generate_csv_report(SCAN["target"], SCAN["findings"]))

    assert rows[0] == ["Target", "Port", "Service", "Risk Level", "Risk Score", "Reasons"]
    assert rows[1] == [
        "127.0.0.1",
        "23",
        "telnet",
        "HIGH",
        "4",
        "Service commonly requiring careful access controls",
    ]


def test_csv_report_neutralises_every_text_cell():
    finding = {
        "port": 80,
        "service": "@SUM(A1)",
        "risk_level": "+HIGH",
        "risk_score": -2,
        "reasons": ["=cmd|' /C calc'!A0", "Plain reason"],
    }

    rows = _csv_rows(generate_csv_report("=1+1", [finding]))

    assert rows[1] == [
        "'=1+1",
        "80",
        "'@SUM(A1)",
        "'+HIGH",
        "-2",
        "'=cmd|' /C calc'!A0; Plain reason",
    ]


def test_csv_download_neutralises_a_formula_target(monkeypatch, token):
    target = '=HYPERLINK("http://example.test")'
    _supabase_scans(monkeypatch, [{**SCAN, "target": target}])

    response = client.get("/scans/7/report.csv", headers=_auth(token))

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert response.headers["content-disposition"] == (
        'attachment; filename="securescope-report-7.csv"'
    )
    rows = _csv_rows(response.text)
    assert rows[1][0] == "'" + target
    # No cell of the data row starts a formula.
    assert not any(cell[:1] in ("=", "+", "@") for cell in rows[1])
