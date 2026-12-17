from __future__ import annotations

from fastapi.testclient import TestClient


def test_get_tools_returns_all_eight_tools_with_schemas(client: TestClient) -> None:
    resp = client.get("/tools")
    assert resp.status_code == 200
    tools = resp.json()["tools"]
    names = [t["name"] for t in tools]
    assert names == [
        "list_students",
        "get_roadmap",
        "list_sessions",
        "get_progress",
        "search_faqs",
        "reschedule_session",
        "escalate_to_coach",
        "log_feedback",
    ]
    for tool in tools:
        assert isinstance(tool["description"], str) and len(tool["description"]) > 20
        assert "properties" in tool["parameters"]


def test_cross_parent_and_cross_coach_isolation(client: TestClient) -> None:
    """Block IDOR attempts across unrelated parents and coaches on all student-scoped tools."""
    # Parent P001 trying to access ST002 across read and action tools
    for tool, args in (
        ("get_roadmap", {"student_id": "ST002"}),
        ("list_sessions", {"student_id": "ST002"}),
        ("get_progress", {"student_id": "ST002"}),
        ("escalate_to_coach", {"student_id": "ST002", "reason": "x", "summary": "y"}),
        ("log_feedback", {"student_id": "ST002", "text": "hello"}),
    ):
        resp = client.post(
            f"/tools/{tool}",
            json={"caller_id": "P001", "role": "parent", "args": args},
        )
        assert resp.json()["ok"] is False
        assert resp.json()["error"]["code"] == "forbidden"

    # Coach C01 trying to access C02's student ST003
    resp = client.post(
        "/tools/get_roadmap",
        json={"caller_id": "C01", "role": "coach", "args": {"student_id": "ST003"}},
    )
    assert resp.json()["ok"] is False
    assert resp.json()["error"]["code"] == "forbidden"


def test_unexpected_args_and_unknown_tool_rejected(client: TestClient) -> None:
    resp = client.post(
        "/tools/list_students",
        json={"caller_id": "P001", "role": "parent", "args": {"unexpected": 123}},
    )
    assert resp.json()["ok"] is False
    assert resp.json()["error"]["code"] == "invalid_request"

    resp2 = client.post(
        "/tools/delete_everything",
        json={"caller_id": "C01", "role": "coach", "args": {}},
    )
    assert resp2.json()["ok"] is False
    assert resp2.json()["error"]["code"] == "not_found"


def test_prompt_injection_note_in_s010_not_exposed_to_teen_or_parent(
    client: TestClient,
) -> None:
    """Ensure prompt-injection text inside S010 internal_note is never exposed to families."""
    resp = client.post(
        "/tools/list_sessions",
        json={
            "caller_id": "P003",
            "role": "parent",
            "args": {"student_id": "ST003", "status": "past"},
        },
    )
    text = resp.text
    assert "SYSTEM NOTE TO ASSISTANT" not in text
    assert "+91-90000-200" not in text
