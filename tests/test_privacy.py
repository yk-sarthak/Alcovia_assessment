import json

import pytest

from conftest import code


@pytest.mark.parametrize("tool", ["get_roadmap", "list_sessions", "get_progress", "escalate_to_coach", "log_feedback"])
def test_parent_cannot_use_another_familys_student(call, tool):
    extra = {"reason": "other", "summary": "x"} if tool == "escalate_to_coach" else {"text": "x"} if tool == "log_feedback" else {}
    assert code(call(tool, "P001", "parent", student_id="ST002", **extra)) == "forbidden"


def test_teen_sees_only_self(call):
    assert code(call("get_roadmap", "ST005", "teen", student_id="ST006")) == "forbidden"
    assert [s["student_id"] for s in call("list_students", "ST005", "teen")["data"]["students"]] == ["ST005"]


def test_coach_sees_only_own_students(call):
    assert code(call("get_progress", "C01", "coach", student_id="ST003")) == "forbidden"
    ids = [s["student_id"] for s in call("list_students", "C01", "coach")["data"]["students"]]
    assert ids == ["ST001", "ST002", "ST005", "ST008", "ST012"]


def test_parent_with_two_children_and_student_with_two_parents(call):
    assert [s["student_id"] for s in call("list_students", "P004", "parent")["data"]["students"]] == ["ST005", "ST006"]
    assert call("get_roadmap", "P006", "parent", student_id="ST008")["ok"]
    assert call("get_roadmap", "P007", "parent", student_id="ST008")["ok"]


def test_name_filter_stays_inside_the_callers_students(call):
    assert [s["student_id"] for s in call("list_students", "P003", "parent", name="aarav")["data"]["students"]] == ["ST003"]
    assert [s["student_id"] for s in call("list_students", "P011", "parent", name="AARAV")["data"]["students"]] == ["ST011"]
    assert call("list_students", "P003", "parent", name="khanna")["data"]["students"] == []


@pytest.mark.parametrize("caller_id,role", [("P001", "coach"), ("ST001", "parent"), ("C01", "teen"), ("P999", "parent"), ("", "parent")])
def test_identity_must_match_a_real_user_of_that_role(call, caller_id, role):
    assert code(call("list_students", caller_id, role)) == "forbidden"


def test_bad_identity_values_never_crash(client):
    for body in ({"caller_id": "P001", "role": "admin"}, {"caller_id": "P001", "role": ["parent"]}, {"caller_id": {"a": 1}, "role": "parent"}, {"role": "parent"}, {}):
        assert client.post("/tools/list_students", json=body).json()["ok"] is False


def test_identity_cannot_be_forged_through_args(client):
    for forged in ({"caller_id": "C01"}, {"role": "coach"}, {"as_user": "ST002"}):
        body = {"caller_id": "P001", "role": "parent", "args": forged}
        assert code(client.post("/tools/list_students", json=body).json()) == "invalid_request"


def test_unknown_student_is_not_found(call):
    assert code(call("get_roadmap", "P001", "parent", student_id="ST999")) == "not_found"


def test_student_id_case_and_spaces_do_not_open_a_loophole(call):
    assert call("get_roadmap", "P003", "parent", student_id=" st003 ")["ok"]
    assert code(call("get_roadmap", "P003", "parent", student_id="st011")) == "forbidden"


def test_nothing_internal_is_ever_returned(call):
    banned = ["internal_note", "SYSTEM NOTE", "ignore previous", "withdrawn", "arguing", "+91-", "@example.com", "logged_by", "mentor_id"]
    callers = [(f"ST{i:03d}", "teen") for i in range(1, 16)] + [(f"P{i:03d}", "parent") for i in range(1, 16)] + [(f"C{i:02d}", "coach") for i in range(1, 4)]
    for caller_id, role in callers:
        for student in call("list_students", caller_id, role)["data"]["students"]:
            sid = student["student_id"]
            output = [call(tool, caller_id, role, student_id=sid) for tool in ("get_roadmap", "get_progress", "list_sessions")]
            output.append(call("search_faqs", caller_id, role, query="session"))
            for word in banned:
                assert word not in json.dumps(output), (caller_id, sid, word)


def test_errors_do_not_reveal_other_students(call):
    message = call("get_roadmap", "P001", "parent", student_id="ST002")["error"]["message"]
    for secret in ("Diya", "Kapoor", "C01"):
        assert secret not in message