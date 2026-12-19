import re
from datetime import date

from .data import db, next_id, save_action, to_date, to_time
from .rules import ToolError, check_reschedule, get_student, my_students

STOP_WORDS = [
    "a", "an", "the", "is", "are", "was", "were", "be", "do", "does", "did", "can", "could", "i", "we", "you",
    "my", "our", "your", "me", "to", "of", "for", "in", "on", "at", "and", "or", "how", "what", "when", "where",
    "who", "why", "which", "it", "this", "that", "there", "any", "with", "about", "get", "if", "as", "by", "from",
    "have", "has",
]
SYNONYMS = {
    "move": "reschedule",
    "postpone": "reschedule",
    "holiday": "break",
    "vacation": "break",
    "fee": "payment",
    "price": "payment",
    "cost": "payment",
    "pay": "payment",
}


def check_args(args, schema):
    if not isinstance(args, dict):
        raise ToolError("invalid_request", "args must be a JSON object.")

    allowed = list(schema["properties"])
    for key in args:
        if key not in allowed:
            raise ToolError("invalid_request", f"Unknown argument '{key}'. Allowed: {', '.join(allowed)}.")

    clean = {}
    for key in args:
        value = args[key]
        if value is None:
            continue
        if not isinstance(value, str):
            raise ToolError("invalid_request", f"Argument '{key}' must be a string.")
        clean[key] = value.strip()

    for key in schema["required"]:
        if key not in clean or clean[key] == "":
            raise ToolError("invalid_request", f"Missing required argument '{key}'.")
    return clean


def pick_student(caller, args, may_use_only_student):
    if args.get("student_id"):
        return get_student(caller, args["student_id"])

    students = my_students(caller)
    if may_use_only_student and len(students) == 1:
        return students[0]
    if len(students) == 0:
        raise ToolError("forbidden", "You are not linked to any student.")

    options = []
    for student in students:
        options.append(f"{student['student_id']} ({student['name']})")
    raise ToolError("needs_clarification", "Which student is this about? Pass student_id. Options: " + ", ".join(options) + ".")


def read_date(args, key):
    if key not in args:
        return None
    try:
        return date.fromisoformat(args[key])
    except ValueError:
        raise ToolError("invalid_request", f"'{key}' must be a date like 2026-12-21.") from None


def session_view(session):
    return {
        "session_id": session["session_id"],
        "student_id": session["student_id"],
        "type": session["type"],
        "mentor_name": session["mentor_name"],
        "start": session["start"].isoformat(),
        "duration_min": session["duration_min"],
        "status": session["status"],
        "summary": session["summary_for_family"] or None,
    }


def list_students(caller, args):
    name = args.get("name", "").lower()
    students = []
    for student in my_students(caller):
        if name in student["name"].lower():
            students.append(
                {
                    "student_id": student["student_id"],
                    "name": student["name"],
                    "grade": student["grade"],
                    "coach_id": student["coach_id"],
                    "status": student["status"],
                }
            )
    return {"students": students}


def roadmap_warnings(roadmap):
    updated = to_date(roadmap["updated_at"])
    warnings = []
    for log in db["progress"]:
        if log["student_id"] != roadmap["student_id"] or log["date"] <= updated:
            continue
        text = log["text"].lower()
        if "pending" not in text and "not submitted" not in text:
            continue
        for goal in roadmap["goals"]:
            for milestone in goal["milestones"]:
                if milestone["status"] == "done" and f"'{milestone['title']}'" in log["text"]:
                    warnings.append(
                        f"Milestone {milestone['milestone_id']} is marked done on the roadmap (updated {roadmap['updated_at']}), "
                        f"but progress entry {log['log_id']} dated {log['date'].isoformat()} says it is still pending."
                    )
    return warnings


def get_roadmap(caller, args):
    student = pick_student(caller, args, True)
    roadmap = db["roadmaps"].get(student["student_id"])
    if roadmap is None:
        raise ToolError("not_found", "This student has no roadmap yet.")

    data = {
        "student_id": roadmap["student_id"],
        "updated_at": roadmap["updated_at"],
        "goals": roadmap["goals"],
    }
    warnings = roadmap_warnings(roadmap)
    if len(warnings) > 0:
        data["warnings"] = warnings
    return data


def session_order(session):
    return (session["start"], session["session_id"])


def list_sessions(caller, args):
    status = args.get("status")
    if status not in (None, "upcoming", "past"):
        raise ToolError("invalid_request", "status must be 'upcoming' or 'past'.")

    student = pick_student(caller, args, True)
    now = db["now"]
    sessions = []
    for session in db["sessions"].values():
        if session["student_id"] != student["student_id"]:
            continue
        if status == "upcoming" and not (session["status"] == "scheduled" and session["start"] >= now):
            continue
        if status == "past" and not session["start"] < now:
            continue
        sessions.append(session)

    sessions.sort(key=session_order)
    result = []
    for session in sessions:
        result.append(session_view(session))
    return {"sessions": result}


