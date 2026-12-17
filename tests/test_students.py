from __future__ import annotations

from fastapi.testclient import TestClient


def test_parent_multiple_children_p004(client: TestClient) -> None:
    resp = client.post(
        "/tools/list_students",
        json={"caller_id": "P004", "role": "parent", "args": {}},
    )
    body = resp.json()
    assert body["ok"] is True
    assert [s["student_id"] for s in body["data"]["students"]] == ["ST005", "ST006"]


def test_dual_parents_see_same_student_st008(client: TestClient) -> None:
    for parent_id in ("P006", "P007"):
        resp = client.post(
            "/tools/list_students",
            json={"caller_id": parent_id, "role": "parent", "args": {}},
        )
        body = resp.json()
        assert body["ok"] is True
        assert [s["student_id"] for s in body["data"]["students"]] == ["ST008"]


def test_name_filter_handles_leading_space_and_case(client: TestClient) -> None:
    # Coach C02 has both ST003 ("Aarav Mehta") and ST011 (" aarav khanna")
    resp = client.post(
        "/tools/list_students",
        json={"caller_id": "C02", "role": "coach", "args": {"name": "Aarav"}},
    )
    body = resp.json()
    assert body["ok"] is True
    assert [s["student_id"] for s in body["data"]["students"]] == ["ST003", "ST011"]


def test_approximate_name_not_matched(client: TestClient) -> None:
    resp = client.post(
        "/tools/list_students",
        json={"caller_id": "C01", "role": "coach", "args": {"name": "Ishan"}},
    )
    body = resp.json()
    assert body["ok"] is True
    assert body["data"]["students"] == []


def test_empty_name_filter_rejected(client: TestClient) -> None:
    resp = client.post(
        "/tools/list_students",
        json={"caller_id": "C01", "role": "coach", "args": {"name": "   "}},
    )
    assert resp.json()["ok"] is False
    assert resp.json()["error"]["code"] == "invalid_request"


def test_list_students_omits_phone_and_parent_ids(client: TestClient) -> None:
    resp = client.post(
        "/tools/list_students",
        json={"caller_id": "P001", "role": "parent", "args": {}},
    )
    student = resp.json()["data"]["students"][0]
    assert set(student.keys()) == {"student_id", "name", "grade", "coach_id", "status"}
