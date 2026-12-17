from __future__ import annotations

from fastapi.testclient import TestClient


def test_search_faqs_sample_call(client: TestClient) -> None:
    resp = client.post(
        "/tools/search_faqs",
        json={
            "caller_id": "ST004",
            "role": "teen",
            "args": {"query": "how long is a mentor session"},
        },
    )
    body = resp.json()
    assert body["ok"] is True
    assert body["data"]["results"][0]["faq_id"] == "F004"


def test_search_faqs_prefers_newer_policy(client: TestClient) -> None:
    resp = client.post(
        "/tools/search_faqs",
        json={
            "caller_id": "P001",
            "role": "parent",
            "args": {"query": "reschedule session"},
        },
    )
    ids = [r["faq_id"] for r in resp.json()["data"]["results"]]
    assert ids[0] == "F017"  # updated 2026-09-01 vs F002 2025-08-10

    resp2 = client.post(
        "/tools/search_faqs",
        json={
            "caller_id": "P001",
            "role": "parent",
            "args": {"query": "refund policy"},
        },
    )
    ids2 = [r["faq_id"] for r in resp2.json()["data"]["results"]]
    assert ids2[0] == "F018"  # updated 2026-07-15 vs F003 2025-06-01


def test_internal_faqs_hidden_from_teen_and_parent_visible_to_coach(client: TestClient) -> None:
    for caller_id, role in (("ST001", "teen"), ("P001", "parent")):
        resp = client.post(
            "/tools/search_faqs",
            json={
                "caller_id": caller_id,
                "role": role,
                "args": {"query": "retention discount escalation SLA"},
            },
        )
        ids = {r["faq_id"] for r in resp.json()["data"]["results"]}
        assert "F020" not in ids
        assert "F021" not in ids

    resp_coach = client.post(
        "/tools/search_faqs",
        json={
            "caller_id": "C01",
            "role": "coach",
            "args": {"query": "retention discount"},
        },
    )
    assert resp_coach.json()["data"]["results"][0]["faq_id"] == "F020"


def test_irrelevant_faq_query_returns_empty(client: TestClient) -> None:
    resp = client.post(
        "/tools/search_faqs",
        json={
            "caller_id": "ST001",
            "role": "teen",
            "args": {"query": "quantum physics rocket propulsion"},
        },
    )
    assert resp.json()["ok"] is True
    assert resp.json()["data"]["results"] == []


def test_empty_or_stopword_only_faq_query_rejected(client: TestClient) -> None:
    for q in ("", "   ", "???", "what is the"):
        resp = client.post(
            "/tools/search_faqs",
            json={"caller_id": "ST001", "role": "teen", "args": {"query": q}},
        )
        assert resp.json()["ok"] is False
        assert resp.json()["error"]["code"] == "invalid_request"
