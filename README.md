# Alcovia Student Support API

A backend service that gives an AI assistant safe, permission-checked tools to look up student progress, roadmaps, sessions, and FAQs, or take actions like rescheduling a session and logging feedback.

## How to Run It

1. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```
2. **Start the server**
   ```bash
   uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
3. **Run the tests**
   ```bash
   pytest -v
   ```

## What the Server Offers

- `GET /tools` — Lists all 8 tools, what each one does, and what inputs it expects.
- `POST /tools/{tool_name}` — Runs a tool after checking who is calling and what they are allowed to see or change.
- `POST /reset` — Restores all data files back to their original state and clears the action log.

### The 8 Tools

| Tool | What it does |
|---|---|
| `list_students` | Shows the students you are allowed to view (optional name filter). |
| `get_roadmap` | Shows a student's goals and milestone statuses. |
| `list_sessions` | Shows upcoming or past mentoring sessions for a student. |
| `get_progress` | Shows a student's recorded progress notes (with optional date range). |
| `search_faqs` | Searches programme FAQs by keyword. |
| `reschedule_session` | Moves an upcoming session to a new date/time (if there is no conflict). |
| `escalate_to_coach` | Logs a follow-up task for the student's assigned coach. |
| `log_feedback` | Saves feedback about the programme to the action log. |

## Who Can Access What (Privacy Rules)

Every request includes a `caller_id` and `role` (`teen`, `parent`, or `coach`). Before any tool runs, the server checks that the ID exists and matches the role:

- **Teens** can only view or act on their **own** records.
- **Parents** can only view or act on **their linked children**.
- **Coaches** can only view or act on **students assigned to them**.
- **Private notes & internal FAQs**: Coach-only notes (`internal_note`) and internal FAQs are hidden from teens and parents.

## Quirks Found in the Dataset

While inspecting `data/`, we found and handled several real-world data issues:
- **Duplicate session (`S057`)**: Appears twice in `sessions.json`; duplicates are removed on load.
- **Different timezones (`S007`, `S008`)**: Some sessions use UTC (`Z`) instead of `+05:30`; all times are converted properly before comparing against `meta.json`'s clock.
- **Past session still marked scheduled (`S006`)**: Treated as `past` and blocked from rescheduling.
- **Cancelled session (`S009`)**: Hidden from `upcoming` sessions and blocked from rescheduling.
- **Inconsistent IDs, dates & names**: Lowercase `st003` (`L010`), `DD/MM/YYYY` dates (`L006`, `L023`, `L042`), and extra spaces in `" aarav khanna"` (`ST011`) are normalized automatically.
- **Missing records (`ST015`)**: Has no roadmap (`not_found`) and no progress logs (returns an empty list).
- **Updated FAQ policies**: Newer entries (`F017`, `F018`) rank above older ones (`F002`, `F003`).

## How Data & Actions Are Kept Safe

- **Platform clock (`meta.json`)**: The server uses `meta.json` as the current time instead of the computer's system clock.
- **Safe file updates**: Changes are written to a temporary file first and swapped in atomically so JSON files never get corrupted. If saving or logging fails during a reschedule, both memory and `sessions.json` are rolled back.
- **No accidental double-booking**: Rescheduling locks the data store while checking for student or mentor time conflicts.

## Known Limitations

- **Single-process server**: Concurrency locking works within one server process (`uvicorn` default), not across multiple worker processes (`--workers > 1`).
- **Rescheduling limits**: Teens, parents, and coaches can reschedule upcoming sessions as long as there is no time conflict; the FAQ's 12-hour notice and 3-per-month rules are not enforced.
- **Keyword FAQ search**: Matches words directly without an external AI/LLM search model.
