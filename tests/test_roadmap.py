from __future__ import annotations

from fastapi.testclient import TestClient


def test_get_roadmap_for_teen(client: TestClient) -> None:
    resp = client.post(
        "/tools/get_roadmap",
        json={"caller_id": "ST001", "role": "teen", "args": {"student_id": "ST001"}},
    )
    body = resp.json()
    assert body["ok"] is True
    assert body["data"]["student_id"] == "ST001"
    assert len(body["data"]["goals"]) == 2
    assert body["data"]["goals"][0]["milestones"][0]["status"] == "done"


def test_get_roadmap_for_parent_and_coach(client: TestClient) -> None:
    for caller_id, role in (("P001", "parent"), ("C01", "coach")):
        resp = client.post(
            "/tools/get_roadmap",
            json={"caller_id": caller_id, "role": role, "args": {"student_id": "ST001"}},
        )
        assert resp.json()["ok"] is True
        assert resp.json()["data"]["student_id"] == "ST001"


def test_get_roadmap_missing_for_st015(client: TestClient) -> None:
    resp = client.post(
        "/tools/get_roadmap",
        json={"caller_id": "C03", "role": "coach", "args": {"student_id": "ST015"}},
    )
    body = resp.json()
    assert body["ok"] is False
    assert body["error"]["code"] == "not_found"


def test_get_roadmap_forbidden_for_unrelated_student(client: TestClient) -> None:
    resp = client.post(
        "/tools/get_roadmap",
        json={"caller_id": "ST001", "role": "teen", "args": {"student_id": "ST002"}},
    )
    assert resp.json()["ok"] is False
    assert resp.json()["error"]["code"] == "forbidden"
