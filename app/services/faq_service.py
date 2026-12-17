from __future__ import annotations

import re
from datetime import date
from typing import Any

from app.data_store import DataStore
from app.models import CallerContext, ToolError
from app.permissions import can_view_internal_faqs

_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "can",
        "do",
        "does",
        "for",
        "get",
        "how",
        "i",
        "if",
        "in",
        "is",
        "it",
        "my",
        "of",
        "on",
        "or",
        "the",
        "there",
        "to",
        "what",
        "when",
        "where",
        "who",
        "why",
        "with",
    }
)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str, drop_stopwords: bool = True) -> list[str]:
    tokens = _TOKEN_RE.findall(text.lower())
    if drop_stopwords:
        return [t for t in tokens if t not in _STOPWORDS]
    return tokens


def search_faqs(
    ctx: CallerContext,
    store: DataStore,
    query: str,
) -> dict[str, Any]:
    """
    Lightweight keyword-based FAQ search with audience filtering and recency tie-breaking.
    Never returns internal-audience FAQs to teens or parents, and never returns
    unrelated FAQs when no meaningful terms match.
    """
    if not isinstance(query, str) or not query.strip():
        raise ToolError("invalid_request", "query must be a non-empty string.")

    raw_tokens = _tokenize(query, drop_stopwords=False)
    if not raw_tokens:
        raise ToolError("invalid_request", "query must contain searchable words.")

    meaningful_tokens = [t for t in raw_tokens if t not in _STOPWORDS]
    if not meaningful_tokens:
        raise ToolError(
            "invalid_request",
            "query is too generic; please include specific keywords.",
        )

    query_set = set(meaningful_tokens)
    allow_internal = can_view_internal_faqs(ctx)

    scored: list[tuple[float, date, dict[str, Any]]] = []
    for faq in store.faqs:
        if faq.get("audience") == "internal" and not allow_internal:
            continue

        q_tokens = set(_tokenize(str(faq.get("question", ""))))
        a_tokens = set(_tokenize(str(faq.get("answer", ""))))
        c_tokens = set(_tokenize(str(faq.get("category", ""))))

        q_hits = len(query_set & q_tokens)
        a_hits = len(query_set & a_tokens)
        c_hits = len(query_set & c_tokens)

        if q_hits == 0 and a_hits == 0 and c_hits == 0:
            continue

        # Coverage ratio + weighted hit score so partial noise doesn't outrank strong matches
        matched_query_terms = len(query_set & (q_tokens | a_tokens | c_tokens))
        coverage = matched_query_terms / len(query_set)
        score = (q_hits * 3.0) + (a_hits * 1.5) + (c_hits * 0.5) + coverage

        # Require at least one question/answer hit (not just category) or >= 50% query coverage
        if q_hits == 0 and a_hits == 0:
            continue
        if len(query_set) >= 3 and coverage < 0.34:
            continue

        updated_str = str(faq.get("updated_at", "1970-01-01"))
        try:
            updated_dt = date.fromisoformat(updated_str)
        except ValueError:
            updated_dt = date(1970, 1, 1)

        scored.append((score, updated_dt, faq))

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)

    return {
        "results": [
            {
                "faq_id": faq["faq_id"],
                "question": faq["question"],
                "answer": faq["answer"],
                "updated_at": faq["updated_at"],
            }
            for _, _, faq in scored
        ]
    }
