from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from app.data_store import DataStore
from app.models import CallerContext, ToolError
from app.permissions import can_view_internal_notes, require_student_access


def parse_session_datetime(dt_str: str, default_tz: ZoneInfo) -> datetime:
    """Parse an ISO-8601 datetime string, attaching default_tz if naive."""
    dt = datetime.fromisoformat(dt_str)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=default_tz)
    return dt


def format_session(
    session: dict[str, Any],
    include_internal_note: bool = False,
) -> dict[str, Any]:
    """Format a session record for API output, hiding internal_note unless authorized."""
    payload: dict[str, Any] = {
        "session_id": session["session_id"],
        "student_id": session["student_id"],
        "type": session["type"],
        "mentor_name": session["mentor_name"],
        "start": session["start"],
        "duration_min": session["duration_min"],
        "status": session["status"],
        "summary": session.get("summary_for_family") or None,
    }
    if include_internal_note:
        payload["internal_note"] = session.get("internal_note") or None
    return payload


def list_sessions(
    ctx: CallerContext,
    store: DataStore,
    student_id: str,
    status: str | None = None,
) -> dict[str, Any]:
    """List sessions for an authorized student, classified against meta.json 'now'."""
    student = require_student_access(ctx, store, student_id)
    sid = student["student_id"]

    if status is not None:
        if not isinstance(status, str) or status not in ("upcoming", "past"):
            raise ToolError(
                "invalid_request",
                "status must be either 'upcoming' or 'past'.",
            )

    now = store.get_now()
    default_tz = store.get_timezone()
    include_notes = can_view_internal_notes(ctx)

    matched: list[tuple[datetime, dict[str, Any]]] = []
    for session in store.sessions:
        if session.get("student_id") != sid:
            continue
        start_dt = parse_session_datetime(session["start"], default_tz)
        if status == "upcoming":
            if start_dt < now or session.get("status") == "cancelled":
                continue
        elif status == "past":
            if start_dt >= now:
                continue
        matched.append((start_dt, session))

    matched.sort(key=lambda item: item[0])

    return {
        "sessions": [
            format_session(session, include_internal_note=include_notes)
            for _, session in matched
        ]
    }
