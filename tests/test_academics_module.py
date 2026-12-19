"""Tests for editable grading scale, end-sem marks solver, ROI ranking, backward study plans, and teaching mode."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.exceptions import OllamaUnavailableError
from app.routers import academics as academics_router
from app.services.teaching_service import next_spaced_interval


def test_editable_grading_scale_affects_course_estimates(client: TestClient) -> None:
    default_scale = client.get("/academics/grading-scale").json()
    assert default_scale[0]["min_percentage"] == 90.0
    assert default_scale[0]["grade_point"] == 10.0

    # Invalid scale missing 0.0 floor should return 422
    bad_scale = client.put(
        "/academics/grading-scale",
        json={
            "bands": [
                {"min_percentage": 85.0, "grade_point": 10.0, "letter_grade": "S"},
                {"min_percentage": 50.0, "grade_point": 5.0, "letter_grade": "P"},
            ]
        },
    )
    assert bad_scale.status_code == 422

    # Custom university grading scale (>=85 -> 10.0)
    updated = client.put(
        "/academics/grading-scale",
        json={
            "bands": [
                {"min_percentage": 85.0, "grade_point": 10.0, "letter_grade": "S"},
                {"min_percentage": 75.0, "grade_point": 9.0, "letter_grade": "A"},
                {"min_percentage": 65.0, "grade_point": 8.0, "letter_grade": "B"},
                {"min_percentage": 50.0, "grade_point": 6.0, "letter_grade": "C"},
                {"min_percentage": 0.0, "grade_point": 0.0, "letter_grade": "F"},
            ]
        },
    )
    assert updated.status_code == 200

    course = client.post(
        "/academics/courses",
        json={"code": "IT22609", "name": "Information Security", "credits": 3.0, "semester": 6},
    ).json()
    # Add internal midterm (17/20 wt 20) + assignment (9/10 wt 10) -> 26/30 = 86.67% -> GP 10.0 under custom scale!
    client.post(
        "/academics/assessments",
        json={
            "course_id": course["id"],
            "title": "Internal 1",
            "kind": "midterm",
            "marks_obtained": 17.0,
            "max_marks": 20.0,
            "weightage": 20.0,
        },
    )
    client.post(
        "/academics/assessments",
        json={
            "course_id": course["id"],
            "title": "Assignment 1",
            "kind": "assignment",
            "marks_obtained": 9.0,
            "max_marks": 10.0,
            "weightage": 10.0,
        },
    )

    fetched = client.get(f"/academics/courses/{course['id']}").json()
    assert fetched["internal_earned_weightage"] == 17.0
    assert fetched["assignment_earned_weightage"] == 9.0
    assert fetched["completed_weightage"] == 30.0
    assert fetched["estimated_percentage"] == 86.67
    assert fetched["estimated_grade_point"] == 10.0


def test_endsem_marks_needed_for_target_sgpa_and_cgpa_with_working(client: TestClient) -> None:
    # Sem 1-5: 112 credits at 7.10 CGPA
    client.post(
        "/academics/semesters",
        json={"semester": 5, "total_credits": 112.0, "sgpa": 7.1, "status": "completed"},
    )

    # Two Sem 6 courses (3 cr + 3 cr = 6 cr)
    c1 = client.post(
        "/academics/courses",
        json={"code": "IT22601", "name": "Machine Learning", "credits": 3.0, "semester": 6},
    ).json()
    c2 = client.post(
        "/academics/courses",
        json={"code": "IT22602", "name": "NLP", "credits": 3.0, "semester": 6},
    ).json()

    # C1 earned 35/50 internals so far; upcoming end-sem is 50% weightage out of 100 marks
    client.post(
        "/academics/assessments",
        json={
            "course_id": c1["id"],
            "title": "Internal",
            "kind": "midterm",
            "marks_obtained": 35.0,
            "max_marks": 50.0,
            "weightage": 50.0,
        },
    )
    client.post(
        "/academics/assessments",
        json={
            "course_id": c1["id"],
            "title": "End Sem",
            "kind": "exam",
            "exam_date": "2027-04-20",
            "max_marks": 100.0,
            "weightage": 50.0,
        },
    )

    # C2 earned 40/50 internals so far; upcoming end-sem is 50% weightage out of 100 marks
    client.post(
        "/academics/assessments",
        json={
            "course_id": c2["id"],
            "title": "Internal",
            "kind": "midterm",
            "marks_obtained": 40.0,
            "max_marks": 50.0,
            "weightage": 50.0,
        },
    )
    client.post(
        "/academics/assessments",
        json={
            "course_id": c2["id"],
            "title": "End Sem",
            "kind": "exam",
            "exam_date": "2027-04-24",
            "max_marks": 100.0,
            "weightage": 50.0,
        },
    )

    # Target SGPA = 8.5 -> needs one 9.0 (80% total) and one 8.0 (70% total)
    resp = client.post(
        "/academics/cgpa/endsem-targets",
        json={"semester": 6, "target_sgpa": 8.5},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["is_feasible"] is True
    assert data["achieved_sgpa_with_plan"] >= 8.5
    assert len(data["working"]) >= 3

    by_code = {c["code"]: c for c in data["courses"]}
    # C1 (35/50 earned) for 8.0 (>=70 total) -> needs 35/50 end-sem = 70.0 marks
    # C2 (40/50 earned) for 9.0 (>=80 total) -> needs 40/50 end-sem = 80.0 marks
    assert by_code["IT22601"]["needed_endsem_marks"] == 70.0
    assert by_code["IT22602"]["needed_endsem_marks"] == 80.0
    assert "need" in by_code["IT22601"]["working"].lower()

    # Target CGPA = 7.20 across 112 + 6 = 118 credits -> requires Sem 6 SGPA = 9.07
    cgpa_resp = client.post(
        "/academics/cgpa/endsem-targets",
        json={"semester": 6, "target_cgpa": 7.20},
    )
    assert cgpa_resp.status_code == 200
    assert cgpa_resp.json()["achieved_sgpa_with_plan"] >= 9.07
    assert "CGPA math:" in cgpa_resp.json()["working"][0]


def test_course_roi_ranking_marks_per_hour(client: TestClient) -> None:
    high_roi = client.post(
        "/academics/courses",
        json={
            "code": "IT22601",
            "name": "ML",
            "credits": 3.0,
            "semester": 6,
            "study_hours_estimate": 5.0,
        },
    ).json()
    low_roi = client.post(
        "/academics/courses",
        json={
            "code": "IT22609",
            "name": "InfoSec",
            "credits": 3.0,
            "semester": 6,
            "study_hours_estimate": 20.0,
        },
    ).json()

    # Both have 50 remaining upcoming marks -> 50/5 = 10.0 marks/hr vs 50/20 = 2.5 marks/hr
    for cid in (high_roi["id"], low_roi["id"]):
        client.post(
            "/academics/assessments",
            json={"course_id": cid, "title": "End Sem", "max_marks": 100.0, "weightage": 50.0},
        )

    ranked = client.get("/academics/courses/roi").json()
    assert [r["code"] for r in ranked] == ["IT22601", "IT22609"]
    assert ranked[0]["marks_per_hour"] == 10.0
    assert ranked[1]["marks_per_hour"] == 2.5


def test_backward_study_plan_from_exam_date(client: TestClient) -> None:
    c = client.post(
        "/academics/courses",
        json={"code": "IT22602", "name": "NLP", "credits": 3.0, "semester": 6},
    ).json()
    client.post(
        "/academics/assessments",
        json={
            "course_id": c["id"],
            "title": "End Sem Exam",
            "kind": "exam",
            "exam_date": "2026-12-23",
            "max_marks": 100.0,
            "weightage": 50.0,
        },
    )

    resp = client.post(
        f"/academics/courses/{c['id']}/study-plan",
        json={
            "start_date": "2026-12-13",
            "topics": ["Tokenization", "POS Tagging", "Transformers", "RAG"],
            "past_papers_count": 2,
            "revision_cycles": 2,
        },
    )
    assert resp.status_code == 200
    plan = resp.json()
    assert plan["exam_date"] == "2026-12-23"
    assert plan["days_until_exam"] == 10
    assert plan["topics_count"] == 4
    phases = [d["phase"] for d in plan["schedule"]]
    assert "topic_study" in phases
    assert "revision_cycle" in phases
    assert "past_paper" in phases
    # Backward order check: past_paper is scheduled right before exam_date
    assert plan["schedule"][-1]["phase"] == "past_paper"
    assert plan["schedule"][-1]["days_before_exam"] == 1

    saved = client.get(f"/academics/courses/{c['id']}/study-plan")
    assert saved.status_code == 200
    assert saved.json()["exam_date"] == "2026-12-23"


@pytest.mark.parametrize(
    ("step", "recalled", "expected"),
    [
        (0, True, (1, 3, "active")),
        (1, True, (2, 7, "active")),
        (2, True, (3, 21, "active")),
        (3, True, (3, 21, "mastered")),
        (2, False, (0, 1, "active")),
    ],
)
def test_spaced_interval_transitions(step: int, recalled: bool, expected: tuple[int, int, str]) -> None:
    assert next_spaced_interval(step, recalled) == expected


def test_teaching_mode_quiz_and_1_3_7_21_spaced_reviews(client: TestClient) -> None:
    class OfflineOllama:
        async def chat_once(self, messages: list[dict[str, str]]) -> str:
            raise OllamaUnavailableError("offline")

    client.app.dependency_overrides[academics_router._get_ollama_client] = lambda: OfflineOllama()
    try:
        course = client.post(
            "/academics/courses",
            json={"code": "IT22601", "name": "Machine Learning", "credits": 3.0, "semester": 6},
        ).json()

        started = client.post(
            "/academics/teach/start",
            json={"course_id": course["id"], "topic_name": "Bias-Variance Tradeoff"},
        )
        assert started.status_code == 201
        session = started.json()
        assert len(session["questions"]) == 2

        # Answer Q1 right, Q2 wrong -> schedules 1 weak point at +1 day (Dec 14)
        submitted = client.post(
            f"/academics/teach/sessions/{session['id']}/submit",
            json={
                "answers": ["Balanced complexity reduces error", "No idea"],
                "grades": [True, False],
                "review_date": "2026-12-13",
            },
        )
        assert submitted.status_code == 200
        sub_data = submitted.json()
        assert sub_data["score"] == 1
        assert sub_data["total_questions"] == 2
        assert len(sub_data["scheduled_weak_points"]) == 1
        wp = sub_data["scheduled_weak_points"][0]
        assert wp["interval_days"] == 1
        assert wp["next_review_date"] == "2026-12-14"

        # Due on Dec 13 -> none yet; due on Dec 14 -> 1 weak point
        assert client.get("/academics/teach/due-reviews?on_date=2026-12-13").json() == []
        due_14 = client.get("/academics/teach/due-reviews?on_date=2026-12-14").json()
        assert len(due_14) == 1

        # Review on Dec 14 (correct) -> advances to 3 days (Dec 17)
        r1 = client.post(
            f"/academics/teach/weak-points/{wp['id']}/review",
            json={"recalled_correctly": True, "review_date": "2026-12-14"},
        ).json()
        assert r1["interval_days"] == 3
        assert r1["next_review_date"] == "2026-12-17"

        # Review on Dec 17 (correct) -> advances to 7 days (Dec 24)
        r2 = client.post(
            f"/academics/teach/weak-points/{wp['id']}/review",
            json={"recalled_correctly": True, "review_date": "2026-12-17"},
        ).json()
        assert r2["interval_days"] == 7
        assert r2["next_review_date"] == "2026-12-24"

        # Review on Dec 24 (correct) -> advances to 21 days (Jan 14)
        r3 = client.post(
            f"/academics/teach/weak-points/{wp['id']}/review",
            json={"recalled_correctly": True, "review_date": "2026-12-24"},
        ).json()
        assert r3["interval_days"] == 21
        assert r3["next_review_date"] == "2027-01-14"
        assert r3["status"] == "active"

        # Review on Jan 14 (correct) -> mastered!
        r4 = client.post(
            f"/academics/teach/weak-points/{wp['id']}/review",
            json={"recalled_correctly": True, "review_date": "2027-01-14"},
        ).json()
        assert r4["status"] == "mastered"
    finally:
        client.app.dependency_overrides.clear()


def test_svce_r2022_grading_scale_and_45_percent_fat_floor(client: TestClient) -> None:
    """Verify SVCE R2022 reference scale (91/81/71/66/56/50/U) and Section 16.1 45% FAT minimum."""
    svce_bands = [
        {"min_percentage": 91.0, "grade_point": 10.0, "letter_grade": "O"},
        {"min_percentage": 81.0, "grade_point": 9.0, "letter_grade": "A+"},
        {"min_percentage": 71.0, "grade_point": 8.0, "letter_grade": "A"},
        {"min_percentage": 66.0, "grade_point": 7.0, "letter_grade": "B+"},
        {"min_percentage": 56.0, "grade_point": 6.0, "letter_grade": "B"},
        {"min_percentage": 50.0, "grade_point": 5.0, "letter_grade": "C"},
        {"min_percentage": 0.0, "grade_point": 0.0, "letter_grade": "U"},
    ]
    put_scale = client.put("/academics/grading-scale", json={"bands": svce_bands})
    assert put_scale.status_code == 200

    c = client.post(
        "/academics/courses",
        json={"code": "IT22609", "name": "InfoSec", "credits": 3.0, "semester": 6},
    ).json()

    # FA = 32/40 (weightage 40%), remaining FAT = 60%
    client.post(
        "/academics/assessments",
        json={"course_id": c["id"], "title": "FA Total", "kind": "midterm", "marks_obtained": 32.0, "max_marks": 40.0, "weightage": 40.0},
    )
    client.post(
        "/academics/assessments",
        json={"course_id": c["id"], "title": "FAT Exam", "kind": "exam", "exam_date": "2027-04-20", "max_marks": 100.0, "weightage": 60.0},
    )

    # Target SGPA 8.0 (A >= 71%): 32 + 0.60 * FAT >= 71 -> FAT >= 65.0/100
    target_a = client.post(
        "/academics/cgpa/endsem-targets",
        json={"semester": 6, "target_sgpa": 8.0, "min_endsem_pass_percentage": 45.0},
    ).json()
    assert target_a["courses"][0]["needed_endsem_marks"] == 65.0

    # Target SGPA 5.0 (C >= 50%): arithmetic needs 30/100, but Section 16.1 raises FAT to 45.0/100
    target_c = client.post(
        "/academics/cgpa/endsem-targets",
        json={"semester": 6, "target_sgpa": 5.0, "min_endsem_pass_percentage": 45.0},
    ).json()
    assert target_c["courses"][0]["needed_endsem_marks"] == 45.0
    assert "45% end-sem pass floor" in target_c["courses"][0]["working"]


def test_semester_records_earned_credits_and_cumulative_cgpa(client: TestClient) -> None:
    """Verify earned_credits and official cumulative_cgpa persistence and CGPA summary output."""
    rows = [
        {"semester": 1, "total_credits": 23.5, "earned_credits": 23.5, "sgpa": 6.766, "cumulative_cgpa": 6.766},
        {"semester": 2, "total_credits": 23.0, "earned_credits": 23.0, "sgpa": 7.043, "cumulative_cgpa": 6.903},
        {"semester": 3, "total_credits": 20.5, "earned_credits": 20.5, "sgpa": 7.073, "cumulative_cgpa": 6.960},
        {"semester": 4, "total_credits": 22.0, "earned_credits": 22.0, "sgpa": 7.409, "cumulative_cgpa": 7.070},
        {"semester": 5, "total_credits": 23.0, "earned_credits": 23.0, "sgpa": 7.239, "cumulative_cgpa": 7.100},
    ]
    for item in rows:
        resp = client.post("/academics/semesters", json=item)
        assert resp.status_code == 201
        body = resp.json()
        assert body["earned_credits"] == item["earned_credits"]
        assert body["cumulative_cgpa"] == item["cumulative_cgpa"]

    # Update Sem 5 and confirm PATCH updates earned_credits cleanly
    patched = client.patch("/academics/semesters/5", json={"sgpa": 7.25, "cumulative_cgpa": 7.102})
    assert patched.status_code == 200
    assert patched.json()["sgpa"] == 7.25

    summary = client.get("/academics/cgpa").json()
    assert summary["completed_credits"] == 112.0
    assert summary["official_cgpa"] == 7.102
    assert len(summary["semesters"]) == 5
    assert summary["semesters"][4]["earned_credits"] == 23.0
    assert summary["semesters"][4]["cumulative_cgpa"] == 7.102


def test_internal_marks_ledger_crud_and_svce_fa_40(client: TestClient) -> None:
    """Verify /academics/internals CRUD, SVCE 70/30 FA/40 theory calculation, and lab rows."""
    theory = client.post(
        "/academics/internals",
        json={
            "session_label": "DEC-26",
            "semester": 5,
            "course_code": "IT22041",
            "course_name": "Data Science Using Python",
            "cat1": 34.0,
            "assign1": 49.0,
            "cat2": 31.0,
            "assign2": 49.0,
            "cat3": 32.0,
            "assign3": 50.0,
            "model_exam": None,
            "subid": 1,
            "courseno": "7158",
        },
    )
    assert theory.status_code == 201
    t_body = theory.json()
    # (0.7*34 + 0.3*49) + (0.7*31 + 0.3*49) + (0.7*32 + 0.3*50) = 38.5 + 36.4 + 37.4 = 112.3
    # (112.3 / 150) * 40 = 29.9467 -> 29.9
    assert t_body["fa_out_of_40"] == 29.9
    assert t_body["cat_avg_50"] == 32.33
    assert t_body["assign_avg_50"] == 49.33

    lab = client.post(
        "/academics/internals",
        json={
            "session_label": "DEC-26",
            "semester": 5,
            "course_code": "HS22511",
            "course_name": "Interview and Career Skills Laboratory",
            "cat1": 41.0,
            "cat2": 43.0,
            "cat3": 45.0,
            "model_exam": 95.0,
            "subid": 2,
            "courseno": "7576",
        },
    )
    assert lab.status_code == 201
    l_body = lab.json()
    assert l_body["fa_out_of_40"] is None
    assert l_body["cat_avg_50"] == 43.0
    assert l_body["model_exam"] == 95.0

    # Upsert updates existing subject code in same semester cleanly
    upserted = client.post(
        "/academics/internals",
        json={
            "session_label": "DEC-26",
            "semester": 5,
            "course_code": "IT22041",
            "course_name": "Data Science Using Python",
            "cat1": 40.0,
            "assign1": 50.0,
            "cat2": 40.0,
            "assign2": 50.0,
            "cat3": 40.0,
            "assign3": 50.0,
            "subid": 1,
            "courseno": "7158",
        },
    )
    assert upserted.status_code == 201
    assert upserted.json()["id"] == t_body["id"]

    # Partial PATCH + clearing optional field to None
    patched = client.patch(
        f"/academics/internals/{l_body['id']}",
        json={"cat1": 44.0, "model_exam": None},
    )
    assert patched.status_code == 200
    assert patched.json()["cat1"] == 44.0
    assert patched.json()["model_exam"] is None

    listing = client.get("/academics/internals?semester=5&session_label=DEC-26")
    assert listing.status_code == 200
    assert len(listing.json()) == 2

    deleted = client.delete(f"/academics/internals/{l_body['id']}")
    assert deleted.status_code == 204
    assert len(client.get("/academics/internals?semester=5").json()) == 1
