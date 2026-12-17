from __future__ import annotations

from typing import Any

from app.data_store import DataStore
from app.models import CallerContext, ToolError


def _normalize_text(value: str) -> str:
    return " ".join(value.strip().lower().split())


def list_students(
    ctx: CallerContext,
    store: DataStore,
    name: str | None = None,
) -> dict[str, Any]:
    """Return authorized student records, optionally filtered by name."""
    authorized = [
        s for s in store.students if s["student_id"] in ctx.authorized_student_ids
    ]

    if name is not None:
        if not isinstance(name, str) or not name.strip():
            raise ToolError(
                "invalid_request",
                "name filter must be a non-empty string when provided.",
            )
        query = _normalize_text(name)
        filtered: list[dict[str, Any]] = []
        for s in authorized:
            sname = _normalize_text(str(s.get("name", "")))
            tokens = sname.split()
            if query == sname or query in tokens or (len(query) >= 3 and query in sname):
                filtered.append(s)
        authorized = filtered

    authorized.sort(key=lambda s: s["student_id"])

    return {
        "students": [
            {
                "student_id": s["student_id"],
                "name": str(s["name"]).strip(),
                "grade": s["grade"],
                "coach_id": s["coach_id"],
                "status": s["status"],
            }
            for s in authorized
        ]
    }
