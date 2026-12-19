import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG_FILE = ROOT / "actions_log.jsonl"
IST = timezone(timedelta(hours=5, minutes=30))

db = {}


def read_json(filename):
    path = ROOT / "data" / filename
    return json.loads(path.read_text(encoding="utf-8"))


def to_time(text):
    text = text.strip().replace("Z", "+00:00")
    moment = datetime.fromisoformat(text)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=IST)
    return moment.astimezone(IST)


def to_date(text):
    text = text.strip()
    if "/" in text:
        day, month, year = text.split("/")
        return date(int(year), int(month), int(day))
    return date.fromisoformat(text)


def clean_name(name):
    name = " ".join(name.split())
    if name.islower():
        name = name.title()
    return name


def log_order(log):
    return (log["date"], log["log_id"])


def load():
    db["now"] = to_time(read_json("meta.json")["now"])

    db["students"] = {}
    for student in read_json("students.json"):
        student["name"] = clean_name(student["name"])
        db["students"][student["student_id"]] = student

    db["parents"] = {}
    for parent in read_json("parents.json"):
        db["parents"][parent["parent_id"]] = parent

    db["coaches"] = {}
    for coach in read_json("coaches.json"):
        db["coaches"][coach["coach_id"]] = coach

    db["roadmaps"] = {}
    for roadmap in read_json("roadmaps.json"):
        db["roadmaps"][roadmap["student_id"]] = roadmap

    db["faqs"] = read_json("faqs.json")

    db["sessions"] = {}
    for session in read_json("sessions.json"):
        if session["session_id"] in db["sessions"]:
            continue
        session["start"] = to_time(session["start"])
        db["sessions"][session["session_id"]] = session

    db["progress"] = []
    for log in read_json("progress_logs.json"):
        log["student_id"] = log["student_id"].strip().upper()
        log["date"] = to_date(log["date"])
        db["progress"].append(log)
    db["progress"].sort(key=log_order)

    db["actions"] = []
    db["counts"] = {"T": 0, "FB": 0}
    LOG_FILE.write_text("", encoding="utf-8")


def next_id(prefix):
    db["counts"][prefix] += 1
    number = db["counts"][prefix]
    return f"{prefix}-{number:04d}"


def save_action(action, caller, args, result):
    entry = {
        "action": action,
        "caller_id": caller["id"],
        "role": caller["role"],
        "args": args,
        "result": result,
    }
    db["actions"].append(entry)
    with LOG_FILE.open("a", encoding="utf-8") as file:
        file.write(json.dumps(entry) + "\n")