"""Programme rules for rescheduling, taken from the newest FAQ entries (F016, F017)."""
from datetime import timedelta

from .errors import ToolError

NOTICE = timedelta(hours=12)  # F017 (2026-09-01) supersedes F002's 24 hours
MONTHLY_LIMIT = 3  # F017 supersedes F002's 2 per month
BREAK_START, BREAK_END = (12, 30), (1, 3)  # F016: no sessions 30 Dec - 3 Jan, inclusive


def in_winter_break(moment) -> bool:
    month_day = (moment.month, moment.day)
    return month_day >= BREAK_START or month_day <= BREAK_END


def _overlaps(start_a, minutes_a, start_b, minutes_b) -> bool:
    return start_a < start_b + timedelta(minutes=minutes_b) and start_b < start_a + timedelta(minutes=minutes_a)


def check_reschedule(store, session: dict, new_start) -> None:
    """Raise ToolError unless moving `session` to `new_start` is allowed. All rules live here."""
    now = store.now
    if session["status"] != "scheduled":
        raise ToolError("invalid_request", f"Session {session['session_id']} is {session['status']}; only scheduled sessions can be moved.")
    if session["start"] <= now:
        raise ToolError("invalid_request", f"Session {session['session_id']} has already started or passed, so it cannot be moved.")
    if session["start"] - now < NOTICE:
        raise ToolError("forbidden", "Sessions need at least 12 hours' notice to be rescheduled; this one starts too soon.")
    if new_start == session["start"]:
        raise ToolError("invalid_request", "new_datetime is the same as the current start time.")
    if new_start - now < NOTICE:
        raise ToolError("invalid_request", "new_datetime must be at least 12 hours from now.")
    if in_winter_break(new_start):
        raise ToolError("forbidden", "There are no sessions from 30 December to 3 January (winter break). Pick another date.")

    used = sum(1 for a in store.actions if a["action"] == "reschedule_session"
               and a["result"]["student_id"] == session["student_id"]
               and (a["at"][:7] == now.isoformat()[:7]))
    if used >= MONTHLY_LIMIT:
        raise ToolError("forbidden", f"This student has already used all {MONTHLY_LIMIT} reschedules allowed this month.")

    for other in store.sessions.values():
        if other["session_id"] == session["session_id"] or other["status"] != "scheduled":
            continue
        same_student = other["student_id"] == session["student_id"]
        same_mentor = other["mentor_id"] == session["mentor_id"]
        if (same_student or same_mentor) and _overlaps(new_start, session["duration_min"], other["start"], other["duration_min"]):
            who = "the student" if same_student else "the mentor"
            raise ToolError("invalid_request", f"That time clashes with another session for {who}. Pick a different time.")