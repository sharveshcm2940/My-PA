"""Idempotent CLI script to seed the Sensei demo student account and Semester 6 baseline."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import get_settings
from app.db import db_session, init_db
from app.schemas.auth import (
    OnboardingCourseInput,
    OnboardingStep1,
    OnboardingStep2,
    OnboardingStep3,
    OnboardingStep4,
    SignupRequest,
)
from app.services import academics_service, auth_service, onboarding_service
from app.services.mailer_service import MailerService

DEMO_EMAIL = "sharveshcm29@gmail.com"
DEMO_PASSWORD = "Sharvesh@2007"


def seed_demo() -> None:
    """Create the verified demo account and Semester 6 starter plan if absent."""
    settings = get_settings()
    init_db(settings.db_path)

    with db_session(settings.db_path) as conn:
        existing = conn.execute(
            "SELECT id, email, onboarding_completed FROM users WHERE LOWER(email) IN (?, ?)",
            (DEMO_EMAIL, "sharvesh@svce.ac.in"),
        ).fetchone()

        if existing is None:
            mailer = MailerService(settings)
            user_row, _token = auth_service.signup_user(
                conn,
                SignupRequest(
                    name="Sharvesh CM",
                    email=DEMO_EMAIL,
                    password=DEMO_PASSWORD,
                ),
                settings,
                mailer,
            )
            user_id = int(user_row["id"])
            conn.execute("UPDATE users SET email_verified = 1 WHERE id = ?", (user_id,))
        else:
            user_id = int(existing["id"])
            conn.execute(
                "UPDATE users SET email = ?, password_hash = ?, email_verified = 1, failed_login_attempts = 0, locked_until = NULL WHERE id = ?",
                (DEMO_EMAIL, auth_service.hash_password(DEMO_PASSWORD), user_id),
            )
            if bool(existing["onboarding_completed"]):
                print(f"Demo account {DEMO_EMAIL} already seeded and onboarded (credentials synced).")
                return

        onboarding_service.save_step(
            conn,
            user_id,
            1,
            OnboardingStep1(
                name="Sharvesh CM",
                college="Sri Venkateswara College of Engineering",
                year_of_study="3rd Year B.Tech Information Technology",
            ),
        )
        onboarding_service.save_step(
            conn,
            user_id,
            2,
            OnboardingStep2(
                semester=6,
                courses=[
                    OnboardingCourseInput(code="IT22609", name="Information Security : Theory & Practices", credits=3.0),
                    OnboardingCourseInput(code="IT22601", name="Machine Learning Algorithms and Techniques", credits=3.0),
                    OnboardingCourseInput(code="IT22602", name="Natural Language Processing and Understanding", credits=3.0),
                    OnboardingCourseInput(code="PE-II", name="Professional Elective II", credits=3.0),
                    OnboardingCourseInput(code="OE-I", name="Open Elective", credits=3.0),
                    OnboardingCourseInput(code="ML-LAB", name="Machine Learning Techniques Laboratory", credits=1.5),
                    OnboardingCourseInput(code="NLP-LAB", name="Natural Language Processing and Understanding Laboratory", credits=1.5),
                    OnboardingCourseInput(code="MINI-PROJ", name="Mini Project", credits=2.0),
                    OnboardingCourseInput(code="ICS-NC", name="Indian Constitution and Society", credits=0.0),
                ],
                grading_scale=list(academics_service.SVCE_R2022_GRADING_SCALE),
            ),
        )
        onboarding_service.save_step(
            conn,
            user_id,
            3,
            OnboardingStep3(
                completed_credits=112.0,
                current_cgpa=7.1,
                target_cgpa=7.5,
            ),
        )
        onboarding_service.save_step(
            conn,
            user_id,
            4,
            OnboardingStep4(
                target_companies=["Zoho", "Freshworks", "Kissflow"],
                target_role="AI/ML and Full Stack Developer",
                placement_month="March 2027",
                weekly_free_hours=24.0,
                best_study_time="morning",
            ),
        )
        onboarding_service.finish_onboarding(conn, user_id)
        print(f"Seeded demo account: {DEMO_EMAIL} / {DEMO_PASSWORD}")


if __name__ == "__main__":
    seed_demo()
