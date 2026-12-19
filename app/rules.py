from datetime import timedelta

from .data import db

NOTICE = timedelta(hours=12)
MONTHLY_LIMIT = 3


class ToolError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message


def login(caller_id, role):
    if role == "teen":
        users = db["students"]
    elif role == "parent":
        users = db["parents"]
    elif role == "coach":
        users = db["coaches"]
    else:
        raise ToolError("invalid_request", "role must be teen, parent or coach.")

    if not isinstance(caller_id, str) or caller_id not in users:
        raise ToolError("forbidden", "caller_id does not match a known user with that role.")
    return {"id": caller_id, "role": role}


def my_students(caller):
    students = []
    for student_id in sorted(db["students"]):
        student = db["students"][student_id]
        if caller["role"] == "teen":
            allowed = student["student_id"] == caller["id"]
        elif caller["role"] == "parent":
            allowed = caller["id"] in student["parent_ids"]
        else:
            allowed = student["coach_id"] == caller["id"]
        if allowed:
            students.append(student)
    return students


def get_student(caller, student_id):
    student_id = student_id.strip().upper()
    if student_id not in db["students"]:
        raise ToolError("not_found", "No student with that id.")
    for student in my_students(caller):
        if student["student_id"] == student_id:
            return student
    raise ToolError("forbidden", "You are not allowed to access this student.")


def in_winter_break(moment):
    if moment.month == 12 and moment.day >= 30:
        return True
    if moment.month == 1 and moment.day <= 3:
        return True
    return False


def count_reschedules(student_id):
    count = 0
    for action in db["actions"]:
        if action["action"] == "reschedule_session" and action["result"]["student_id"] == student_id:
            count += 1
    return count


def check_reschedule(session, new_start):
    now = db["now"]
    if session["status"] != "scheduled":
        raise ToolError("invalid_request", "Only scheduled sessions can be moved.")
    if session["start"] <= now:
        raise ToolError("invalid_request", "This session has already started or passed.")
    if session["start"] - now < NOTICE:
        raise ToolError("forbidden", "Sessions need at least 12 hours' notice to be rescheduled.")
    if new_start - now < NOTICE:
        raise ToolError("invalid_request", "The new time must be at least 12 hours from now.")
    if in_winter_break(new_start):
        raise ToolError("forbidden", "There are no sessions from 30 December to 3 January.")
    if count_reschedules(session["student_id"]) >= MONTHLY_LIMIT:
        raise ToolError("forbidden", "This student has used all 3 reschedules allowed this month.")