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
