"""Idempotent CLI script to seed the Sensei demo student account and Semester 6 baseline."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import get_settings
from app.db import db_session, init_db
from app.schemas.academics import CourseTopicCreate, SemesterRecordCreate, SemesterRecordUpdate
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

SEM6_SYLLABUS: dict[str, list[tuple[str, int, str]]] = {
    "IT22609": [
        (
            "Unit 1: Introduction to Security and Cryptography",
            90,
            ("Overview of Security Parameters: Confidentiality, integrity and availability; Security violation and threats; "
            "Security policy and procedure; Assumptions and Trust; Security Assurance, Implementation and Operational Issues; "
            "Security Life Cycle. Foundations of Cryptography - Classical Encryption Techniques - Substitution Ciphers - "
            "Transposition ciphers - Cryptanalysis. Suggested Activity: Implement Substitution & Transposition techniques: "
            "a) Caesar Cipher b) Playfair Cipher c) Hill Cipher d) Vigenere Cipher e) Rail fence - row & Column Transformation."),
        ),
        (
            "Unit 2: Symmetric and Asymmetric Techniques",
            90,
            ("Block Ciphers and DES, AES, Introduction to Number Theory - The Euclidean Algorithm - Greatest Common Divisor, "
            "Modular Arithmetic - Euclidean Algorithm Revisited - The Extended Euclidean Algorithm, Public Key Cryptography and RSA, "
            "Other Public Key Cryptosystems - Diffie-Hellman Key Exchange - Elgamal Cryptographic Systems - Elliptic Curve Cryptography. "
            "Suggested Activity: Implement a) DES b) RSA Algorithm c) Diffie-Hellman."),
        ),
        (
            "Unit 3: Digital Signature and Key Management",
            90,
            ("Digital Signatures, Key Management - Session and Interchange Keys - Key Exchange - Symmetric Cryptographic Key Exchange - "
            "Kerberos - Public Key Cryptographic Key Exchange and Authentication - Key Generation - Storing and Revoking Key. "
            "Suggested Activity: Implementation of Encryption and Decryption using Kleopatra (Kelopatra) tool; "
            "Implementation of Authentication and Digital Signature using Kleopatra tool."),
        ),
        (
            "Unit 4: Security Technology",
            90,
            ("Introduction - Access control - firewall, firewall using IP tables, protecting remote connections - Intrusion Detection "
            "and Prevention system - Honey pots, Honey Nets and Padded cell systems, scanning and analysis tools, Digital forensics. "
            "Suggested Activity: Implement IDS using Snort tool."),
        ),
        (
            "Unit 5: Block Chain and Beyond",
            90,
            ("Hashing - SHA - MD5 - Block chain: Basics - Contents of a Block - Hashchain to Blockchain - Digital Money to Distributed Ledgers, "
            "Design Primitives: Protocols, Security, Consensus, Permissions, Privacy - Basic consensus mechanisms Requirements for consensus "
            "protocols, Proof of Work (PoW) - Crypto Currency. Suggested Activity: Implement SHA, MD5, Secure File Management."),
        ),
    ],
    "IT22601": [
        (
            "Unit 1: Introduction to Machine Learning",
            90,
            ("Definition - Machine learning Process - ML application - types of ML - Terminologies - basic Concepts in ML - "
            "Testing ML algorithms - Design of a Learning system - perspectives and issues of ML - Data Preprocessing Techniques."),
        ),
        (
            "Unit 2: Supervised Learning Algorithms",
            90,
            ("Linear Models: Linear, Logistic Regression - LDA - Tree based methods: Decision Trees - ID3 - Random Forest - "
            "Instance-Based Methods: KNN. Probabilistic Methods: Naive Bayes Classifier - Standard regularization techniques and Model validation."),
        ),
        (
            "Unit 3: Unsupervised and Reinforcement Learning",
            90,
            ("Introduction - Clustering Algorithms - K-Means - Hierarchical Clustering - Cluster Analysis - Association Rules - "
            "Apriori Algorithm - Dimensionality Reduction - PCA - EM algorithm. Reinforcement Learning - learning Task - Q learning."),
        ),
        (
            "Unit 4: Additional Learning Methods",
            90,
            ("Optimization and Search - Learning set of Rules - Kernel methods - SVM - Hidden Markov Models - RBF. "
            "Evolutionary Learning - Genetic Algorithm - Neural Networks - Perceptrons - Back propagation Algorithm - "
            "Ensemble Learning Techniques - Bagging and boosting."),
        ),
        (
            "Unit 5: Time Series Analysis",
            90,
            ("Time series analysis and its components - Forecasting process - Stationary and Non-Stationary Process - Testing methods - "
            "DFT, ACF, PACF - Time series analysis techniques - AR, MA, ARMA and ARIMA."),
        ),
    ],
    "IT22602": [
        (
            "Unit 1: Finite Automata & Lexical Analysis",
            90,
            ("Introduction - Basic Mathematical Notation and techniques - Finite Automaton - DFA & NDFA - Finite Automaton with "
            "epsilon-moves - Regular Languages - Regular Expression - Equivalence of NFA and DFA - Lexical Analysis - language processors - "
            "The Phases of Compiler - Errors Encountered in Different Phases - compiler Construction Tools."),
        ),
        (
            "Unit 2: Natural Language Generation",
            90,
            ("Natural Language Generation: Architecture of NLG Systems - Generation Tasks and Representations - Application of NLG. "
            "Machine Translation: Problems in Machine Translation - Characteristics of Indian Languages - Machine Translation Approaches - "
            "Translation involving Indian Languages, Porter Stemmer, Lemmatizer."),
        ),
        (
            "Unit 3: Word Level Analysis",
            90,
            ("Context-Free Grammars, Grammar rules for English, Treebanks, Normal Forms for grammar - Dependency Grammar - "
            "Syntactic Parsing - Unsmoothed N-grams, Evaluating N-grams, Smoothing, Interpolation and Backoff - Word Classes, "
            "Part-of-Speech Tagging, Rule-based, Stochastic and Transformation-based tagging, Issues in PoS tagging - Hidden Markov and Maximum Entropy models."),
        ),
        (
            "Unit 4: Semantics and Pragmatics",
            90,
            ("Semantic Analysis: Meaning Representation - Lexical Semantics - Ambiguity - Word Sense Disambiguation. Requirements for representation, "
            "First-Order Logic, Description Logics - Semantic analysis, Word Senses, Relations between Senses, Thematic Roles, Selectional restrictions - "
            "Word Sense Disambiguation, WSD using Supervised, Dictionary & Thesaurus, Bootstrapping methods - Word Similarity using Thesaurus and Distributional methods."),
        ),
        (
            "Unit 5: Discourse Analysis",
            90,
            ("Discourse segmentation, Coherence - Reference Phenomena, Anaphora Resolution using Hobbs and Centering Algorithm - "
            "Coreference Resolution - applications."),
        ),
    ],
}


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
                current_cgpa=7.103,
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
        for sem, cr_val, sgpa_val in (
            (1, 23.5, 6.76),
            (2, 23.0, 7.04),
            (3, 20.5, 7.07),
            (4, 22.0, 7.403),
            (5, 23.0, 7.223),
        ):
            if conn.execute("SELECT 1 FROM semester_records WHERE semester = ?", (sem,)).fetchone():
                academics_service.update_semester_record(
                    conn,
                    sem,
                    SemesterRecordUpdate(total_credits=cr_val, sgpa=sgpa_val, notes="Official Sem 1-5 SGPA"),
                )
            else:
                academics_service.create_semester_record(
                    conn,
                    SemesterRecordCreate(
                        semester=sem,
                        total_credits=cr_val,
                        sgpa=sgpa_val,
                        status="completed",
                        notes="Official Sem 1-5 SGPA",
                    ),
                )
        for code, units in SEM6_SYLLABUS.items():
            course_row = conn.execute(
                "SELECT id FROM courses WHERE UPPER(code) = ? ORDER BY id DESC LIMIT 1",
                (code,),
            ).fetchone()
            if course_row is None:
                continue
            for idx, (unit_title, est_mins, unit_notes) in enumerate(units, start=1):
                existing_topic = conn.execute(
                    "SELECT id FROM course_topics WHERE course_id = ? AND name = ?",
                    (int(course_row["id"]), unit_title),
                ).fetchone()
                if existing_topic is None:
                    academics_service.create_course_topic(
                        conn,
                        int(course_row["id"]),
                        CourseTopicCreate(
                            name=unit_title,
                            order_index=idx,
                            estimated_minutes=est_mins,
                            notes=unit_notes,
                        ),
                    )
        print(f"Seeded demo account: {DEMO_EMAIL} / {DEMO_PASSWORD}")


if __name__ == "__main__":
    seed_demo()
