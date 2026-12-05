from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.main import app

client = TestClient(app)


def test_home_endpoint():
    response = client.get("/")

    assert response.status_code == 200
    data = response.json()

    assert data["project"] == "SecureScope AI"
    assert data["status"] == "running"


def test_health_endpoint():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


def test_api_version_matches_the_version_file():
    version_file = Path(__file__).resolve().parents[2] / "VERSION"

    assert app.version == version_file.read_text(encoding="utf-8").strip()


def _iter_routes(routes):
    """Yield every route, including the ones inside included routers."""
    for route in routes:
        yield route
        nested = getattr(getattr(route, "original_router", None), "routes", None)
        if nested is None:
            nested = getattr(route, "routes", None)
        if nested:
            yield from _iter_routes(nested)


def _routes_for(path, method):
    return [
        route for route in _iter_routes(app.routes)
        if getattr(route, "path", None) == path
        and method in (getattr(route, "methods", None) or set())
    ]


def test_demo_scan_route_is_registered_once():
    assert len(_routes_for("/scans/demo", "POST")) == 1


def test_report_routes_are_registered_once():
    for path in ("/scans/{scan_id}/report.csv", "/scans/{scan_id}/report.pdf"):
        assert len(_routes_for(path, "GET")) == 1


def test_findings_routes_are_registered_once():
    for path in (
        "/scans/{scan_id}/findings/",
        "/scans/{scan_id}/findings/{finding_idx}",
    ):
        assert len(_routes_for(path, "GET")) == 1


def test_collection_routes_are_registered_once_with_and_without_the_slash():
    """Both spellings are real routes, so neither answers with a 307."""
    for path, method in (
        ("/jobs/", "GET"),
        ("/jobs", "GET"),
        ("/scans/", "GET"),
        ("/scans", "GET"),
        ("/api/projects/", "GET"),
        ("/api/projects", "GET"),
        ("/api/projects/", "POST"),
        ("/api/projects", "POST"),
        ("/scans/{scan_id}/findings/", "GET"),
        ("/scans/{scan_id}/findings", "GET"),
    ):
        assert len(_routes_for(path, method)) == 1, (path, method)
