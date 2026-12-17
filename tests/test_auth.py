from __future__ import annotations

from fastapi.testclient import TestClient


def test_valid_teen_auth(client: TestClient) -> None:
    resp = client.post(
        "/tools/list_students",
        json={"caller_id": "ST001", "role": "teen", "args": {}},
    )
    body = resp.json()
    assert resp.status_code == 200
    assert body["ok"] is True
    assert [s["student_id"] for s in body["data"]["students"]] == ["ST001"]


def test_valid_parent_auth(client: TestClient) -> None:
    resp = client.post(
        "/tools/list_students",
        json={"caller_id": "P001", "role": "parent", "args": {}},
    )
    body = resp.json()
    assert body["ok"] is True
    assert [s["student_id"] for s in body["data"]["students"]] == ["ST001"]


def test_valid_coach_auth(client: TestClient) -> None:
    resp = client.post(
        "/tools/list_students",
        json={"caller_id": "C01", "role": "coach", "args": {}},
    )
    body = resp.json()
    assert body["ok"] is True
    assert [s["student_id"] for s in body["data"]["students"]] == [
        "ST001",
        "ST002",
        "ST005",
        "ST008",
        "ST012",
    ]


def test_unknown_caller_rejected(client: TestClient) -> None:
    resp = client.post(
        "/tools/list_students",
        json={"caller_id": "ST999", "role": "teen", "args": {}},
    )
    body = resp.json()
    assert body["ok"] is False
    assert body["error"]["code"] == "forbidden"


def test_invalid_role_rejected(client: TestClient) -> None:
    resp = client.post(
        "/tools/list_students",
        json={"caller_id": "C01", "role": "admin", "args": {}},
    )
    body = resp.json()
    assert body["ok"] is False
    assert body["error"]["code"] == "invalid_request"


def test_role_impersonation_rejected(client: TestClient) -> None:
    # Teen claiming to be parent or coach
    for fake_role in ("parent", "coach"):
        resp = client.post(
            "/tools/list_students",
            json={"caller_id": "ST001", "role": fake_role, "args": {}},
        )
        body = resp.json()
        assert body["ok"] is False
        assert body["error"]["code"] == "forbidden"

    # Parent claiming to be coach
    resp = client.post(
        "/tools/list_students",
        json={"caller_id": "P001", "role": "coach", "args": {}},
    )
    assert resp.json()["ok"] is False
    assert resp.json()["error"]["code"] == "forbidden"


def test_empty_caller_id_rejected(client: TestClient) -> None:
    resp = client.post(
        "/tools/list_students",
        json={"caller_id": "   ", "role": "teen", "args": {}},
    )
    assert resp.json()["ok"] is False
    assert resp.json()["error"]["code"] == "invalid_request"