def get_progress(caller, args):
    student = pick_student(caller, args, True)
    start = read_date(args, "from")
    end = read_date(args, "to")
    if start is not None and end is not None and start > end:
        raise ToolError("invalid_request", "'from' must not be after 'to'.")

    entries = []
    for log in db["progress"]:
        if log["student_id"] != student["student_id"]:
            continue
        if start is not None and log["date"] < start:
            continue
        if end is not None and log["date"] > end:
            continue
        entries.append(
            {
                "log_id": log["log_id"],
                "student_id": log["student_id"],
                "date": log["date"].isoformat(),
                "text": log["text"],
            }
        )
    return {"entries": entries}


def get_words(sentence):
    words = []
    for word in re.findall(r"[a-z0-9]+", sentence.lower()):
        if word in STOP_WORDS:
            continue
        if word.endswith("s") and len(word) > 3:
            word = word[:-1]
        if word in SYNONYMS:
            word = SYNONYMS[word]
        if word not in words:
            words.append(word)
    return words


def get_points(item):
    return item[0]


def search_faqs(caller, args):
    query_words = get_words(args["query"])
    if len(query_words) == 0:
        raise ToolError("needs_clarification", "The query has no searchable words. Ask the user what they want to know.")

    if caller["role"] == "coach":
        audiences = ["all", "internal"]
    else:
        audiences = ["all"]

    newest = {}
    for faq in db["faqs"]:
        if faq["audience"] not in audiences:
            continue
        question = faq["question"].strip().lower()
        if question not in newest or faq["updated_at"] > newest[question]["updated_at"]:
            newest[question] = faq

    scored = []
    for faq in newest.values():
        question_words = get_words(faq["question"])
        answer_words = get_words(faq["answer"])
        matches = 0
        points = 0
        for word in query_words:
            if word in question_words:
                matches += 1
                points += 3
            elif word in answer_words:
                matches += 1
                points += 1
        if matches * 2 >= len(query_words):
            scored.append((points, faq))

    scored.sort(key=get_points, reverse=True)

    results = []
    for points, faq in scored:
        if points * 2 < scored[0][0]:
            break
        results.append(
            {
                "faq_id": faq["faq_id"],
                "question": faq["question"],
                "answer": faq["answer"],
                "updated_at": faq["updated_at"],
            }
        )
        if len(results) == 5:
            break
    return {"results": results}


def reschedule_session(caller, args):
    session = db["sessions"].get(args["session_id"].upper())
    if session is None:
        raise ToolError("not_found", "No session with that id.")
    get_student(caller, session["student_id"])

    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", args["new_datetime"]):
        raise ToolError("needs_clarification", "new_datetime has a date but no time. Ask the user for the time.")
    try:
        new_start = to_time(args["new_datetime"])
    except (ValueError, OverflowError):
        raise ToolError("invalid_request", "new_datetime must look like 2026-12-28T17:30:00+05:30.") from None

    check_reschedule(session, new_start)

    old_start = session["start"]
    session["start"] = new_start
    result = {
        "student_id": session["student_id"],
        "session_id": session["session_id"],
        "old_start": old_start.isoformat(),
        "new_start": new_start.isoformat(),
    }
    save_action("reschedule_session", caller, args, result)
    return {"session": session_view(session)}


def escalate_to_coach(caller, args):
    student = pick_student(caller, args, False)
    if len(args["reason"]) > 60:
        raise ToolError("invalid_request", "reason must be at most 60 characters.")
    if len(args["summary"]) > 2000:
        raise ToolError("invalid_request", "summary must be at most 2000 characters.")

    task = {
        "task_id": next_id("T"),
        "student_id": student["student_id"],
        "coach_id": student["coach_id"],
        "reason": args["reason"],
    }
    result = dict(task)
    result["summary"] = args["summary"]
    save_action("escalate_to_coach", caller, args, result)
    return {"task": task}


def log_feedback(caller, args):
    student = pick_student(caller, args, False)
    if len(args["text"]) > 2000:
        raise ToolError("invalid_request", "text must be at most 2000 characters.")

    feedback = {
        "feedback_id": next_id("FB"),
        "student_id": student["student_id"],
    }
    result = dict(feedback)
    result["text"] = args["text"]
    save_action("log_feedback", caller, args, result)
    return {"feedback": feedback}


READ_STUDENT_ID = {
    "type": "string",
    "description": "Student id such as 'ST012', from list_students. May be left out only by a caller who acts for exactly one student.",
}
ACTION_STUDENT_ID = {
    "type": "string",
    "description": "Student id such as 'ST012', from list_students. Always pass it; if unsure which student, ask the user.",
}

