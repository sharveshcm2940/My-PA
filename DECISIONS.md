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


# Architecture & Product Decisions (Phase 4)

15. **Study Session Tracking (`study_sessions`) & Weak Points Listing:**
    - Added `study_sessions` (via Alembic `0002_phase4_study_settings`) linked to `courses` (`ON DELETE CASCADE`) and optional `course_topics` (`ON DELETE SET NULL`) so the Pomodoro Focus Timer logs real duration and mode (`pomodoro`, `revision`, `deep_work`) directly against each course.
    - Added `GET /academics/weak-points` (alongside `/academics/teach/due-reviews`) so Study course cards show total active weak items while the revision queue prioritizes due spaced-repetition prompts (1, 3, 7, 21 days).

16. **Deterministic CGPA, End-Sem Calculator & Placement Cutoff Fallback:**
    - All SGPA/CGPA calculations (`academics_service.py`) run in deterministic Python with half-up boundary rounding and retake grade replacement; targets exceeding 100% end-sem marks mark `is_feasible = false` cleanly.
    - `placement_service._get_effective_cgpa` falls back to `users.current_cgpa` when semester records are not yet entered so company cutoff warnings still fire immediately after onboarding.

17. **Placement Roadmap Checklist, Mentor Sessions & Mock Interview History:**
    - Persisted `completed_weeks_json` on `placement_roadmaps` (`PATCH /placement/roadmap/weeks/{week_number}`), plus `GET /placement/mentor` and `GET /placement/interviews` so Coding Mentor hint-ladder sessions and Mock Interview feedback persist across page reloads.
    - Company Kanban maps `target` / `applied` -> `Applied`, `oa` -> `Test`, `interview` -> `Interview`, `offer` -> `Offer`, and `rejected` -> `Rejected`, highlighting cutoff and deadline warnings in Pen Red.

18. **Settings, Data Export & Confirmed Account Deletion:**
    - Added `user_settings` (`theme`, notifications, quiet hours `HH:MM`) and `/settings` (`GET`, `PATCH`, `GET /settings/export`, `DELETE /settings/account`) behind CSRF + cookie authentication. Export excludes all credential hashes and token hashes; account deletion validates matching confirmation email + current password before deleting the user record and clearing auth cookies.


# Architecture & Product Decisions (Phase 5)

19. **Workbox `injectManifest` Service Worker & Mutation Cache Invalidation (`web/src/sw.ts`):**
    - Uses `vite-plugin-pwa` (`strategies: 'injectManifest'`) so app shell assets precache deterministically alongside `/offline.html`, safe `GET /api/*` reads use `StaleWhileRevalidate` (excluding `/api/auth/*` and `/api/settings/export`), and online `POST`/`PUT`/`PATCH`/`DELETE` `/api/*` requests run `NetworkOnly` with a `fetchDidSucceed` plugin that clears `sensei-api-reads` so immediate UI reloads after mutations never read stale cached GET snapshots.
    - Navigation failures fall back to cached `/index.html`, then cached `/offline.html`.

20. **IndexedDB Offline Mutation Queue & Conflict Handling (`web/src/lib/offlineQueue.ts` + `web/src/lib/api.ts`):**
    - When offline (`navigator.onLine === false` or network failure `status === 0`), non-GET mutations in `createTask`, `updateTask`, `submitEveningReview`, `submitTeach`, and `reviewWeakPoint` queue into IndexedDB (`sensei-offline-v1`, with `localStorage` fallback), merge optimistically into `TasksPage`, and replay via Workbox Background Sync (`sensei-offline-sync`) plus `online` / manual `Sync now` triggers.
    - Conflict handling: duplicate offline `create_task` titles skip safely, server-completed `update_task` targets preserve server completion without silently reopening, and HTTP `404` / `410` deleted targets drop cleanly with conflict notes surfaced in `PwaBanners`.

21. **Non-401 Public Session Probe (`GET /auth/session`):**
    - Public routes (`/login`, `/signup`, `/landing`) probe `GET /auth/session`, which returns HTTP `200` (`{authenticated, needs_refresh, user}`) instead of triggering spurious `401` browser console errors on unauthenticated visits, keeping Best Practices at `100` in Lighthouse.

