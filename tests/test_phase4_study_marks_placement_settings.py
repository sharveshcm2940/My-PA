"""Phase 4 tests: SGPA/CGPA retake & boundary math, end-sem substitution, spaced review, cutoffs, export & delete."""

from __future__ import annotations

from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.services.academics_service import percentage_to_grade_point


def _signup_and_get_csrf(client: TestClient, email: str = "phase4@svce.ac.in") -> str:
    csrf = client.get("/auth/csrf").json()["csrf_token"]
    resp = client.post(
        "/auth/signup",
        json={"email": email, "name": "Phase Four", "password": "StrongPassword!4"},
        headers={"X-CSRF-Token": csrf},
    )
    assert resp.status_code == 201
    return resp.json()["csrf_token"]


def test_phase4_sgpa_cgpa_failed_retake_zero_credit_and_boundary_rounding(client: TestClient) -> None:
    """Verify 0-credit courses, failed course GP=0, retake superseding fail, and boundary rounding."""
    # Semester 1: Failed CS101 (4 cr, GP=0), Passed CS102 (4 cr, GP=8.0), 0-credit Constitution (GP=10 ignored)
    client.post(
        "/academics/courses",
        json={"code": "CS101", "name": "C Programming", "credits": 4.0, "semester": 1, "grade_point": 0.0, "status": "completed"},
    )
    client.post(
        "/academics/courses",
        json={"code": "CS102", "name": "Discrete Math", "credits": 4.0, "semester": 1, "grade_point": 8.0, "status": "completed"},
    )
    client.post(
        "/academics/courses",
        json={"code": "IC000", "name": "Constitution", "credits": 0.0, "semester": 1, "grade_point": 10.0, "status": "completed"},
    )
    # Semester 2: Retake CS101 (4 cr, GP=8.0, is_retake=True) -> supersedes failed CS101 in cumulative CGPA!
    client.post(
        "/academics/courses",
        json={"code": "CS101", "name": "C Programming (Retake)", "credits": 4.0, "semester": 2, "grade_point": 8.0, "is_retake": True, "status": "completed"},
    )

    summary = client.get("/academics/cgpa").json()
    sems = {s["semester"]: s for s in summary["semesters"]}
    # Sem 1 SGPA: (4*0 + 4*8) / 8 = 4.00 (0-credit IC000 ignored)
    assert sems[1]["credits"] == 8.0
    assert sems[1]["sgpa"] == 4.0
    # Sem 2 SGPA: 8.00
    assert sems[2]["sgpa"] == 8.0
    # Cumulative CGPA supersedes failed Sem 1 CS101 with Sem 2 retake CS101: (4*8 + 4*8) / 8 = 8.00
    assert summary["completed_credits"] == 8.0
    assert summary["recorded_cgpa"] == 8.0

    # Boundary rounding test on grading thresholds (89.99 -> 9.0 A+, 90.0 -> 10.0 O)
    assert percentage_to_grade_point(89.99) == 9.0
    assert percentage_to_grade_point(90.0) == 10.0
    assert percentage_to_grade_point(39.99) == 0.0
    assert percentage_to_grade_point(40.0) == 5.0


def test_phase4_endsem_calculator_substitution_and_impossible_target(client: TestClient) -> None:
    """Substitute returned end-sem marks back into grading scale and verify impossible targets."""
    ml = client.post(
        "/academics/courses",
        json={"code": "IT22601", "name": "Machine Learning", "credits": 3.0, "semester": 6},
    ).json()
    nlp = client.post(
        "/academics/courses",
        json={"code": "IT22602", "name": "NLP", "credits": 3.0, "semester": 6},
    ).json()

    # Earned 20/50 -> 20% weighted earned out of 50% internal weightage; remaining 50% end-sem (max 100)
    for cid in (ml["id"], nlp["id"]):
        client.post(
            "/academics/assessments",
            json={"course_id": cid, "title": "Internal 1", "kind": "midterm", "marks_obtained": 20.0, "max_marks": 50.0, "weightage": 50.0},
        )
        client.post(
            "/academics/assessments",
            json={"course_id": cid, "title": "End Sem", "kind": "exam", "exam_date": "2027-04-20", "max_marks": 100.0, "weightage": 50.0},
        )

    # Target SGPA 7.0 -> needs 60% total -> 60 - 20 = 40 weighted pts from 50% weight -> 80/100 marks
    feasible = client.post("/academics/cgpa/endsem-targets", json={"semester": 6, "target_sgpa": 7.0}).json()
    assert feasible["is_feasible"] is True
    assert feasible["achieved_sgpa_with_plan"] >= 7.0
    for c in feasible["courses"]:
        assert c["is_achievable"] is True
        assert c["needed_endsem_marks"] == 80.0
        total_pct = c["earned_weighted_points"] + (c["needed_endsem_marks"] / c["endsem_max_marks"]) * c["endsem_weightage"]
        assert percentage_to_grade_point(total_pct) == c["target_grade_point"]

    # Max possible is 20 + 50 = 70% -> GP 8.0; target 9.0 is mathematically impossible!
    impossible = client.post("/academics/cgpa/endsem-targets", json={"semester": 6, "target_sgpa": 9.0}).json()
    assert impossible["is_feasible"] is False
    assert impossible["achieved_sgpa_with_plan"] == 8.0
    assert any("impossible" in step.lower() or "cannot reach" in step.lower() for step in impossible["working"])


