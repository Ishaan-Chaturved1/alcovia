from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from app.data_store import DataStore
from app.models import CallerContext, ToolError
from app.permissions import (
    can_reschedule_session,
    can_view_internal_notes,
    require_student_access,
)
from app.services.session_service import format_session, parse_session_datetime


def _parse_new_datetime(value: str) -> datetime:
    """Parse an ISO-8601 datetime string that must include an explicit timezone."""
    if not isinstance(value, str) or not value.strip():
        raise ToolError("invalid_request", "new_datetime must be a non-empty ISO-8601 string.")
    raw = value.strip()
    if "T" not in raw and " " not in raw:
        raise ToolError(
            "invalid_request",
            "new_datetime must include both date and time with timezone offset.",
        )
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise ToolError(
            "invalid_request",
            f"new_datetime is not a valid ISO-8601 datetime: {raw}.",
        ) from exc

    if dt.tzinfo is None:
        raise ToolError(
            "invalid_request",
            "new_datetime must include a timezone offset (e.g., +05:30 or Z).",
        )
    return dt


def reschedule_session(
    ctx: CallerContext,
    store: DataStore,
    session_id: str,
    new_datetime: str,
) -> dict[str, Any]:
    """
    Reschedule an upcoming, non-completed, non-cancelled session after validating
    authorization, datetime validity, past-date rejection, and scheduling conflicts.
    """
    if not isinstance(session_id, str) or not session_id.strip():
        raise ToolError("invalid_request", "session_id must be a non-empty string.")
    clean_sid = session_id.strip()

    now = store.get_now()
    default_tz = store.get_timezone()

    with store.transaction():
        session = next(
            (s for s in store.sessions if s.get("session_id") == clean_sid),
            None,
        )
        if session is None:
            raise ToolError("not_found", f"Session '{clean_sid}' was not found.")

        # Enforce student-level authorization before revealing session state
        require_student_access(ctx, store, session["student_id"])
        if not can_reschedule_session(ctx, session["student_id"]):
            raise ToolError("forbidden", "You do not have permission to reschedule this session.")

        status = session.get("status")
        if status in ("completed", "cancelled"):
            raise ToolError(
                "invalid_request",
                f"Cannot reschedule a session with status '{status}'.",
            )

        current_start = parse_session_datetime(session["start"], default_tz)
        if current_start <= now:
            raise ToolError("invalid_request", "Cannot reschedule a past session.")

        new_dt = _parse_new_datetime(new_datetime)
        if new_dt <= now:
            raise ToolError("invalid_request", "new_datetime cannot be in the past.")

        if new_dt == current_start:
            raise ToolError(
                "invalid_request",
                "new_datetime is the same as the current session time.",
            )

        duration_min = int(session.get("duration_min", 45))
        new_end = new_dt + timedelta(minutes=duration_min)

        # Check scheduling conflicts for the same student or same mentor
        for other in store.sessions:
            if other.get("session_id") == clean_sid:
                continue
            if other.get("status") == "cancelled":
                continue
            same_student = other.get("student_id") == session.get("student_id")
            same_mentor = bool(
                session.get("mentor_id") and other.get("mentor_id") == session.get("mentor_id")
            )
            if not (same_student or same_mentor):
                continue

            other_start = parse_session_datetime(other["start"], default_tz)
            other_end = other_start + timedelta(minutes=int(other.get("duration_min", 45)))
            if new_dt < other_end and other_start < new_end:
                raise ToolError(
                    "invalid_request",
                    "Requested time conflicts with an existing scheduled session.",
                )

        old_start_str = session["start"]
        session["start"] = new_datetime.strip()
        saved_sessions = False
        try:
            store.save_sessions()
            saved_sessions = True
            store.append_action_log(
                {
                    "id": store.next_action_id("RS-"),
                    "action": "reschedule_session",
                    "session_id": clean_sid,
                    "student_id": session["student_id"],
                    "caller_id": ctx.caller_id,
                    "role": ctx.role,
                    "old_start": old_start_str,
                    "new_start": session["start"],
                    "timestamp": now.isoformat(),
                }
            )
        except Exception:
            session["start"] = old_start_str
            if saved_sessions:
                try:
                    store.save_sessions()
                except Exception:
                    pass
            raise

        formatted = format_session(
            session,
            include_internal_note=can_view_internal_notes(ctx),
        )

    return {"session": formatted}


def escalate_to_coach(
    ctx: CallerContext,
    store: DataStore,
    student_id: str,
    reason: str,
    summary: str,
) -> dict[str, Any]:
    """Create a coach escalation task in the action log for an authorized student."""
    student = require_student_access(ctx, store, student_id)

    if not isinstance(reason, str) or not reason.strip():
        raise ToolError("invalid_request", "reason must be a non-empty string.")
    if not isinstance(summary, str) or not summary.strip():
        raise ToolError("invalid_request", "summary must be a non-empty string.")

    coach_id = student.get("coach_id")
    coach_exists = bool(
        coach_id and any(c.get("coach_id") == coach_id for c in store.coaches)
    )
    if not coach_exists:
        raise ToolError(
            "not_found",
            f"Student '{student['student_id']}' does not have an assigned coach.",
        )

    clean_reason = reason.strip()
    clean_summary = summary.strip()

    with store.transaction():
        task_id = store.next_action_id("T-")
        store.append_action_log(
            {
                "id": task_id,
                "action": "escalate_to_coach",
                "task_id": task_id,
                "student_id": student["student_id"],
                "coach_id": coach_id,
                "reason": clean_reason,
                "summary": clean_summary,
                "caller_id": ctx.caller_id,
                "role": ctx.role,
                "timestamp": store.get_now().isoformat(),
            }
        )

    return {
        "task": {
            "task_id": task_id,
            "student_id": student["student_id"],
            "coach_id": coach_id,
            "reason": clean_reason,
        }
    }


def log_feedback(
    ctx: CallerContext,
    store: DataStore,
    student_id: str,
    text: str,
) -> dict[str, Any]:
    """Record feedback in the action log for an authorized student."""
    student = require_student_access(ctx, store, student_id)

    if not isinstance(text, str) or not text.strip():
        raise ToolError("invalid_request", "text must be a non-empty string.")

    clean_text = text.strip()

    with store.transaction():
        feedback_id = store.next_action_id("FB-")
        store.append_action_log(
            {
                "id": feedback_id,
                "action": "log_feedback",
                "feedback_id": feedback_id,
                "student_id": student["student_id"],
                "caller_id": ctx.caller_id,
                "role": ctx.role,
                "text": clean_text,
                "timestamp": store.get_now().isoformat(),
            }
        )

    return {
        "feedback": {
            "feedback_id": feedback_id,
            "student_id": student["student_id"],
        }
    }