22. **Web Push & Quiet Hours (`pywebpush` + `scripts/generate_vapid_keys.py`):**
    - VAPID ECDSA P-256 keys are generated offline via `scripts/generate_vapid_keys.py --write-env` and stored in `.env` (`VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT`).
    - `SchedulerRunner.run_tick()` dispatches opt-in notifications (`morning_plan`, `task_due_1h`, `evening_checkin`, `exam_3d`) via `/notifications/*`, honoring IST `quiet_hours_start` / `quiet_hours_end` (including midnight wrap-around) and deduplicating daily triggers via `notification_deliveries`.

23. **PWA Branding Icons & Code-Split Performance (`scripts/generate_pwa_icons.py` + `web/src/App.tsx`):**
    - Highlighter-yellow (`#FFD23F`) square icons with hand-drawn ink `"S"` (`#1E2A44`) generated deterministically as `icon-192.png`, `icon-512.png`, `icon-maskable-512.png`, `apple-touch-icon.png`, and `favicon.svg`.
    - Route-level `React.lazy` splits heavy pages (`TasksPage`, `StudyPage`, `MarksPage`, `PlacementPage`, `ReviewPage`, `SettingsPage`, `ChatPage`, `OnboardingPage`, `LandingPage`, `OfflinePage`) to achieve 92–100 Lighthouse Performance alongside 100 Accessibility and 100 Best Practices.


# Architecture & Performance Decisions (Chat Latency Optimization)

24. **Hardware-Matched Dual-Model Config & Ollama Tuning (`app/config.py`, `app/services/ollama_client.py`):**
    - Measured host hardware: 13th Gen Intel Core i9-13900H (14 cores / 20 threads), 16 GB physical RAM, Intel Iris Xe iGPU (no CUDA/discrete GPU -> Ollama runs 100% CPU via `llamacpp` at ~11–13 tok/s on `llama3.2:latest` 3.2B Q4_K_M).
    - Set `OLLAMA_KEEP_ALIVE=24h`, `OLLAMA_NUM_CTX=4096`, `OLLAMA_TEMPERATURE=0.2`, `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=q8_0`, and per-feature `num_predict` caps (`chat=400`, `plan=500`, `quiz=600`, `deep=600`). Added background startup warmup (`app/main.py` lifespan) with a 1-token chat + embed request so models stay hot in RAM.
    - Configured `OLLAMA_FAST_MODEL` (chat, check-ins, short answers) and `OLLAMA_DEEP_MODEL` (teaching, mock interviews, resume review, `think_harder`) with automatic `/api/tags` availability check and safe fallback to `fast_model` so missing secondary tags never trigger 404 errors on 16 GB hosts. Both models stay set to `llama3.2` in `.env` by default given 16 GB host RAM headroom (~2.7–4 GB free alongside OS/IDE/Vite), with `qwen2.5:7b` recommended when RAM >= 24 GB or a discrete GPU is available.
    - `"think": false` is sent by default on `/api/chat`, and `"think": true` only when `think_harder: true` is opted into (with HTTP 400 fallback for non-thinking models like Llama 3.2).

25. **Prefix-Friendly Concise Prompt, Scoped Context, Rolling 6-Turn Summaries & Cached Retrieval (`prompts/system.txt`, `app/services/chat_service.py`, `app/services/memory_service.py`):**
    - Trimmed `prompts/system.txt` from ~922 estimated tokens (3,688 chars) down to <400 tokens (~395 est. tokens / 1,579 chars), placed byte-identical first with static `[STUDENT PROFILE]` immediately after so Ollama reuses the leading KV prefix.
    - Scoped context dynamically via `intent_router.analyze_chat_context_scope`: pure concept questions skip academic/task/placement dumps, single-course/unit questions filter to just that unit, and broad queries receive compact headers.
    - Replaced 10-turn raw history with `keep_recent=6` verbatim turns plus a persisted rolling digest in `chat_session_summaries`.
    - Added bounded TTL caches (`_EMBED_CACHE`, `_SEARCH_CACHE`), zero-memory early exit, `top_k <= 3`, and concurrent `asyncio.create_task` memory embedding overlapped with SQLite reads.

