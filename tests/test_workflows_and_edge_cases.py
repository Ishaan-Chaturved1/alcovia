from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from app.data_store import DataStore
from app.main import create_app


# --- A. Request Validation & Auth Edge Cases ---


def test_malformed_json_and_missing_fields_return_invalid_request(
    client: TestClient,
) -> None:
    resp_bad_json = client.post(
        "/tools/list_students",
        content=b"{not valid json",
        headers={"Content-Type": "application/json"},
    )
    assert resp_bad_json.status_code == 200
    assert resp_bad_json.json()["ok"] is False
    assert resp_bad_json.json()["error"]["code"] == "invalid_request"

    for payload in (
        {"role": "teen", "args": {}},  # missing caller_id
        {"caller_id": None, "role": "teen", "args": {}},  # null caller_id
        {"caller_id": "ST001", "args": {}},  # missing role
        {"caller_id": "ST001", "role": "teen", "args": "not-a-dict"},  # wrong args type
    ):
        resp = client.post("/tools/list_students", json=payload)
        assert resp.json()["ok"] is False
        assert resp.json()["error"]["code"] == "invalid_request"


def test_coach_impersonating_teen_or_parent_rejected(client: TestClient) -> None:
    for fake_role in ("teen", "parent"):
        resp = client.post(
            "/tools/list_students",
            json={"caller_id": "C01", "role": fake_role, "args": {}},
        )
        assert resp.json()["ok"] is False
        assert resp.json()["error"]["code"] == "forbidden"


def test_inconsistent_parent_student_relationship_fails_closed(
    isolated_store: DataStore,
) -> None:
    # Simulate inconsistent FK: P001 lists ST002, but ST002 does NOT list P001
    for p in isolated_store.parents:
        if p["parent_id"] == "P001":
            p["student_ids"].append("ST002")
    client = TestClient(create_app(store=isolated_store))

    resp = client.post(
        "/tools/get_roadmap",
        json={"caller_id": "P001", "role": "parent", "args": {"student_id": "ST002"}},
    )
    assert resp.json()["ok"] is False
    assert resp.json()["error"]["code"] == "forbidden"


# --- B & C. Students & Roadmap Edge Cases ---


def test_list_students_case_insensitive_partial_and_empty_match(
    client: TestClient,
) -> None:
    # Case-insensitive full-word match
    resp = client.post(
        "/tools/list_students",
        json={"caller_id": "C01", "role": "coach", "args": {"name": "verma"}},
    )
    assert [s["student_id"] for s in resp.json()["data"]["students"]] == ["ST001"]

    # No match returns empty list
    resp_none = client.post(
        "/tools/list_students",
        json={"caller_id": "C01", "role": "coach", "args": {"name": "Nonexistent"}},
    )
    assert resp_none.json()["ok"] is True
    assert resp_none.json()["data"]["students"] == []


def test_get_roadmap_missing_or_empty_student_id(client: TestClient) -> None:
    for args in ({}, {"student_id": ""}, {"student_id": "   "}):
        resp = client.post(
            "/tools/get_roadmap",
            json={"caller_id": "ST001", "role": "teen", "args": args},
        )
        assert resp.json()["ok"] is False
        assert resp.json()["error"]["code"] == "invalid_request"

    resp_404 = client.post(
        "/tools/get_roadmap",
        json={"caller_id": "C01", "role": "coach", "args": {"student_id": "ST999"}},
    )
    assert resp_404.json()["ok"] is False
    assert resp_404.json()["error"]["code"] == "not_found"


# --- D. Sessions Boundary & Empty Cases ---


