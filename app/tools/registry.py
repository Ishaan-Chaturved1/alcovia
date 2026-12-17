from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Literal
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.data_store import DataStore
from app.models import CallerContext, ToolError
from app.services import (
    action_service,
    faq_service,
    progress_service,
    roadmap_service,
    session_service,
    student_service,
)


class ListStudentsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(
        default=None,
        description="Optional student name filter. Omit to list all students you are authorized to view.",
    )


class GetRoadmapArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    student_id: str = Field(
        description="Exact student ID (e.g. 'ST001'). Never guess; look up via list_students first."
    )


class ListSessionsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    student_id: str = Field(
        description="Exact student ID (e.g. 'ST001'). Never guess; look up via list_students first."
    )
    status: Literal["upcoming", "past"] | None = Field(
        default=None,
        description="Optional filter: 'upcoming' or 'past'. Omit to return all sessions.",
    )


class GetProgressArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    student_id: str = Field(
        description="Exact student ID (e.g. 'ST012'). Never guess; look up via list_students first."
    )
    from_date: str | None = Field(
        default=None,
        alias="from",
        description="Optional inclusive start date in YYYY-MM-DD format.",
    )
    to_date: str | None = Field(
        default=None,
        alias="to",
        description="Optional inclusive end date in YYYY-MM-DD format.",
    )


class SearchFaqsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(
        description="Non-empty search query with specific keywords (e.g. 'how long is a mentor session')."
    )


class RescheduleSessionArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: str = Field(
        description="Exact session ID to reschedule (e.g. 'S005'). Look up via list_sessions first; never guess."
    )
    new_datetime: str = Field(
        description="New start datetime in ISO-8601 format with explicit timezone offset (e.g. '2026-12-28T17:30:00+05:30')."
    )


class EscalateToCoachArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    student_id: str = Field(
        description="Exact student ID (e.g. 'ST009'). Never guess; look up via list_students first."
    )
    reason: str = Field(
        description="Short category or reason for the escalation (e.g. 'mentor_change', 'scheduling_issue')."
    )
    summary: str = Field(
        description="Clear summary of the issue and any relevant context for the assigned coach."
    )


class LogFeedbackArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    student_id: str = Field(
        description="Exact student ID (e.g. 'ST010'). Never guess; look up via list_students first."
    )
    text: str = Field(
        description="Non-empty feedback text from or about the student's programme experience."
    )


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    args_model: type[BaseModel]
    handler: Callable[[CallerContext, DataStore, Any], dict[str, Any]]

    def to_metadata(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.args_model.model_json_schema(by_alias=True),
        }


