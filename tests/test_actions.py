from __future__ import annotations

from fastapi.testclient import TestClient

from app.data_store import DataStore


def test_reschedule_persist_list_and_reset_cycle(
    client: TestClient, isolated_store: DataStore
) -> None:
    # 1. Reschedule S005 (ST014) as parent P014
    resp = client.post(
        "/tools/reschedule_session",
        json={
            "caller_id": "P014",
            "role": "parent",
            "args": {
                "session_id": "S005",
                "new_datetime": "2026-12-28T17:30:00+05:30",
            },
        },
    )
    assert resp.json()["ok"] is True
    assert resp.json()["data"]["session"]["start"] == "2026-12-28T17:30:00+05:30"

    # 2. Sequential list_sessions reflects the updated datetime
    list_resp = client.post(
        "/tools/list_sessions",
        json={
            "caller_id": "P014",
            "role": "parent",
            "args": {"student_id": "ST014", "status": "upcoming"},
        },
    )
    s005 = next(
        s for s in list_resp.json()["data"]["sessions"] if s["session_id"] == "S005"
    )
    assert s005["start"] == "2026-12-28T17:30:00+05:30"

    # 3. Action was logged
    logs = isolated_store.read_action_logs()
    assert len(logs) == 1
    assert logs[0]["action"] == "reschedule_session"
    assert logs[0]["session_id"] == "S005"

    # 4. Reset restores original datetime and clears action log
    reset_resp = client.post("/reset")
    assert reset_resp.json()["ok"] is True
    assert isolated_store.read_action_logs() == []

    list_after = client.post(
        "/tools/list_sessions",
        json={
            "caller_id": "P014",
            "role": "parent",
            "args": {"student_id": "ST014", "status": "upcoming"},
        },
    )
    s005_after = next(
        s for s in list_after.json()["data"]["sessions"] if s["session_id"] == "S005"
    )
    assert s005_after["start"] == "2026-12-29T16:30:00+05:30"


def test_reschedule_failure_cases_do_not_modify_data(
    client: TestClient, isolated_store: DataStore
) -> None:
    cases = [
        # Nonexistent session
        ("P014", "parent", "S999", "2026-12-28T17:30:00+05:30", "not_found"),
        # Another student's session
        ("P001", "parent", "S005", "2026-12-28T17:30:00+05:30", "forbidden"),
        # Past session with stale 'scheduled' status (S006)
        ("P002", "parent", "S006", "2026-12-28T17:30:00+05:30", "invalid_request"),
        # Completed session (S008)
        ("P010", "parent", "S008", "2026-12-28T17:30:00+05:30", "invalid_request"),
        # Cancelled session (S009)
        ("P005", "parent", "S009", "2026-12-28T17:30:00+05:30", "invalid_request"),
        # Missing timezone
        ("P014", "parent", "S005", "2026-12-28T17:30:00", "invalid_request"),
        # Past target datetime
        ("P014", "parent", "S005", "2026-12-10T17:30:00+05:30", "invalid_request"),
        # Unchanged datetime
        ("P014", "parent", "S005", "2026-12-29T16:30:00+05:30", "invalid_request"),
        # Student conflict: ST006 has S003 at 2026-12-23T17:00+05:30; try moving S004 there
        ("P004", "parent", "S004", "2026-12-23T17:00:00+05:30", "invalid_request"),
        # Mentor conflict: M01 has S001 at 2026-12-22T18:00+05:30; try moving S002 (M01) there
        ("P004", "parent", "S002", "2026-12-22T18:00:00+05:30", "invalid_request"),
    ]

    for caller_id, role, session_id, new_dt, expected_code in cases:
        resp = client.post(
            "/tools/reschedule_session",
            json={
                "caller_id": caller_id,
                "role": role,
                "args": {"session_id": session_id, "new_datetime": new_dt},
            },
        )
        body = resp.json()
        assert body["ok"] is False, f"Expected failure for {session_id} -> {new_dt}"
        assert body["error"]["code"] == expected_code

    assert isolated_store.read_action_logs() == []


def test_escalate_to_coach_and_log_feedback(
    client: TestClient, isolated_store: DataStore
) -> None:
    esc = client.post(
        "/tools/escalate_to_coach",
        json={
            "caller_id": "P009",
            "role": "parent",
            "args": {
                "student_id": "ST009",
                "reason": "mentor_change",
                "summary": "Timings clash with football practice.",
            },
        },
    )
    esc_body = esc.json()
    assert esc_body["ok"] is True
    assert esc_body["data"]["task"]["coach_id"] == "C02"
    assert esc_body["data"]["task"]["student_id"] == "ST009"

    fb = client.post(
        "/tools/log_feedback",
        json={
            "caller_id": "ST010",
            "role": "teen",
            "args": {
                "student_id": "ST010",
                "text": "The last workshop was too fast.",
            },
        },
    )
    fb_body = fb.json()
    assert fb_body["ok"] is True
    assert fb_body["data"]["feedback"]["student_id"] == "ST010"

    logs = isolated_store.read_action_logs()
    assert len(logs) == 2
    assert logs[0]["action"] == "escalate_to_coach"
    assert logs[1]["action"] == "log_feedback"


def test_escalate_fails_when_student_has_no_coach(
    client: TestClient, isolated_store: DataStore
) -> None:
    # Remove coach_id from ST001 in isolated test store
    for s in isolated_store.students:
        if s["student_id"] == "ST001":
            s["coach_id"] = ""
    resp = client.post(
        "/tools/escalate_to_coach",
        json={
            "caller_id": "P001",
            "role": "parent",
            "args": {
                "student_id": "ST001",
                "reason": "support",
                "summary": "Need callback",
            },
        },
    )
    assert resp.json()["ok"] is False
    assert resp.json()["error"]["code"] == "not_found"
    assert isolated_store.read_action_logs() == []