def test_list_sessions_exact_now_boundary_and_empty_student(
    isolated_store: DataStore,
) -> None:
    # Inject a session at exact meta.json 'now' (2026-12-21T10:00:00+05:30) for ST015
    isolated_store.sessions.append(
        {
            "session_id": "S900",
            "student_id": "ST015",
            "mentor_id": "M01",
            "mentor_name": "Karan Oberoi",
            "type": "mentor_1on1",
            "start": "2026-12-21T10:00:00+05:30",
            "duration_min": 45,
            "status": "scheduled",
            "internal_note": "",
            "summary_for_family": "",
        }
    )
    client = TestClient(create_app(store=isolated_store))

    up = client.post(
        "/tools/list_sessions",
        json={"caller_id": "ST015", "role": "teen", "args": {"student_id": "ST015", "status": "upcoming"}},
    )
    assert "S900" in [s["session_id"] for s in up.json()["data"]["sessions"]]

    past = client.post(
        "/tools/list_sessions",
        json={"caller_id": "ST015", "role": "teen", "args": {"student_id": "ST015", "status": "past"}},
    )
    assert "S900" not in [s["session_id"] for s in past.json()["data"]["sessions"]]

    # Student with zero sessions
    isolated_store.sessions = [s for s in isolated_store.sessions if s["student_id"] != "ST015"]
    empty_resp = client.post(
        "/tools/list_sessions",
        json={"caller_id": "ST015", "role": "teen", "args": {"student_id": "ST015"}},
    )
    assert empty_resp.json()["ok"] is True
    assert empty_resp.json()["data"]["sessions"] == []


# --- E. Progress Boundaries ---


def test_get_progress_single_bounds_and_exact_date(client: TestClient) -> None:
    # Exact single date match (L046 is 2026-12-05)
    resp = client.post(
        "/tools/get_progress",
        json={
            "caller_id": "ST012",
            "role": "teen",
            "args": {"student_id": "ST012", "from": "2026-12-05", "to": "2026-12-05"},
        },
    )
    assert [e["log_id"] for e in resp.json()["data"]["entries"]] == ["L046"]

    # to-only filter
    resp_to = client.post(
        "/tools/get_progress",
        json={
            "caller_id": "ST012",
            "role": "teen",
            "args": {"student_id": "ST012", "to": "2026-11-10"},
        },
    )
    assert [e["log_id"] for e in resp_to.json()["data"]["entries"]] == ["L045"]


# --- F. FAQ Punctuation & Similar-Unrelated Queries ---


def test_search_faqs_punctuation_whitespace_and_similar_unrelated(
    client: TestClient,
) -> None:
    resp = client.post(
        "/tools/search_faqs",
        json={
            "caller_id": "ST001",
            "role": "teen",
            "args": {"query": "  winter   break??!!  "},
        },
    )
    assert resp.json()["ok"] is True
    assert resp.json()["data"]["results"][0]["faq_id"] == "F016"

    # Similar-sounding but unrelated (mentions 'session' + unrelated words)
    resp_unrel = client.post(
        "/tools/search_faqs",
        json={
            "caller_id": "ST001",
            "role": "teen",
            "args": {"query": "session spaceship submarine volcano"},
        },
    )
    assert resp_unrel.json()["ok"] is True
    assert resp_unrel.json()["data"]["results"] == []


# --- G. Reschedule Edge Cases & Concurrency ---


def test_reschedule_boundary_now_invalid_tz_and_repeated_reschedule(
    client: TestClient, isolated_store: DataStore
) -> None:
    # Exact meta.json 'now' -> rejected
    r_now = client.post(
        "/tools/reschedule_session",
        json={
            "caller_id": "P014",
            "role": "parent",
            "args": {"session_id": "S005", "new_datetime": "2026-12-21T10:00:00+05:30"},
        },
    )
    assert r_now.json()["ok"] is False
    assert r_now.json()["error"]["code"] == "invalid_request"

    # Invalid timezone offset
    r_tz = client.post(
        "/tools/reschedule_session",
        json={
            "caller_id": "P014",
            "role": "parent",
            "args": {"session_id": "S005", "new_datetime": "2026-12-28T17:30:00+99:00"},
        },
    )
    assert r_tz.json()["ok"] is False
    assert r_tz.json()["error"]["code"] == "invalid_request"

    # Repeated rescheduling of S005 succeeds sequentially
    r1 = client.post(
        "/tools/reschedule_session",
        json={
            "caller_id": "P014",
            "role": "parent",
            "args": {"session_id": "S005", "new_datetime": "2026-12-28T17:30:00+05:30"},
        },
    )
    assert r1.json()["ok"] is True

    r2 = client.post(
        "/tools/reschedule_session",
        json={
            "caller_id": "ST014",
            "role": "teen",
            "args": {"session_id": "S005", "new_datetime": "2026-12-29T11:00:00+05:30"},
        },
    )
    assert r2.json()["ok"] is True
    assert r2.json()["data"]["session"]["start"] == "2026-12-29T11:00:00+05:30"
    assert len(isolated_store.read_action_logs()) == 2


