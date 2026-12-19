from conftest import code


def test_sessions_are_deduplicated_sorted_and_in_ist(call):
    sessions = call("list_sessions", "P012", "parent", student_id="ST012")["data"]["sessions"]
    assert [s["session_id"] for s in sessions] == ["S058", "S059", "S057", "S060"]
    assert all(s["start"].endswith("+05:30") for s in sessions)


def test_utc_times_are_compared_as_real_moments(call):
    upcoming = call("list_sessions", "P008", "parent", student_id="ST007", status="upcoming")["data"]["sessions"]
    assert upcoming[0]["session_id"] == "S007" and upcoming[0]["start"] == "2026-12-21T11:30:00+05:30"
    past = call("list_sessions", "P010", "parent", student_id="ST010", status="past")["data"]["sessions"]
    assert "S008" in [s["session_id"] for s in past]


def test_old_scheduled_session_is_past_and_cancelled_is_not_upcoming(call):
    upcoming = [s["session_id"] for s in call("list_sessions", "P002", "parent", student_id="ST002", status="upcoming")["data"]["sessions"]]
    past = [s["session_id"] for s in call("list_sessions", "P002", "parent", student_id="ST002", status="past")["data"]["sessions"]]
    assert "S006" in past and "S006" not in upcoming
    cancelled = call("list_sessions", "P005", "parent", student_id="ST004", status="upcoming")["data"]["sessions"]
    assert "S009" not in [s["session_id"] for s in cancelled]
    assert "S009" in [s["session_id"] for s in call("list_sessions", "P005", "parent", student_id="ST004")["data"]["sessions"]]


def test_summary_comes_from_the_family_note_only(call):
    sessions = {s["session_id"]: s for s in call("list_sessions", "P010", "parent", student_id="ST010")["data"]["sessions"]}
    assert sessions["S008"]["summary"] == "Reviewed progress and set tasks for next week."
    assert sessions["S052"]["summary"] is None


def test_bad_status_filter(call):
    assert code(call("list_sessions", "P001", "parent", student_id="ST001", status="soon")) == "invalid_request"


def test_progress_dates_ids_and_order_are_cleaned(call):
    entries = call("get_progress", "P002", "parent", student_id="ST002")["data"]["entries"]
    assert [e["date"] for e in entries] == sorted(e["date"] for e in entries)
    assert "2026-12-17" in [e["date"] for e in entries]
    assert "L010" in [e["log_id"] for e in call("get_progress", "P003", "parent", student_id="ST003")["data"]["entries"]]


def test_progress_range(call):
    entries = call("get_progress", "P003", "parent", student_id="ST003", **{"from": "2026-11-02", "to": "2026-11-07"})["data"]["entries"]
    assert [e["log_id"] for e in entries] == ["L010", "L009", "L011"]
    assert call("get_progress", "P003", "parent", student_id="ST003", **{"from": "2027-01-01"})["data"]["entries"] == []
    assert code(call("get_progress", "P003", "parent", student_id="ST003", **{"from": "yesterday"})) == "invalid_request"
    assert code(call("get_progress", "P003", "parent", student_id="ST003", **{"from": "2026-12-01", "to": "2026-11-01"})) == "invalid_request"


def test_new_student_without_roadmap(call):
    assert code(call("get_roadmap", "P015", "parent", student_id="ST015")) == "not_found"
    assert call("get_progress", "P015", "parent", student_id="ST015")["data"]["entries"] == []


def test_roadmap_that_conflicts_with_a_newer_log_is_flagged(call):
    data = call("get_roadmap", "P002", "parent", student_id="ST002")["data"]
    assert len(data["warnings"]) == 1 and "ST002-G1-M2" in data["warnings"][0] and "L057" in data["warnings"][0]
    assert "warnings" not in call("get_roadmap", "P001", "parent", student_id="ST001")["data"]


def test_student_name_is_cleaned(call):
    assert call("list_students", "P011", "parent")["data"]["students"][0]["name"] == "Aarav Khanna"


def test_missing_student_id(call):
    assert call("get_roadmap", "P001", "parent")["data"]["student_id"] == "ST001"
    assert code(call("get_roadmap", "P004", "parent")) == "needs_clarification"
    assert code(call("get_roadmap", "C01", "coach")) == "needs_clarification"


def test_faq_returns_only_the_newest_version(call):
    results = call("search_faqs", "P001", "parent", query="how do I reschedule a session")["data"]["results"]
    assert results[0]["faq_id"] == "F017" and "F002" not in [r["faq_id"] for r in results]
    refund = call("search_faqs", "P001", "parent", query="what is the refund policy")["data"]["results"]
    assert refund[0]["faq_id"] == "F018" and "F003" not in [r["faq_id"] for r in refund]


def test_internal_faqs_are_for_coaches_only(call):
    for caller, role in (("P001", "parent"), ("ST001", "teen")):
        results = call("search_faqs", caller, role, query="retention discount")["data"]["results"]
        assert "F020" not in [r["faq_id"] for r in results]
    assert call("search_faqs", "C01", "coach", query="retention discount")["data"]["results"][0]["faq_id"] == "F020"


def test_faq_ranking_and_empty_results(call):
    assert call("search_faqs", "ST004", "teen", query="how long is a mentor session")["data"]["results"][0]["faq_id"] == "F004"
    assert call("search_faqs", "P001", "parent", query="can we move the session")["data"]["results"][0]["faq_id"] == "F017"
    assert call("search_faqs", "P001", "parent", query="are there holidays")["data"]["results"][0]["faq_id"] == "F016"
    assert call("search_faqs", "P001", "parent", query="what is the capital of France")["data"]["results"] == []
    assert call("search_faqs", "P001", "parent", query="what is Ishaan's phone number")["data"]["results"] == []


def test_faq_query_must_be_valid(call):
    assert code(call("search_faqs", "P001", "parent", query="   ")) == "invalid_request"
    assert code(call("search_faqs", "P001", "parent")) == "invalid_request"
    assert code(call("search_faqs", "P001", "parent", query="what is it")) == "needs_clarification"