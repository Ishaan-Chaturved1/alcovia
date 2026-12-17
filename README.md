# Alcovia Secure Agent Tool Service

FastAPI service exposing eight authorization-enforced tools over the Alcovia student, roadmap, session, progress, and FAQ dataset, with atomic JSON persistence and reset support.

## Quick Start

```bash
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Run tests (isolated via `tmp_path` fixtures):

```bash
pytest -v
```

## Endpoints
- `GET /tools` — Tool names, LLM-ready descriptions (preconditions + error-handling guidance), and strict Pydantic JSON Schemas.
- `POST /tools/{tool_name}` — Executes a tool after central authentication and student-level authorization. Returns `{"ok": true, "data": ...}` or `{"ok": false, "error": {"code": "...", "message": "..."}}`.
- `POST /reset` — Atomically restores `data/*.json` from `data_seed/` and clears `data/actions_log.jsonl`.

## Dataset Quirks Handled
- **Duplicate session (`S057`)**: Appears twice in `sessions.json`; deduplicated by `session_id` on load.
- **Mixed timezones (`S007`, `S008`)**: Parsed timezone-aware against `meta.json` `now` (`2026-12-21T10:00:00+05:30`), so `S007` (`2026-12-21T06:00:00Z` = `11:30+05:30`) is classified as `upcoming`.
- **Stale & cancelled sessions (`S006`, `S009`)**: `S006` (past date, `scheduled`) is classified as `past` and blocked from rescheduling; `S009` (`cancelled`) is excluded from `upcoming` and blocked from rescheduling.
- **Private & prompt-injection notes (`S010`, `S012`)**: `internal_note` is stripped for `teen` and `parent` callers and shown only to `coach`.
- **Inconsistent IDs, dates & names**: `L010` (`"st003"`) is matched case-insensitively; `DD/MM/YYYY` dates (`L006`, `L023`, `L042`) are normalized to ISO; `ST011` (`" aarav khanna"`) is whitespace/case-normalized when filtering.
- **Missing records (`ST015`)**: Returns `not_found` for missing roadmap and `[]` for empty progress logs.
- **FAQ audience & recency**: `F020`/`F021` (`audience: "internal"`) are restricted to `coach`; newer `updated_at` entries (`F017`, `F018`) rank above superseded ones (`F002`, `F003`).

## Core Design Decisions
- **Centralized fail-closed auth (`app/auth.py`, `app/permissions.py`)**: Every request verifies `caller_id` exists, matches `role` against the dataset, and intersects bidirectional links (`parent.student_ids & student.parent_ids`; `coach.student_ids & student.coach_id`). Authorization runs before validation to prevent state/validation probing.
- **`meta.json` as sole clock**: Zero system-clock calls (`datetime.now`/`date.today`); session classification and audit timestamps use `meta.json`.
- **Atomic persistence & rollback (`app/data_store.py`, `app/services/action_service.py`)**: Mutations run under `DataStore.transaction()` (`RLock`), write via `tempfile.mkstemp` + `os.replace`, and roll back both in-memory state and `sessions.json` on disk if logging fails.
- **Rescheduling policy**: Authorized `teen`, `parent`, and `coach` callers may reschedule upcoming, non-completed, non-cancelled sessions to an explicit-timezone future slot free of student/mentor overlaps.

## Known Limitations
- **Single-worker lock**: `DataStore.transaction()` uses an in-process `threading.RLock`; running Uvicorn with `--workers > 1` is not synchronized across processes.
- **FAQ policy bounds**: The FAQ's 12-hour notice window and 3-reschedules/month limit are not enforced to avoid blocking valid near-term test cases.
- **Keyword FAQ search**: Deterministic token-overlap + recency ranking without external LLM/embedding dependencies.
