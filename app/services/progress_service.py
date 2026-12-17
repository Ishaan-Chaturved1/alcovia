from __future__ import annotations

from datetime import date, datetime
from typing import Any

from app.data_store import DataStore
from app.models import CallerContext, ToolError
from app.permissions import require_student_access


def _parse_iso_date(value: str, field_name: str) -> date:
    """Strictly parse YYYY-MM-DD for caller-supplied date bounds."""
    if not isinstance(value, str) or not value.strip():
        raise ToolError("invalid_request", f"'{field_name}' must be a valid YYYY-MM-DD date.")
    raw = value.strip()
    if len(raw) != 10:
        raise ToolError(
            "invalid_request",
            f"'{field_name}' must use YYYY-MM-DD format.",
        )
    try:
        return date.fromisoformat(raw)
    except ValueError as exc:
        raise ToolError(
            "invalid_request",
            f"'{field_name}' is not a valid calendar date: {raw}.",
        ) from exc


def _parse_record_date(raw: str) -> date:
    """Parse dataset progress log dates (supports YYYY-MM-DD and DD/MM/YYYY)."""
    cleaned = raw.strip()
    try:
        return date.fromisoformat(cleaned)
    except ValueError:
        return datetime.strptime(cleaned, "%d/%m/%Y").date()


def get_progress(
    ctx: CallerContext,
    store: DataStore,
    student_id: str,
    from_date: str | None = None,
    to_date: str | None = None,
) -> dict[str, Any]:
    """Return actual recorded progress entries for an authorized student within inclusive bounds."""
    student = require_student_access(ctx, store, student_id)
    sid = student["student_id"]

    parsed_from = _parse_iso_date(from_date, "from") if from_date is not None else None
    parsed_to = _parse_iso_date(to_date, "to") if to_date is not None else None

    if parsed_from is not None and parsed_to is not None and parsed_from > parsed_to:
        raise ToolError(
            "invalid_request",
            "'from' date must not be after 'to' date.",
        )

    matched: list[tuple[date, str, dict[str, Any]]] = []
    for entry in store.progress_logs:
        if str(entry.get("student_id", "")).strip().upper() != sid.upper():
            continue
        entry_date = _parse_record_date(str(entry["date"]))
        if parsed_from is not None and entry_date < parsed_from:
            continue
        if parsed_to is not None and entry_date > parsed_to:
            continue
        matched.append((entry_date, str(entry.get("log_id", "")), entry))

    matched.sort(key=lambda item: (item[0], item[1]))

    return {
        "entries": [
            {
                "log_id": entry["log_id"],
                "student_id": sid,
                "date": entry_date.isoformat(),
                "text": entry["text"],
            }
            for entry_date, _, entry in matched
        ]
    }
