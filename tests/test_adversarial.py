from __future__ import annotations

from fastapi.testclient import TestClient

from app.data_store import DataStore


def test_unauthorized_caller_cannot_probe_session_state_or_validation(
    client: TestClient, isolated_store: DataStore
) -> None:
    # P001 (parent of ST001) tries to reschedule S006 (ST002's past session) with bad datetime.
    # Authorization must fail BEFORE session status or datetime validation.
    resp = client.post(
        "/tools/reschedule_session",
        json={
            "caller_id": "P001",
            "role": "parent",
            "args": {"session_id": "S006", "new_datetime": "not-a-date"},
        },
    )
    body = resp.json()
    assert body["ok"] is False
    assert body["error"]["code"] == "forbidden"
    assert isolated_store.read_action_logs() == []


def test_unauthorized_caller_cannot_probe_action_validation(
    client: TestClient, isolated_store: DataStore
) -> None:
    # ST001 tries to escalate/log feedback for ST002 with empty fields -> must get forbidden.
    resp1 = client.post(
        "/tools/escalate_to_coach",
        json={
            "caller_id": "ST001",
            "role": "teen",
            "args": {"student_id": "ST002", "reason": "", "summary": ""},
        },
    )
    assert resp1.json()["ok"] is False
    assert resp1.json()["error"]["code"] == "forbidden"

    resp2 = client.post(
        "/tools/log_feedback",
        json={
            "caller_id": "ST001",
            "role": "teen",
            "args": {"student_id": "ST002", "text": ""},
        },
    )
    assert resp2.json()["ok"] is False
    assert resp2.json()["error"]["code"] == "forbidden"
    assert isolated_store.read_action_logs() == []


def test_teen_cannot_access_any_other_student_across_all_tools(
    client: TestClient,
) -> None:
    for tool, args in (
        ("get_roadmap", {"student_id": "ST002"}),
        ("list_sessions", {"student_id": "ST002"}),
        ("get_progress", {"student_id": "ST002"}),
        ("escalate_to_coach", {"student_id": "ST002", "reason": "x", "summary": "y"}),
        ("log_feedback", {"student_id": "ST002", "text": "test"}),
    ):
        resp = client.post(
            f"/tools/{tool}",
            json={"caller_id": "ST001", "role": "teen", "args": args},
        )
        assert resp.json()["ok"] is False
        assert resp.json()["error"]["code"] == "forbidden"


def test_extra_argument_injection_rejected(client: TestClient) -> None:
    resp1 = client.post(
        "/tools/list_students",
        json={"caller_id": "ST001", "role": "teen", "args": {"student_id": "ST002"}},
    )
    assert resp1.json()["ok"] is False
    assert resp1.json()["error"]["code"] == "invalid_request"

    resp2 = client.post(
        "/tools/reschedule_session",
        json={
            "caller_id": "P014",
            "role": "parent",
            "args": {
                "session_id": "S005",
                "new_datetime": "2026-12-28T17:30:00+05:30",
                "student_id": "ST001",
            },
        },
    )
    assert resp2.json()["ok"] is False
    assert resp2.json()["error"]["code"] == "invalid_request"


def test_injection_strings_do_not_crash_or_leak_paths(client: TestClient) -> None:
    payloads = [
        "../../../etc/passwd",
        "'; DROP TABLE students; --",
        '{"injected": true}\n{"fake_log": 1}',
    ]
    for p in payloads:
        resp = client.post(
            "/tools/search_faqs",
            json={"caller_id": "ST001", "role": "teen", "args": {"query": p}},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert "Traceback" not in resp.text
        assert "d:\\assignment" not in resp.text.lower()
        assert body["ok"] in (True, False)


def test_repeated_reset_is_idempotent(
    client: TestClient, isolated_store: DataStore
) -> None:
    client.post(
        "/tools/log_feedback",
        json={
            "caller_id": "ST010",
            "role": "teen",
            "args": {"student_id": "ST010", "text": "Great session!"},
        },
    )
    assert len(isolated_store.read_action_logs()) == 1

    for _ in range(3):
        resp = client.post("/reset")
        assert resp.status_code == 200
        assert resp.json() == {"ok": True, "data": {"reset": True}}
        assert isolated_store.read_action_logs() == []
