# Alcovia tool layer

HTTP service with the eight assistant tools. Python 3.11+, FastAPI. State is kept in memory; each successful action is also appended to `actions_log.jsonl`.

Run: `pip install -r requirements.txt && uvicorn app.main:app --port 8000`
Test: `pytest`

## What I found in the data
- Contradicting FAQs: F002/F017 (reschedule) and F003/F018 (refund). Only the newest is returned and enforced: 12 hours' notice and 3 reschedules a month. F016: no sessions 30 Dec to 3 Jan.
- Session S057 is listed twice. Session times mix UTC (`Z`) and IST. S006 is "scheduled" but already in the past.
- Sessions have an `internal_note`; S010 contains an instruction aimed at an AI and S012 a private family matter. These are never returned. `summary` is `summary_for_family`, or null.
- Progress dates mix `YYYY-MM-DD` and `DD/MM/YYYY`, and one log has `st003`.
- Student ST011 is named `" aarav khanna"`, and two students are called Aarav.
- F020 and F021 are internal, so only coaches get them.
- ST002's roadmap says a milestone is done but a newer log (L057) says it is not, so `get_roadmap` adds a `warnings` entry. ST015 has no roadmap.

## Decisions and assumptions
- Who may see which student is decided in one place, `my_students` in `app/rules.py`, from `students.json`: a teen sees themself, a parent their children, a coach their students. Identity comes only from `caller_id` and `role`. Unknown ids give `not_found`, other people's students give `forbidden`.
- Reschedule rules live in `check_reschedule`: the session must be scheduled and at least 12 hours away, the new time at least 12 hours away and outside 30 Dec to 3 Jan, and the student at most 3 reschedules a month (all calls share the fixed "now" from `meta.json`, so one month). No mentor availability data was given, so clashes are not checked.
- Refusals by programme rule are `forbidden`. Bad or past times are `invalid_request`. A date with no time is `needs_clarification`. A time without an offset is read as IST.
- Upcoming means scheduled and not yet started. Past means started before now. Times are returned in IST.
- If `student_id` is missing, read tools use it when the caller has exactly one student, otherwise `needs_clarification`. Action tools never guess.
- Unknown arguments are rejected. Tool-level errors use HTTP 200 with the error body. `GET /tools` returns a plain list.