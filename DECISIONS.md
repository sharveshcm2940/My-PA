# Architecture & Product Decisions (Phase 2)

1. **Auth Cookies on Localhost Dev (`http://127.0.0.1:5173` -> `/api` proxy -> `127.0.0.1:8000`):**
   - `COOKIE_SECURE` defaults to `false` in `.env` for local `http://127.0.0.1` development and `true` in `.env.example` / production HTTPS, because Chromium/Safari drop `Secure` cookies over plain HTTP on `127.0.0.1` in some contexts while `httpOnly` + `SameSite=lax` are always enforced.
   - `AUTH_COOKIE_SAMESITE` defaults to `lax` so top-level navigation and Vite same-origin `/api` proxy carry `httpOnly` access & refresh cookies seamlessly while blocking cross-site POST forgery.

2. **CSRF Protection:**
   - Double-submit signed token pattern: login/signup/refresh/csrf endpoint sets a readable `sensei_csrf` cookie (non-httpOnly) and requires `X-CSRF-Token` header matching the cookie on state-changing auth & onboarding mutations (`POST`/`PUT`/`PATCH`/`DELETE`), except initial unauthenticated public endpoints (`/auth/login`, `/auth/signup`, `/auth/forgot-password`, `/auth/reset-password`, `/auth/verify-email`, `/auth/google`) and when `CSRF_ENABLED=false` in isolated unit tests if explicitly overridden. Actually, `/auth/csrf` + automatic token issuance on app load (`GET /auth/csrf` or `GET /auth/me`) ensures every browser form and state-changing mutation sends `X-CSRF-Token`!

3. **Refresh Token Rotation & Reuse Detection:**
   - Every refresh token carries a unique `jti` + `family_id` stored as a SHA-256 hash in `refresh_tokens` (SQLite).
   - Calling `POST /auth/refresh` marks the presented token `revoked_at` and issues a new token in the same `family_id`.
   - If a previously revoked refresh token (`revoked_at IS NOT NULL`) is presented again, **reuse is detected**: the entire `family_id` (and optionally user's active sessions) is immediately revoked and HTTP `401` (`token_reuse_detected`) is returned.

4. **Password Hashing:**
   - Primary hasher uses `argon2-cffi` (`PasswordHasher()`). Legacy or fallback hashes prefixed with `$2a$`/`$2b$`/`$2y$` verify via `bcrypt` seamlessly and are upgraded on login if needed.

5. **Rate Limiting & Account Lockout:**
   - Per-IP + per-email in-memory sliding-window rate limiter on `/auth/login` (configurable, default `10` requests per `60s` -> `429 Too Many Requests`).
   - Account lockout stored in SQLite `users.failed_login_attempts` and `users.locked_until`: after `5` consecutive failed password attempts, account locks for `15` minutes (`423 Locked` with clear minutes remaining). Successful login resets `failed_login_attempts` to `0`.

6. **Mailer & Dev Mail Output:**
   - Pluggable mailer (`app/services/mailer_service.py`): when `MAILER_MODE=dev` (default), prints the verification/reset link to stdout AND saves an `.eml` / `.txt` message file under `dev-mail/` (`DEV_MAIL_DIR=dev-mail`). When `MAILER_MODE=smtp`, sends via `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `MAILER_FROM` from `.env`.

7. **Google Sign-In:**
   - Gated by `GOOGLE_OAUTH_ENABLED` + `GOOGLE_CLIENT_ID` + `GOOGLE_CLIENT_SECRET` in `.env` (exposed via `GET /auth/providers` so the frontend hides the Google button completely when keys are missing).

8. **Alembic + SQLite Compatibility:**
   - `alembic/` manages schema migrations (`users`, `refresh_tokens`, `auth_tokens`, `onboarding_progress`) against `SENSEI_DB_PATH` (`data/sensei.db`), and `init_db` ensures new test databases also receive the full schema smoothly.

9. **Demo User Account:**
   - Seeded non-destructively for Sharvesh (`sharvesh@svce.ac.in` / `CampusNote!2026`, verified email, onboarding resumable or completed) in a clean seed script and documented in the Phase 2 report.


# Architecture & Product Decisions (Phase 3)

10. **Auto-Generated Daily Plan & Live Task Status Hydration:**
    - `GET /scheduler/plan/today` preserves `404` by default for explicit REST callers, and supports `?auto_generate=true` (used by the Today screen) so opening Today before the 7 AM background tick automatically generates Today's Plan using the student's daily free-hour target (`weekly_free_hours / 7`, falling back to `DAILY_STUDY_BUDGET_MINUTES`).
    - `get_daily_plan` hydrates live `status` and `slip_count` on every `PlannedTaskItem` directly from the `tasks` table so checking off a must-do item on Today persists accurately across reloads without needing to regenerate the morning plan snapshot.

11. **Exam Countdown Horizon vs. Task Urgency Window:**
    - `generate_daily_plan` queries upcoming assessments up to `90 days` out so Today's torn-ticket exam countdown shows the student's nearest upcoming exam even weeks before exam season, while task-ranking urgency boosts only apply within the `<= 14 days` proximity window.

12. **No Schedule Past a Deadline & IST Midnight Rollover:**
    - Overload recommendations never suggest moving a task to a date past its `due_date`: when `tomorrow > due_date`, `suggested_date` stays capped at `due_date` with guidance to split into smaller blocks rather than slipping past the deadline.
    - `advance_due_date` defaults to IST (`Asia/Kolkata`) via `ZoneInfo` instead of naive OS local `date.today()`, and `ensure_daily_rollover` runs idempotently inside `SchedulerRunner.run_tick()` (deduplicating any identical active recurring task keys without losing unfinished work).

13. **Study Streak Calculation:**
    - `GET /scheduler/streak` calculates consecutive active IST days (where at least one task was completed or an evening review was submitted) ending today or yesterday (so a streak doesn't falsely drop to 0 in the morning before today's first task is checked off).

14. **Chat Context & Offline Resilience:**
    - `POST /chat` uses `get_optional_current_user` so logged-in sessions inject `[STUDENT PROFILE]` (`name`, `college`, `year_of_study`, `target_cgpa`, `weekly_free_hours`, `best_study_time`) into `STUDENT CONTEXT`, while unauthenticated backend API/test callers remain supported. Missing academic/placement sections explicitly emit `"None recorded"` so Ollama responds `"I don't have that"` instead of inventing marks or dates.
    - `GET /chat/status` checks local Ollama reachability and configured model so the Chat page renders a clear offline recovery card alongside `503 ollama_unavailable` error handling; `GET /chat/sessions` lists persistent conversation threads.