def test_concurrent_feedback_logging_does_not_corrupt_jsonl(
    client: TestClient, isolated_store: DataStore
) -> None:
    def submit(i: int) -> dict:
        return client.post(
            "/tools/log_feedback",
            json={
                "caller_id": "ST010",
                "role": "teen",
                "args": {"student_id": "ST010", "text": f"Feedback item {i}"},
            },
        ).json()

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(submit, range(10)))

    assert all(r["ok"] is True for r in results)
    logs = isolated_store.read_action_logs()
    assert len(logs) == 10
    assert all(entry["timestamp"] == "2026-12-21T10:00:00+05:30" for entry in logs)


# --- H & I. Escalate & Feedback Validation + Audit Log Structure ---


def test_escalate_and_feedback_reject_missing_or_whitespace_and_check_log_fields(
    client: TestClient, isolated_store: DataStore
) -> None:
    for bad_args in (
        {"student_id": "ST009", "reason": "   ", "summary": "Valid summary"},
        {"student_id": "ST009", "reason": "mentor_change", "summary": "   "},
        {"student_id": "ST009", "reason": "mentor_change"},
    ):
        resp = client.post(
            "/tools/escalate_to_coach",
            json={"caller_id": "P009", "role": "parent", "args": bad_args},
        )
        assert resp.json()["ok"] is False
        assert resp.json()["error"]["code"] == "invalid_request"

    for bad_fb in (
        {"student_id": "ST010", "text": "   "},
        {"student_id": "ST010"},
        {"text": "missing student"},
    ):
        resp = client.post(
            "/tools/log_feedback",
            json={"caller_id": "ST010", "role": "teen", "args": bad_fb},
        )
        assert resp.json()["ok"] is False
        assert resp.json()["error"]["code"] == "invalid_request"

    assert isolated_store.read_action_logs() == []

    # Valid escalation checks meta.json timestamp & exact log structure
    ok_esc = client.post(
        "/tools/escalate_to_coach",
        json={
            "caller_id": "P009",
            "role": "parent",
            "args": {
                "student_id": "ST009",
                "reason": "mentor_change",
                "summary": "Need evening slot.",
            },
        },
    )
    assert ok_esc.json()["ok"] is True
    log_entry = isolated_store.read_action_logs()[0]
    assert log_entry["timestamp"] == "2026-12-21T10:00:00+05:30"
    assert log_entry["coach_id"] == "C02"
    assert log_entry["caller_id"] == "P009"
    assert log_entry["role"] == "parent"


# --- J. Sequential Restart Persistence Workflow (Workflow 2) ---


def test_reschedule_persists_across_application_restart(
    isolated_store: DataStore,
) -> None:
    app1 = create_app(store=isolated_store)
    client1 = TestClient(app1)

    res = client1.post(
        "/tools/reschedule_session",
        json={
            "caller_id": "P014",
            "role": "parent",
            "args": {"session_id": "S005", "new_datetime": "2026-12-28T17:30:00+05:30"},
        },
    )
    assert res.json()["ok"] is True

    # Simulate full server restart with a brand-new DataStore & FastAPI app pointing to same dir
    restarted_store = DataStore(
        data_dir=isolated_store.data_dir,
        seed_dir=isolated_store.seed_dir,
    )
    app2 = create_app(store=restarted_store)
    client2 = TestClient(app2)

    sessions_resp = client2.post(
        "/tools/list_sessions",
        json={
            "caller_id": "P014",
            "role": "parent",
            "args": {"student_id": "ST014", "status": "upcoming"},
        },
    )
    s005 = next(
        s for s in sessions_resp.json()["data"]["sessions"] if s["session_id"] == "S005"
    )
    assert s005["start"] == "2026-12-28T17:30:00+05:30"
    assert len(restarted_store.read_action_logs()) == 1
    # Ensure sessions.json on disk is valid JSON
    disk_sessions = json.loads((isolated_store.data_dir / "sessions.json").read_text("utf-8"))
    assert any(
        s["session_id"] == "S005" and s["start"] == "2026-12-28T17:30:00+05:30"
        for s in disk_sessions
    )