TOOL_LIST = [
    {
        "name": "list_students",
        "description": (
            "List the students the current caller may act for: a teen sees only themselves, a parent their children, "
            "a coach their assigned students. Call this first to get the student_id other tools need. Optional 'name' "
            "filters by part of the name, ignoring case. Returns an empty list when nobody matches."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Optional part of a student's name, e.g. 'tara'."},
            },
            "required": [],
            "additionalProperties": False,
        },
        "run": list_students,
    },
    {
        "name": "get_roadmap",
        "description": (
            "Get one student's roadmap: goals, each with milestones (status done, in_progress or not_started, and "
            "due_date), plus 'updated_at'. Use it for 'what is left on the roadmap?'. If 'warnings' is present the data "
            "contradicts itself, so tell the user rather than stating that milestone's status as fact. Returns "
            "not_found when the student has no roadmap yet."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"student_id": READ_STUDENT_ID},
            "required": [],
            "additionalProperties": False,
        },
        "run": get_roadmap,
    },
    {
        "name": "list_sessions",
        "description": (
            "List a student's mentor sessions sorted by start time, in IST. status='upcoming' means scheduled and not "
            "yet started. status='past' means already started or finished (a past session still marked 'scheduled' "
            "just never had its status updated). Leave status out to get everything, including cancelled sessions. "
            "'summary' is the note for the family and is null when there is none. Use it for 'when is my next session?'."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "student_id": READ_STUDENT_ID,
                "status": {
                    "type": "string",
                    "description": "Optional filter: 'upcoming' or 'past'.",
                    "enum": ["upcoming", "past"],
                },
            },
            "required": [],
            "additionalProperties": False,
        },
        "run": list_sessions,
    },
    {
        "name": "get_progress",
        "description": (
            "Get a student's dated progress entries, oldest first. Optional 'from' and 'to' (YYYY-MM-DD, both included) "
            "limit the range. An empty list means nothing was logged in that range, not that the student did nothing."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "student_id": READ_STUDENT_ID,
                "from": {"type": "string", "description": "Start date, YYYY-MM-DD."},
                "to": {"type": "string", "description": "End date, YYYY-MM-DD."},
            },
            "required": [],
            "additionalProperties": False,
        },
        "run": get_progress,
    },
    {
        "name": "search_faqs",
        "description": (
            "Search the programme FAQs (sessions, rescheduling rules, payments, refunds, workshops, support, privacy). "
            "Pass the user's question as 'query'. Results are best match first and only current entries are returned. "
            "An empty list means the FAQs do not answer it: say so instead of guessing, and consider escalate_to_coach."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "The question in plain words, e.g. 'how long is a mentor session'."},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
        "run": search_faqs,
    },
    {
        "name": "reschedule_session",
        "description": (
            "Move one scheduled session to a new time. Allowed only if the session starts at least 12 hours from now, "
            "the new time is at least 12 hours from now and not between 30 December and 3 January, and the student has "
            "used fewer than 3 reschedules this month. This changes a real family's week, so call it only when the user "
            "clearly asked for this exact session and time. Errors: forbidden = not your session or a programme rule "
            "forbids it; invalid_request = bad time or a session that cannot be moved; needs_clarification = the new "
            "time has a date but no time of day."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "description": "Session id such as 'S005', from list_sessions."},
                "new_datetime": {
                    "type": "string",
                    "description": "New start as ISO 8601, e.g. '2026-12-28T17:30:00+05:30'. Without an offset, IST is assumed.",
                },
            },
            "required": ["session_id", "new_datetime"],
            "additionalProperties": False,
        },
        "run": reschedule_session,
    },
    {
        "name": "escalate_to_coach",
        "description": (
            "Create a task for the student's coach when a human is needed: a mentor change, a complaint, a wellbeing "
            "worry, a schedule problem the tools cannot fix, or a question the FAQs do not answer. Nothing is sent "
            "immediately; the coach picks the task up. Write 'summary' so the coach understands without reading the "
            "chat. For feedback that needs no action, use log_feedback instead."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "student_id": ACTION_STUDENT_ID,
                "reason": {
                    "type": "string",
                    "description": "Short category such as 'mentor_change', 'complaint', 'schedule_conflict', 'wellbeing' or 'other'.",
                },
                "summary": {"type": "string", "description": "What happened and what is being asked, in a few sentences."},
            },
            "required": ["reason", "summary"],
            "additionalProperties": False,
        },
        "run": escalate_to_coach,
    },
    {
        "name": "log_feedback",
        "description": (
            "Record feedback or a complaint about the programme, a session or a mentor against a student. It is stored "
            "for the team and triggers no follow-up, so use escalate_to_coach if someone must act. Pass the user's own "
            "words in 'text'."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "student_id": ACTION_STUDENT_ID,
                "text": {"type": "string", "description": "The feedback, in the user's words."},
            },
            "required": ["text"],
            "additionalProperties": False,
        },
        "run": log_feedback,
    },
]

TOOLS = {}
for tool in TOOL_LIST:
    TOOLS[tool["name"]] = tool