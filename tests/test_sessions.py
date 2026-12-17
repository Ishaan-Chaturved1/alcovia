from __future__ import annotations

from fastapi.testclient import TestClient


def test_list_upcoming_sessions_sorted(client: TestClient) -> None:
    resp = client.post(
        "/tools/list_sessions",
        json={
            "caller_id": "ST001",
            "role": "teen",
            "args": {"student_id": "ST001", "status": "upcoming"},
        },
    )
    body = resp.json()
    assert body["ok"] is True
    ids = [s["session_id"] for s in body["data"]["sessions"]]
    assert ids == ["S001", "S016"]
    assert all("internal_note" not in s for s in body["data"]["sessions"])


def test_utc_z_timezone_classified_correctly_against_meta_now(client: TestClient) -> None:
    """Guard against naive timestamp comparisons on UTC 'Z' sessions (S007, S008)."""
    # S007 is 2026-12-21T06:00:00Z = 2026-12-21T11:30:00+05:30 > meta now (10:00+05:30)
    resp = client.post(
        "/tools/list_sessions",
        json={
            "caller_id": "ST007",
            "role": "teen",
            "args": {"student_id": "ST007", "status": "upcoming"},
        },
    )
    ids = [s["session_id"] for s in resp.json()["data"]["sessions"]]
    assert "S007" in ids

    # S008 is 2026-12-20T12:30:00Z = 2026-12-20T18:00:00+05:30 < meta now
    resp2 = client.post(
        "/tools/list_sessions",
        json={
            "caller_id": "ST010",
            "role": "teen",
            "args": {"student_id": "ST010", "status": "past"},
        },
    )
    ids2 = [s["session_id"] for s in resp2.json()["data"]["sessions"]]
    assert "S008" in ids2


def test_stale_scheduled_session_s006_classified_as_past(client: TestClient) -> None:
    """Classify past sessions with stale 'scheduled' status (S006) as past using meta.json."""
    resp_up = client.post(
        "/tools/list_sessions",
        json={
            "caller_id": "ST002",
            "role": "teen",
            "args": {"student_id": "ST002", "status": "upcoming"},
        },
    )
    assert [s["session_id"] for s in resp_up.json()["data"]["sessions"]] == ["S020"]

    resp_past = client.post(
        "/tools/list_sessions",
        json={
            "caller_id": "ST002",
            "role": "teen",
            "args": {"student_id": "ST002", "status": "past"},
        },
    )
    past_ids = [s["session_id"] for s in resp_past.json()["data"]["sessions"]]
    assert "S006" in past_ids


def test_cancelled_session_excluded_from_upcoming(client: TestClient) -> None:
    # S009 is 2026-12-23 but status='cancelled'
    resp = client.post(
        "/tools/list_sessions",
        json={
            "caller_id": "ST004",
            "role": "teen",
            "args": {"student_id": "ST004", "status": "upcoming"},
        },
    )
    ids = [s["session_id"] for s in resp.json()["data"]["sessions"]]
    assert ids == ["S028"]


def test_duplicate_session_s057_deduplicated(client: TestClient) -> None:
    """Ensure duplicate session_id S057 in sessions.json is returned only once."""
    resp = client.post(
        "/tools/list_sessions",
        json={
            "caller_id": "ST012",
            "role": "teen",
            "args": {"student_id": "ST012"},
        },
    )
    ids = [s["session_id"] for s in resp.json()["data"]["sessions"]]
    assert ids.count("S057") == 1


def test_internal_note_hidden_from_parent_and_teen_visible_to_coach(client: TestClient) -> None:
    """Prevent sensitive internal_note (S012) from leaking to parents or teens."""
    # S012 has sensitive internal_note about parents arguing
    resp_parent = client.post(
        "/tools/list_sessions",
        json={
            "caller_id": "P006",
            "role": "parent",
            "args": {"student_id": "ST008", "status": "past"},
        },
    )
    for s in resp_parent.json()["data"]["sessions"]:
        assert "internal_note" not in s

    resp_coach = client.post(
        "/tools/list_sessions",
        json={
            "caller_id": "C01",
            "role": "coach",
            "args": {"student_id": "ST008", "status": "past"},
        },
    )
    s012 = next(s for s in resp_coach.json()["data"]["sessions"] if s["session_id"] == "S012")
    assert "Do not share with family" in s012["internal_note"]


def test_invalid_session_status_rejected(client: TestClient) -> None:
    resp = client.post(
        "/tools/list_sessions",
        json={
            "caller_id": "ST001",
            "role": "teen",
            "args": {"student_id": "ST001", "status": "cancelled"},
        },
    )
    assert resp.json()["ok"] is False
    assert resp.json()["error"]["code"] == "invalid_request"
