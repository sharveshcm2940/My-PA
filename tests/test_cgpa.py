"""Unit and API tests for CGPA, SGPA, and academic assessment logic."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.exceptions import ValidationDomainError
from app.services.academics_service import (
    calculate_required_sgpa,
    compute_cgpa_summary,
    compute_course_estimated_performance,
    compute_weighted_sgpa,
    percentage_to_grade_point,
)


@pytest.mark.parametrize(
    ("pct", "expected_gp"),
    [
        (95.0, 10.0),
        (90.0, 10.0),
        (89.99, 9.0),
        (80.0, 9.0),
        (74.5, 8.0),
        (60.0, 7.0),
        (52.0, 6.0),
        (40.0, 5.0),
        (39.9, 0.0),
        (0.0, 0.0),
    ],
)
def test_percentage_to_grade_point(pct: float, expected_gp: float) -> None:
    assert percentage_to_grade_point(pct) == expected_gp


def test_percentage_to_grade_point_rejects_negative() -> None:
    with pytest.raises(ValidationDomainError):
        percentage_to_grade_point(-1.0)


def test_course_estimated_performance_weighted() -> None:
    assessments = [
        {"marks_obtained": 18.0, "max_marks": 20.0, "weightage": 20.0},  # 18%
        {"marks_obtained": 24.0, "max_marks": 30.0, "weightage": 30.0},  # 24%
        {"marks_obtained": None, "max_marks": 50.0, "weightage": 50.0},  # ungraded
    ]
    pct, gp = compute_course_estimated_performance(assessments)
    # 42 / 50 * 100 = 84.0% -> GP 9.0
    assert pct == 84.0
    assert gp == 9.0


def test_course_estimated_performance_none_when_ungraded() -> None:
    assessments = [{"marks_obtained": None, "max_marks": 100.0, "weightage": 50.0}]
    assert compute_course_estimated_performance(assessments) == (None, None)


def test_compute_weighted_sgpa_ignores_zero_credit_courses() -> None:
    sgpa, total_credits = compute_weighted_sgpa([(3.0, 9.0), (1.5, 10.0), (0.0, 0.0)])
    assert total_credits == 4.5
    assert sgpa == round((27.0 + 15.0) / 4.5, 4)


def test_compute_cgpa_summary_avoids_double_counting_and_combines_semesters() -> None:
    semester_records = [
        {"semester": 1, "total_credits": 23.5, "sgpa": 7.0, "status": "completed"},
        {"semester": 2, "total_credits": 23.0, "sgpa": 7.2, "status": "completed"},
    ]
    courses = [
        # Sem 1 course should NOT be double-counted since semester_record 1 exists
        {"id": 1, "semester": 1, "credits": 4.0, "grade_point": 10.0, "status": "completed"},
        # Sem 6 ongoing courses (one with explicit GP, one estimated via assessment, one 0-credit)
        {"id": 2, "semester": 6, "credits": 3.0, "grade_point": 9.0, "status": "ongoing"},
        {"id": 3, "semester": 6, "credits": 3.0, "grade_point": None, "status": "ongoing"},
        {"id": 4, "semester": 6, "credits": 0.0, "grade_point": None, "status": "ongoing"},
    ]
    assessments_by_course = {
        3: [{"marks_obtained": 42.0, "max_marks": 50.0, "weightage": 50.0}],  # 84% -> GP 9.0
    }

    summary = compute_cgpa_summary(semester_records, courses, assessments_by_course)
    expected_recorded = round((23.5 * 7.0 + 23.0 * 7.2) / 46.5, 2)
    expected_projected = round((23.5 * 7.0 + 23.0 * 7.2 + 6.0 * 9.0) / 52.5, 2)

    assert summary.completed_credits == 46.5
    assert summary.recorded_cgpa == expected_recorded
    assert summary.projected_total_credits == 52.5
    assert summary.projected_cgpa == expected_projected
    assert [s.semester for s in summary.semesters] == [1, 2, 6]
    assert summary.semesters[2].source == "courses_projected"


def test_calculate_required_sgpa_feasible_and_infeasible() -> None:
    feasible = calculate_required_sgpa(
        current_cgpa=7.1,
        completed_credits=112.0,
        upcoming_credits=20.0,
        target_cgpa=7.3,
    )
    assert feasible.is_feasible is True
    assert feasible.required_sgpa == 8.42
    assert feasible.max_possible_cgpa == 7.54

    infeasible = calculate_required_sgpa(
        current_cgpa=7.1,
        completed_credits=112.0,
        upcoming_credits=20.0,
        target_cgpa=8.0,
    )
    assert infeasible.is_feasible is False
    assert infeasible.required_sgpa > 10.0


def test_academics_api_end_to_end(client: TestClient) -> None:
    # Record Sem 1-5 totaling 112.0 credits at 7.1 SGPA
    for sem, cr in [(1, 23.5), (2, 23.0), (3, 20.5), (4, 22.0), (5, 23.0)]:
        resp = client.post(
            "/academics/semesters",
            json={"semester": sem, "total_credits": cr, "sgpa": 7.1, "status": "completed"},
        )
        assert resp.status_code == 201

    # Add Sem 6 course and assessment
    c_resp = client.post(
        "/academics/courses",
        json={"code": "IT22601", "name": "Machine Learning", "credits": 3.0, "semester": 6},
    )
    assert c_resp.status_code == 201
    course_id = c_resp.json()["id"]

    # Marks > max_marks should fail validation
    bad_a = client.post(
        "/academics/assessments",
        json={
            "course_id": course_id,
            "title": "Internal 1",
            "max_marks": 25.0,
            "marks_obtained": 30.0,
            "weightage": 25.0,
        },
    )
    assert bad_a.status_code == 422

    good_a = client.post(
        "/academics/assessments",
        json={
            "course_id": course_id,
            "title": "Internal 1",
            "max_marks": 25.0,
            "marks_obtained": 21.0,
            "weightage": 25.0,
        },
    )
    assert good_a.status_code == 201
    assert good_a.json()["status"] == "completed"

    cgpa_resp = client.get("/academics/cgpa")
    assert cgpa_resp.status_code == 200
    data = cgpa_resp.json()
    assert data["recorded_cgpa"] == 7.1
    # 21/25 = 84% -> GP 9.0 over 3 credits -> (112*7.1 + 3*9)/115 = 7.15
    assert data["projected_cgpa"] == 7.15

    target_resp = client.post(
        "/academics/cgpa/target-sgpa",
        json={"target_cgpa": 7.3, "upcoming_credits": 20.0},
    )
    assert target_resp.status_code == 200
    assert target_resp.json()["required_sgpa"] == 8.42


def test_three_decimal_sgpa_and_official_cgpa_math(client: TestClient) -> None:
    """3-decimal SGPAs (7.403, 7.223) must not truncate to 2 decimals, and official user CGPA (7.103) must drive target math."""
    csrf = client.get("/auth/csrf").json()["csrf_token"]
    client.post(
        "/auth/signup",
        json={"email": "svce@example.com", "name": "Sharvesh", "password": "StrongPassword!1"},
        headers={"X-CSRF-Token": csrf},
    )
    csrf = client.cookies.get("sensei_csrf", csrf)
    client.patch(
        "/settings",
        json={"current_cgpa": 7.103, "target_cgpa": 7.5},
        headers={"X-CSRF-Token": csrf},
    )
    for sem, cr, sgpa in [
        (1, 23.5, 6.76),
        (2, 23.0, 7.04),
        (3, 20.5, 7.07),
        (4, 22.0, 7.403),
        (5, 23.0, 7.223),
    ]:
        assert client.post(
            "/academics/semesters",
            json={"semester": sem, "total_credits": cr, "sgpa": sgpa, "status": "completed"},
        ).status_code == 201
    client.post(
        "/academics/courses",
        json={"code": "IT22601", "name": "ML", "credits": 20.0, "semester": 6},
    )

    cgpa = client.get("/academics/cgpa").json()
    assert cgpa["recorded_cgpa_3dp"] == 7.096
    assert cgpa["official_cgpa"] == 7.103
    by_sem = {s["semester"]: s["sgpa"] for s in cgpa["semesters"]}
    assert by_sem[4] == 7.403
    assert by_sem[5] == 7.223

    calc = client.post(
        "/academics/cgpa/endsem-targets",
        json={"semester": 6, "target_cgpa": 7.5},
    ).json()
    assert calc["target_sgpa"] == 9.72
    assert "7.103 official CGPA" in calc["working"][0]
