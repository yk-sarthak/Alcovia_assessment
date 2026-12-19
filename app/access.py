"""The only place that decides who may see or act on which student."""
from dataclasses import dataclass

from .errors import ToolError

ROLES = ("teen", "parent", "coach")


@dataclass(frozen=True)
class Caller:
    id: str
    role: str


def authenticate(store, caller_id, role) -> Caller:
    """caller_id/role come from the logged-in app. They must name a real person of that role."""
    if role not in ROLES:
        raise ToolError("invalid_request", f"role must be one of {', '.join(ROLES)}.")
    if not isinstance(caller_id, str) or not caller_id.strip():
        raise ToolError("invalid_request", "caller_id must be a non-empty string.")
    caller_id = caller_id.strip()
    known = {"teen": store.students, "parent": store.parents, "coach": store.coaches}[role]
    if caller_id not in known:
        raise ToolError("forbidden", "caller_id does not match a known user with that role.")
    return Caller(caller_id, role)


def _may_access(store, caller: Caller, student: dict) -> bool:
    """Both sides of every relationship must agree (student record AND parent/coach record)."""
    sid = student["student_id"]
    if caller.role == "teen":
        return caller.id == sid
    if caller.role == "parent":
        return caller.id in student["parent_ids"] and sid in store.parents[caller.id]["student_ids"]
    return caller.id == student["coach_id"] and sid in store.coaches[caller.id]["student_ids"]


def visible_students(store, caller: Caller) -> list:
    return sorted((s for s in store.students.values() if _may_access(store, caller, s)),
                  key=lambda s: s["student_id"])


def require_student(store, caller: Caller, student_id: str) -> dict:
    student = store.students.get(student_id.strip().upper())
    if student is None:
        raise ToolError("not_found", f"No student with id {student_id}.")
    if not _may_access(store, caller, student):
        raise ToolError("forbidden", "You are not allowed to access this student.")
    return student