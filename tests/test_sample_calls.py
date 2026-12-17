from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

SAMPLE_CALLS_PATH = Path(__file__).resolve().parent.parent / "data" / "sample_calls.json"


def test_all_sample_calls_from_file(client: TestClient) -> None:
    """Load data/sample_calls.json directly and verify every sample call against the API."""
    samples = json.loads(SAMPLE_CALLS_PATH.read_text(encoding="utf-8"))
    assert len(samples) == 8

    for sample in samples:
        tool = sample["tool"]
        resp = client.post(f"/tools/{tool}", json=sample["request"])
        assert resp.status_code == 200
        actual = resp.json()

        if tool == "search_faqs":
            assert actual["ok"] is True
            assert actual["data"]["results"], "Expected at least one FAQ result"
            assert actual["data"]["results"][0] == sample["response"]["data"]["results"][0]
            # Ensure internal FAQs are never leaked to the teen caller
            returned_ids = {item["faq_id"] for item in actual["data"]["results"]}
            assert "F020" not in returned_ids
            assert "F021" not in returned_ids
        else:
            assert actual == sample["response"], f"Mismatch for {tool}: {actual}"