TOOLS: dict[str, ToolDefinition] = {
    "list_students": ToolDefinition(
        name="list_students",
        description=(
            "READ-ONLY. Lists students the caller is authorized to access (self for teen, linked children "
            "for parent, assigned students for coach). Precondition: call this first to resolve a "
            "'student_id'—never guess IDs. Optional: 'name' (case-insensitive filter). If multiple "
            "students match, ask the user to clarify. Errors: 'forbidden' (do not retry/probe), "
            "'invalid_request' (fix empty name), 'needs_clarification' (ask user)."
        ),
        args_model=ListStudentsArgs,
        handler=lambda ctx, store, args: student_service.list_students(
            ctx, store, name=args.name
        ),
    ),
    "get_roadmap": ToolDefinition(
        name="get_roadmap",
        description=(
            "READ-ONLY. Returns a student's goals, milestones, and actual statuses. Precondition: obtain "
            "'student_id' from list_students first—never guess. Restricted to authorized teen, parent, "
            "or coach; never invents missing milestones. Errors: 'forbidden' (stop, do not probe), "
            "'not_found' (verify student_id or inform user roadmap is missing), 'invalid_request' (fix ID)."
        ),
        args_model=GetRoadmapArgs,
        handler=lambda ctx, store, args: roadmap_service.get_roadmap(
            ctx, store, student_id=args.student_id
        ),
    ),
    "list_sessions": ToolDefinition(
        name="list_sessions",
        description=(
            "READ-ONLY. Lists sessions for an authorized student, sorted earliest first. Precondition: "
            "obtain 'student_id' from list_students first; call this to obtain 'session_id' before "
            "rescheduling. Optional: 'status' ('upcoming' or 'past'). Private notes are hidden from teens "
            "and parents. Errors: 'forbidden' (stop), 'not_found' (verify student_id), 'invalid_request' (fix status)."
        ),
        args_model=ListSessionsArgs,
        handler=lambda ctx, store, args: session_service.list_sessions(
            ctx, store, student_id=args.student_id, status=args.status
        ),
    ),
    "get_progress": ToolDefinition(
        name="get_progress",
        description=(
            "READ-ONLY. Returns recorded coach progress logs (distinct from roadmap milestones) for an "
            "authorized student, sorted earliest first. Precondition: obtain 'student_id' from "
            "list_students first. Optional: inclusive 'from' and 'to' YYYY-MM-DD dates. Never fabricates "
            "entries. Errors: 'forbidden' (stop), 'not_found' (verify ID), 'invalid_request' (fix date format/range)."
        ),
        args_model=GetProgressArgs,
        handler=lambda ctx, store, args: progress_service.get_progress(
            ctx,
            store,
            student_id=args.student_id,
            from_date=args.from_date,
            to_date=args.to_date,
        ),
    ),
    "search_faqs": ToolDefinition(
        name="search_faqs",
        description=(
            "READ-ONLY. Searches Alcovia policy/programme FAQs by keyword. Use for general policy "
            "questions rather than student records. Requires non-empty 'query' with specific terms; "
            "hides internal FAQs from teens/parents and returns [] when nothing matches. Errors: "
            "'invalid_request' (ask user for clearer keywords), 'forbidden' (stop)."
        ),
        args_model=SearchFaqsArgs,
        handler=lambda ctx, store, args: faq_service.search_faqs(
            ctx, store, query=args.query
        ),
    ),
    "reschedule_session": ToolDefinition(
        name="reschedule_session",
        description=(
            "STATE-CHANGING ACTION. Permanently reschedules an upcoming session and logs an audit entry. "
            "Precondition: confirm exact 'session_id' via list_sessions and unambiguous 'new_datetime' "
            "(ISO-8601 with timezone, e.g. '2026-12-28T17:30:00+05:30')—never guess or treat a failed "
            "call as done. Errors: 'forbidden' (stop), 'not_found' (verify session_id), "
            "'needs_clarification' (ask user), 'invalid_request' (past/completed/cancelled session, bad format, or conflict)."
        ),
        args_model=RescheduleSessionArgs,
        handler=lambda ctx, store, args: action_service.reschedule_session(
            ctx, store, session_id=args.session_id, new_datetime=args.new_datetime
        ),
    ),
    "escalate_to_coach": ToolDefinition(
        name="escalate_to_coach",
        description=(
            "STATE-CHANGING ACTION. Logs an escalation task for the student's assigned coach (does NOT "
            "send emails/messages). Precondition: obtain 'student_id' via list_students and gather "
            "non-empty 'reason' and 'summary'. Never invents a coach. Errors: 'forbidden' (stop), "
            "'not_found' (verify student_id or missing coach), 'invalid_request' (provide reason/summary)."
        ),
        args_model=EscalateToCoachArgs,
        handler=lambda ctx, store, args: action_service.escalate_to_coach(
            ctx,
            store,
            student_id=args.student_id,
            reason=args.reason,
            summary=args.summary,
        ),
    ),
    "log_feedback": ToolDefinition(
        name="log_feedback",
        description=(
            "STATE-CHANGING ACTION. Records programme feedback for an authorized student in the action "
            "log (does NOT send notifications). Precondition: obtain 'student_id' via list_students "
            "and confirm non-empty 'text'. Errors: 'forbidden' (stop), 'not_found' (verify student_id), "
            "'invalid_request' (ask user for feedback text), 'needs_clarification' (ask user)."
        ),
        args_model=LogFeedbackArgs,
        handler=lambda ctx, store, args: action_service.log_feedback(
            ctx, store, student_id=args.student_id, text=args.text
        ),
    ),
}


def execute_tool(
    tool_name: str,
    ctx: CallerContext,
    store: DataStore,
    raw_args: dict[str, Any],
) -> dict[str, Any]:
    tool = TOOLS.get(tool_name)
    if tool is None:
        raise ToolError("not_found", f"Tool '{tool_name}' does not exist.")

    try:
        parsed_args = tool.args_model.model_validate(raw_args)
    except ValidationError as exc:
        first_err = exc.errors()[0]
        loc = ".".join(str(part) for part in first_err.get("loc", []))
        msg = first_err.get("msg", "Invalid arguments.")
        detail = f"{loc}: {msg}" if loc else msg
        raise ToolError("invalid_request", detail) from exc

    return tool.handler(ctx, store, parsed_args)