26. **Deterministic Code Intent Router & Tight Chat UI (`app/services/intent_router.py`, `web/src/pages/ChatPage.tsx`):**
    - Greetings, simple navigation (`open marks`, etc.), today's tasks, next/course exams, CGPA/SGPA lookups, needed SGPA/target math, attendance checks, streaks, and notification previews execute purely in Python (< 10 ms), while mixed eligibility/time-budget queries inject `[COMPUTED FACTS]` so the LLM only phrases verified numbers. Fixed `"give me a ... summary"` false assignment trigger in `chat_actions.py`.
    - Split `ChatMessageRow` with `React.memo`, buffered live tokens in an isolated streaming row with `requestAnimationFrame` (flushing token #1 immediately), replaced spinners with `"Sensei is thinking..."` + Stop button, and added opt-in `Think harder` toggle plus instant quick-reply chips.


# Architecture & Product Decisions (Brain Dump & 7 AM / 10 PM Routine)

27. **Brain Dump Extraction with Strict Anti-Merge / Anti-Invention Guard (`app/services/brain_dump_service.py`):**
    - `POST /tasks/brain-dump/parse` extracts items via Ollama JSON mode (`format="json"`), retries once with a repair prompt on malformed JSON, and falls back deterministically to a rule-based splitter (handling commas, `"and"`, semicolons, newlines, bullets, and Tamil/English connectors like `aprom`/`appuram`/`mattum`/`மற்றும்`).
    - Any LLM extraction that returns fewer items than obvious comma/bullet segments (silent merge/drop) or includes fabricated tokens absent from English input is rejected in favor of the deterministic split, guaranteeing zero merged, invented, or lost tasks. For dumps exceeding 15 items (e.g., 30-item dumps), the deterministic splitter runs directly to avoid `num_predict` truncation.
    - `POST /chat` detects multi-task brain dumps (or `preview_brain_dump: true`) and emits an interactive `draft_checklist` SSE event rather than writing to the database prematurely, allowing inline editing of titles, category chips, minutes, due dates, item deletion, and a single `"Add all to today"` confirmation (`POST /tasks/brain-dump/confirm`). Legacy explicit `"Assign ..."` chat automation remains backward compatible.

28. **Daily 7 AM & 10 PM Routine Notifications + In-App Fallback (`app/services/notification_service.py`):**
    - Extended `user_settings` with `routine_timezone` (`Asia/Kolkata`), `morning_plan_time` (`07:00`), and `evening_checkin_time` (`22:00`), configurable via `/settings` and `/notifications/routine`.
    - `dispatch_due_notifications` evaluates every user in their configured timezone and uses deterministic plain templates (`"Morning, <name>. Here's today's list."`, `"Did you finish today's list?"`, and `"All N done today."` when everything is already ticked so completed items are never queried again).
    - `notification_deliveries` records `in_app_only` deliveries alongside Web Push (`sent`) and `skipped_quiet_hours`, pruning expired 404/410 push endpoints automatically so blocked/unsupported browsers still receive full interactive Today prompt cards and Notification Centre alerts (`GET /notifications/in-app`), deduplicated per user/day via `dedupe_key`.

29. **Automatic Carry-Over & Ordering (`app/services/tasks_service.py`, `app/services/scheduler_service.py`):**
    - `GET /tasks/today` returns Today's checklist ordered by priority (`urgent` -> `high` -> `medium` -> `low`) and `estimated_minutes` ascending, normalizing UTC completion timestamps to IST.
    - `"Some done"`, `"Not yet"` (with 5 reason chips), and midnight rollover (`ensure_daily_rollover`) automatically move unfinished tasks to the next day with `carried_over = 1`, `carried_over_from`, and `checkin_reason`.

30. **Interactive Workflows Replacing Kanban & Maintainable Daily Routine (`web/src/pages/RoutinePage.tsx`, `TasksPage.tsx`, `StudyPage.tsx`, `PlacementPage.tsx`):**
    - Replaced the multi-column `<KanbanBoard />` views across Tasks (`Focus Desk` with active spotlight card, priority cycling, and grouped action stream), Study (`Study Studio` with course filter + 4-step readiness stepper cards), and Placement (`Prep & Tracker` with interactive readiness track and clickable 4-milestone company application cards).
    - Added `daily_routine_items` and `daily_routine_logs` (`alembic/versions/0006_daily_routine_tracker.py`) plus `/notifications/routine/items` and `/notifications/routine/today/{id}/toggle` so users can maintain recurring daily blocks, track 7-day adherence dots, and respond at 10:00 PM to whether both their daily routine blocks and today's tasks were followed.
