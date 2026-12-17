from __future__ import annotations

from typing import Any

from app.data_store import DataStore
from app.models import CallerContext, ToolError
from app.permissions import require_student_access


def get_roadmap(
    ctx: CallerContext,
    store: DataStore,
    student_id: str,
) -> dict[str, Any]:
    """Return the authorized student's roadmap with actual goals and milestone statuses."""
    student = require_student_access(ctx, store, student_id)
    sid = student["student_id"]

    roadmap = next((r for r in store.roadmaps if r.get("student_id") == sid), None)
    if roadmap is None:
        raise ToolError("not_found", f"No roadmap found for student '{sid}'.")

    return {
        "student_id": roadmap["student_id"],
        "updated_at": roadmap.get("updated_at"),
        "goals": roadmap.get("goals", []),
    }
