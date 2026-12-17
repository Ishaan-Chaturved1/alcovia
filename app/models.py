from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field

ErrorCode = Literal["forbidden", "not_found", "invalid_request", "needs_clarification"]
Role = Literal["teen", "parent", "coach"]


class ToolError(Exception):
    """Application-level error mapped to the standardized API error contract."""

    def __init__(self, code: ErrorCode, message: str) -> None:
        super().__init__(message)
        self.code: ErrorCode = code
        self.message: str = message


@dataclass(frozen=True)
class CallerContext:
    """Verified caller identity and the set of student IDs they may access."""

    caller_id: str
    role: Role
    authorized_student_ids: frozenset[str]


class ToolCallRequest(BaseModel):
    """Incoming HTTP request body for POST /tools/{tool_name}."""

    model_config = ConfigDict(extra="forbid")

    caller_id: str
    role: str
    args: dict[str, Any] = Field(default_factory=dict)


def ok_response(data: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "data": data}


def error_response(code: ErrorCode, message: str) -> dict[str, Any]:
    return {"ok": False, "error": {"code": code, "message": message}}
