from __future__ import annotations

from fastapi.testclient import TestClient


def test_get_progress_inclusive_boundaries(client: TestClient) -> None:
    resp = client.post(
        "/tools/get_progress",
        json={
            "caller_id": "P012",
            "role": "parent",
            "args": {
                "student_id": "ST012",
                "from": "2026-11-06",
                "to": "2026-12-10",
            },
        },
    )
    body = resp.json()
    assert body["ok"] is True
    assert [e["log_id"] for e in body["data"]["entries"]] == ["L045", "L046", "L047"]


def test_get_progress_handles_lowercase_student_id_l010(client: TestClient) -> None:
    """Normalize lowercase student_id ('st003' on L010) so progress entries are not dropped."""
    resp = client.post(
        "/tools/get_progress",
        json={
            "caller_id": "ST003",
            "role": "teen",
            "args": {"student_id": "ST003"},
        },
    )
    ids = [e["log_id"] for e in resp.json()["data"]["entries"]]
    assert ids == ["L010", "L009", "L011", "L012"]
    assert all(e["student_id"] == "ST003" for e in resp.json()["data"]["entries"])


def test_get_progress_parses_dd_mm_yyyy_dates(client: TestClient) -> None:
    """Parse DD/MM/YYYY progress dates (L006, L023, L042) alongside ISO YYYY-MM-DD."""
    # ST002 has L006 with date "17/12/2026"
    resp = client.post(
        "/tools/get_progress",
        json={
            "caller_id": "ST002",
            "role": "teen",
            "args": {"student_id": "ST002", "from": "2026-12-01"},
        },
    )
    entries = resp.json()["data"]["entries"]
    assert [e["log_id"] for e in entries] == ["L005", "L006", "L057"]
    assert entries[1]["date"] == "2026-12-17"


def test_get_progress_empty_range_and_no_logs_student(client: TestClient) -> None:
    resp = client.post(
        "/tools/get_progress",
        json={
            "caller_id": "ST015",
            "role": "teen",
            "args": {"student_id": "ST015"},
        },
    )
    assert resp.json()["ok"] is True
    assert resp.json()["data"]["entries"] == []

    resp2 = client.post(
        "/tools/get_progress",
        json={
            "caller_id": "ST001",
            "role": "teen",
            "args": {"student_id": "ST001", "from": "2026-01-01", "to": "2026-02-01"},
        },
    )
    assert resp2.json()["ok"] is True
    assert resp2.json()["data"]["entries"] == []


def test_get_progress_reversed_or_malformed_dates_rejected(client: TestClient) -> None:
    resp = client.post(
        "/tools/get_progress",
        json={
            "caller_id": "ST001",
            "role": "teen",
            "args": {"student_id": "ST001", "from": "2026-12-10", "to": "2026-11-01"},
        },
    )
    assert resp.json()["ok"] is False
    assert resp.json()["error"]["code"] == "invalid_request"

    resp2 = client.post(
        "/tools/get_progress",
        json={
            "caller_id": "ST001",
            "role": "teen",
            "args": {"student_id": "ST001", "from": "17-12-2026"},
        },
    )
    assert resp2.json()["ok"] is False
    assert resp2.json()["error"]["code"] == "invalid_request"