def test_phase4_study_sessions_weak_points_and_1_3_7_21_spaced_schedule(client: TestClient) -> None:
    """Pomodoro study sessions log to courses; teaching quiz weak points advance 1, 3, 7, 21 days."""
    course = client.post(
        "/academics/courses",
        json={"code": "IT22609", "name": "InfoSec", "credits": 3.0, "semester": 6},
    ).json()
    topic = client.post(
        f"/academics/courses/{course['id']}/topics",
        json={"name": "RSA Public Key Cryptography", "estimated_minutes": 45},
    ).json()

    # Log Pomodoro session to course
    sess = client.post(
        "/academics/study-sessions",
        json={"course_id": course["id"], "topic_id": topic["id"], "duration_minutes": 25, "mode": "pomodoro", "notes": "Derivations"},
    )
    assert sess.status_code == 201
    assert sess.json()["course_code"] == "IT22609"
    sessions = client.get(f"/academics/study-sessions?course_id={course['id']}").json()
    assert len(sessions) == 1
    assert sessions[0]["duration_minutes"] == 25

    # Teaching session -> submit 1 wrong answer -> verify 1 -> 3 -> 7 -> 21 day intervals
    started = client.post("/academics/teach/start", json={"topic_id": topic["id"]}).json()
    wrong_answers = ["no idea"] * len(started["questions"])
    submitted = client.post(
        f"/academics/teach/sessions/{started['id']}/submit",
        json={"answers": wrong_answers, "review_date": "2026-12-13"},
    ).json()
    assert len(submitted["scheduled_weak_points"]) >= 1
    wp_id = submitted["scheduled_weak_points"][0]["id"]

    all_wps = client.get(f"/academics/weak-points?course_id={course['id']}").json()
    assert len(all_wps) >= 1

    # Advance 1 -> 3 -> 7 -> 21 -> mastered
    d1 = client.post(f"/academics/teach/weak-points/{wp_id}/review", json={"recalled_correctly": True, "review_date": "2026-12-14"}).json()
    assert d1["interval_days"] == 3
    d2 = client.post(f"/academics/teach/weak-points/{wp_id}/review", json={"recalled_correctly": True, "review_date": "2026-12-17"}).json()
    assert d2["interval_days"] == 7
    d3 = client.post(f"/academics/teach/weak-points/{wp_id}/review", json={"recalled_correctly": True, "review_date": "2026-12-24"}).json()
    assert d3["interval_days"] == 21
    d4 = client.post(f"/academics/teach/weak-points/{wp_id}/review", json={"recalled_correctly": True, "review_date": "2027-01-14"}).json()
    assert d4["status"] == "mastered"


def test_phase4_cutoff_warnings_roadmap_toggle_and_export_delete(client: TestClient) -> None:
    """Company cutoff warnings fire from user CGPA fallback; roadmap weeks toggle; export & delete account work."""
    csrf = _signup_and_get_csrf(client, email="exportme@svce.ac.in")
    # Set current CGPA = 7.1 via settings
    upd = client.patch(
        "/settings",
        json={
            "name": "Sharvesh CM",
            "college": "SVCE",
            "current_cgpa": 7.1,
            "target_cgpa": 7.5,
            "theme": "light",
            "quiet_hours_start": "23:00",
            "quiet_hours_end": "06:30",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert upd.status_code == 200
    assert upd.json()["preferences"]["theme"] == "light"
    assert upd.json()["preferences"]["quiet_hours_start"] == "23:00"

    # Company with 7.5 cutoff -> warning fires even without semester_records!
    soon = (date.today() + timedelta(days=2)).isoformat()
    comp = client.post(
        "/placement/companies",
        json={"company_name": "Freshworks", "role": "SDE", "status": "applied", "min_cgpa": 7.5, "deadline_date": soon},
    ).json()
    assert comp["meets_cutoff"] is False
    assert "Cutoff warning" in (comp["cutoff_warning"] or "")
    assert comp["deadline_reminder"] is not None

    # Diagnostic -> 12-week roadmap checklist toggle
    diag = client.post("/placement/diagnostic/start").json()
    client.post(f"/placement/diagnostic/{diag['diagnostic_id']}/submit", json={"answers": ["36 km/h"] * 15})
    toggled = client.patch("/placement/roadmap/weeks/1", json={"completed": True}).json()
    assert toggled["completed_weeks"] == [1]

    # Mentor + interview list endpoints return clean lists
    assert client.get("/placement/mentor").status_code == 200
    assert client.get("/placement/interviews").status_code == 200

    # Weekly review includes 7-day daily_breakdown
    wk = client.get("/scheduler/weekly-review").json()
    assert len(wk["daily_breakdown"]) == 7

    # Complete JSON export excludes secrets and contains user, preferences, placement
    exported = client.get("/settings/export").json()
    assert exported["user"]["email"] == "exportme@svce.ac.in"
    assert exported["preferences"]["quiet_hours_start"] == "23:00"
    assert len(exported["placement"]["companies"]) == 1
    assert "password_hash" not in exported["user"]

    # Delete account fails with wrong confirmation email, succeeds with right email + password
    bad_del = client.request(
        "DELETE",
        "/settings/account",
        json={"confirm_email": "wrong@svce.ac.in", "password": "StrongPassword!4"},
        headers={"X-CSRF-Token": csrf},
    )
    assert bad_del.status_code == 422

    ok_del = client.request(
        "DELETE",
        "/settings/account",
        json={"confirm_email": "exportme@svce.ac.in", "password": "StrongPassword!4"},
        headers={"X-CSRF-Token": csrf},
    )
    assert ok_del.status_code == 200
    assert client.get("/auth/me").status_code == 401
