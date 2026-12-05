"""Helpers that drive the API the way the frontend does."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient


def create_project(client: TestClient, headers: dict[str, str], name: str) -> dict[str, Any]:
    response = client.post("/api/projects", json={"name": name}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def run_demo_scan(client: TestClient, headers: dict[str, str], **body: Any) -> dict[str, Any]:
    """Start a demo scan and return its job as the worker left it.

    The demo scan needs no Nmap and writes one scan with two sample findings.
    The test client runs the background worker before ``post`` returns, so the
    job is already finished when it is read back.
    """
    queued = client.post("/scans/demo", json=body or None, headers=headers)
    assert queued.status_code == 202, queued.text
    finished = client.get(f"/jobs/{queued.json()['id']}", headers=headers)
    assert finished.status_code == 200, finished.text
    job = finished.json()
    assert job["status"] == "completed", job
    return job
