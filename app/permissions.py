from __future__ import annotations

from typing import Any

from app.data_store import DataStore
from app.models import CallerContext, ToolError


def require_student_access(
    ctx: CallerContext,
    store: DataStore,
    student_id: str,
) -> dict[str, Any]:
    """
    Verify that student_id is valid, exists, and belongs to ctx.authorized_student_ids.
    Returns the student record dict if authorized; raises ToolError otherwise.
    """
    if not isinstance(student_id, str) or not student_id.strip():
        raise ToolError("invalid_request", "student_id must be a non-empty string.")

    clean_sid = student_id.strip().upper()
    student_record = next(
        (s for s in store.students if s["student_id"].upper() == clean_sid),
        None,
    )
    if student_record is None:
        raise ToolError("not_found", f"Student '{student_id.strip()}' was not found.")

    if student_record["student_id"] not in ctx.authorized_student_ids:
        raise ToolError(
            "forbidden",
            "You do not have permission to access this student's records.",
        )

    return student_record


def can_view_internal_notes(ctx: CallerContext) -> bool:
    """Only coaches are authorized to view private internal session notes."""
    return ctx.role == "coach"


def can_view_internal_faqs(ctx: CallerContext) -> bool:
    """Only coaches are authorized to view internal-audience FAQs."""
    return ctx.role == "coach"


def can_reschedule_session(ctx: CallerContext, student_id: str) -> bool:
    """
    Teens (for themselves), parents (for linked children), and coaches (for assigned
    students) are permitted to reschedule sessions when student access is authorized.
    """
    return student_id in ctx.authorized_student_ids and ctx.role in (
        "teen",
        "parent",
        "coach",
    )
