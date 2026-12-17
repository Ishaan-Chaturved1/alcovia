from __future__ import annotations

from app.data_store import DataStore
from app.models import CallerContext, Role, ToolError

VALID_ROLES: tuple[Role, ...] = ("teen", "parent", "coach")


def authenticate_caller(store: DataStore, caller_id: str, role: str) -> CallerContext:
    """
    Centralized authentication and authorization-scope resolution.

    1. Validates caller_id and role format.
    2. Verifies caller_id exists in the dataset.
    3. Verifies supplied role matches the caller's actual registered role.
    4. Resolves the exact set of student_ids the caller is permitted to access.
    """
    if not isinstance(caller_id, str) or not caller_id.strip():
        raise ToolError("invalid_request", "caller_id must be a non-empty string.")
    if not isinstance(role, str) or role not in VALID_ROLES:
        raise ToolError(
            "invalid_request",
            f"role must be one of: {', '.join(VALID_ROLES)}.",
        )

    clean_id = caller_id.strip()

    student_ids_all = {s["student_id"]: s for s in store.students}
    parent_map = {p["parent_id"]: p for p in store.parents}
    coach_map = {c["coach_id"]: c for c in store.coaches}

    actual_role: Role | None = None
    if clean_id in student_ids_all:
        actual_role = "teen"
    elif clean_id in parent_map:
        actual_role = "parent"
    elif clean_id in coach_map:
        actual_role = "coach"

    if actual_role is None:
        raise ToolError("forbidden", "Caller identity is not recognized.")

    if actual_role != role:
        raise ToolError(
            "forbidden",
            "Supplied role does not match the caller's registered role.",
        )

    if actual_role == "teen":
        authorized = frozenset({clean_id})
    elif actual_role == "parent":
        parent_rec = parent_map[clean_id]
        listed_by_parent = set(parent_rec.get("student_ids", []))
        linked_on_student = {
            sid
            for sid, s in student_ids_all.items()
            if clean_id in s.get("parent_ids", [])
        }
        authorized = frozenset(listed_by_parent & linked_on_student)
    else:  # coach
        coach_rec = coach_map[clean_id]
        listed_by_coach = set(coach_rec.get("student_ids", []))
        assigned_on_student = {
            sid
            for sid, s in student_ids_all.items()
            if s.get("coach_id") == clean_id
        }
        authorized = frozenset(listed_by_coach & assigned_on_student)

    return CallerContext(
        caller_id=clean_id,
        role=actual_role,
        authorized_student_ids=authorized,
    )
