from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from app.data_store import DataStore
from app.main import create_app


def test_concurrent_reschedule_same_mentor_prevents_double_booking(
    isolated_store: DataStore,
) -> None:
    """Guard against TOCTOU race conditions when two calls target the same mentor slot."""
    app = create_app(store=isolated_store)
    client = TestClient(app)

    # S001 (ST001, M01) and S002 (ST005, M01) share mentor M01.
    # Both C01 (coach of ST001 and ST005) requests race to book the same slot.
    def move(session_id: str) -> dict:
        return client.post(
            "/tools/reschedule_session",
            json={
                "caller_id": "C01",
                "role": "coach",
                "args": {
                    "session_id": session_id,
                    "new_datetime": "2026-12-28T15:00:00+05:30",
                },
            },
        ).json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(move, ["S001", "S002"]))

    successes = [r for r in results if r["ok"] is True]
    failures = [r for r in results if r["ok"] is False]
    assert len(successes) == 1, f"Expected exactly 1 success, got {results}"
    assert len(failures) == 1
    assert failures[0]["error"]["code"] == "invalid_request"
    assert len(isolated_store.read_action_logs()) == 1


def test_concurrent_log_feedback_produces_unique_ids(
    isolated_store: DataStore,
) -> None:
    """Ensure concurrent log_feedback calls generate strictly unique feedback IDs."""
    app = create_app(store=isolated_store)
    client = TestClient(app)

    def submit(i: int) -> dict:
        return client.post(
            "/tools/log_feedback",
            json={
                "caller_id": "ST010",
                "role": "teen",
                "args": {"student_id": "ST010", "text": f"Concurrent feedback {i}"},
            },
        ).json()

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(submit, range(20)))

    assert all(r["ok"] is True for r in results)
    ids = [r["data"]["feedback"]["feedback_id"] for r in results]
    assert len(set(ids)) == 20, f"Duplicate feedback IDs generated: {ids}"


def test_save_sessions_failure_rolls_back_in_memory_state(
    isolated_store: DataStore, monkeypatch
) -> None:
    app = create_app(store=isolated_store)
    client = TestClient(app, raise_server_exceptions=False)

    def fail_save() -> None:
        raise OSError("Simulated disk full")

    monkeypatch.setattr(isolated_store, "save_sessions", fail_save)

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
    assert resp.status_code == 500
    assert resp.json()["ok"] is False

    # In-memory session must still have its original start time!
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
    assert s005["start"] == "2026-12-29T16:30:00+05:30"
    assert isolated_store.read_action_logs() == []


def test_append_action_log_failure_rolls_back_both_memory_and_disk(
    isolated_store: DataStore, monkeypatch
) -> None:
    """Ensure action-log failure restores sessions.json on disk as well as in memory."""
    app = create_app(store=isolated_store)
    client = TestClient(app, raise_server_exceptions=False)

    def fail_log(entry: dict) -> None:
        raise OSError("Simulated log write failure")

    monkeypatch.setattr(isolated_store, "append_action_log", fail_log)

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
    assert resp.status_code == 500
    assert resp.json()["ok"] is False

    # Verify in-memory state rolled back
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
    assert s005["start"] == "2026-12-29T16:30:00+05:30"

    # Verify sessions.json on disk was also rolled back
    disk_sessions = json.loads((isolated_store.data_dir / "sessions.json").read_text("utf-8"))
    disk_s005 = next(s for s in disk_sessions if s["session_id"] == "S005")
    assert disk_s005["start"] == "2026-12-29T16:30:00+05:30"
    assert isolated_store.read_action_logs() == []
