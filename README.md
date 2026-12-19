# Sensei — The Campus Notebook

Offline-first personal study, task, academic, and placement companion built with **FastAPI**, **SQLite**, a local **Ollama** LLM, and an installable **React + Vite + Tailwind + Workbox PWA** frontend designed around *The Campus Notebook* aesthetic.

Everything runs offline and for free with no paid APIs.

## Project Structure

```text
Sensei/
├── app/                         # FastAPI backend
│   ├── main.py                  # App factory, routers, lifespan & domain error handlers
│   ├── config.py                # Typed Pydantic settings loaded from .env
│   ├── db.py                    # SQLite schema initialization & helpers
│   ├── exceptions.py            # Domain exceptions & HTTP status mappings
│   ├── routers/                 # auth, onboarding, chat, tasks, academics, placement, memory, scheduler, settings, notifications
│   ├── schemas/                 # Pydantic v2 validation models
│   └── services/                # Auth/JWT/CSRF, CGPA math, spaced repetition, placement coach, Ollama client, push dispatcher
├── alembic/                     # Database migrations (0001..0006)
├── prompts/
│   └── system.txt               # Sensei mentor/teacher/commander system prompt
├── scripts/
│   ├── backup_db.py             # SQLite backup utility
│   ├── clean.py                 # Removes local Python caches and frontend build outputs safely
│   ├── generate_vapid_keys.py   # Offline ECDSA P-256 VAPID keypair generator for Web Push
│   ├── generate_pwa_icons.py    # Generates 192/512/maskable/Apple-touch notebook icons
│   ├── seed_demo.py             # Idempotent demo account & Semester 6 seed script
│   └── trigger_routine.py       # Dev CLI to fire 7 AM / 10 PM routine checks immediately
├── tests/                       # Pytest backend, brain dump, routine, CGPA, scheduler, auth & push suites
├── web/                         # React + TypeScript + Tailwind + Workbox PWA frontend
│   ├── public/                  # manifest icons, apple-touch-icon, offline.html, robots.txt
│   ├── src/
│   │   ├── components/          # Campus Notebook UI primitives, AppShell, BrainDumpChecklistCard, NotificationCenterBell, PwaBanners
│   │   ├── context/             # AuthContext, ToastContext, PwaContext
│   │   ├── lib/                 # apiFetch (CSRF + refresh), offlineQueue (IndexedDB + conflict handling), domain clients
│   │   ├── pages/               # Today, Routine, Tasks, Chat, Study, Marks, Placement, Review, Settings, Me, Auth & Onboarding
│   │   └── sw.ts                # Workbox injectManifest SW (app shell, SWR API reads, mutation invalidation, push, sync)
│   └── tests/                   # Node unit tests for offline queue & sync conflict strategies
├── DECISIONS.md                 # Architectural & UX decisions
├── profile.md                   # Student profile and Semester 6 baseline notes
├── .env.example
├── .dockerignore
├── requirements.txt             # Production runtime dependencies
└── requirements-dev.txt         # Dev/test dependencies (includes -r requirements.txt)
```

## Prerequisites

1. **Python 3.12+**
2. **Node.js 20+** and **npm**
3. **Ollama** (optional for chat/AI practice; offline fallbacks stay active when stopped): https://ollama.com/download

```bash
ollama pull llama3.2
ollama pull nomic-embed-text
```

## Setup

### 1. Backend Environment & Migrations

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
# Include dev/test tools when developing locally:
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

For local HTTP (`http://127.0.0.1`), set `COOKIE_SECURE=false` in `.env` so browsers persist `httpOnly` auth cookies over localhost HTTP (leave `COOKIE_SECURE=true` in production HTTPS).

Generate offline VAPID keys for Web Push notifications:

```powershell
.\.venv\Scripts\python.exe scripts/generate_vapid_keys.py --write-env
```

Run database migrations:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
```

### 2. Frontend Dependencies

```powershell
cd web
npm install
cd ..
```

### 3. Seed Demo Data (Optional)

Create the verified demo account and Semester 6 starter plan idempotently:

```powershell
.\.venv\Scripts\python.exe scripts/seed_demo.py
```

- **Demo Email:** `sharveshcm29@gmail.com`
- **Demo Password:** `Sharvesh@2007`

## Environment Variables (`.env`)

| Group | Variables | Notes |
| --- | --- | --- |
| App & DB | `APP_NAME`, `SENSEI_DB_PATH`, `SYSTEM_PROMPT_PATH`, `FRONTEND_URL` | Defaults: `data/sensei.db`, `http://127.0.0.1:5173` |
| Local Ollama | `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `OLLAMA_EMBED_MODEL`, `OLLAMA_TIMEOUT_SECONDS` | Local offline LLM & embeddings (`nomic-embed-text`) |
| Scheduler | `TIMEZONE`, `SCHEDULER_ENABLED`, `DAILY_PLAN_HOUR`, `DAILY_PLAN_MINUTE`, `DAILY_REVIEW_HOUR`, `DAILY_REVIEW_MINUTE`, `DAILY_STUDY_BUDGET_MINUTES` | IST (`Asia/Kolkata`) 7:00 AM plan & 9:00 PM check-in |
| Memory | `MEMORY_TOP_K` | Number of retrieved memory notes per chat request |
| Auth & Security | `JWT_SECRET`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `REFRESH_TOKEN_EXPIRE_DAYS`, `COOKIE_SECURE`, `AUTH_COOKIE_SAMESITE`, `CSRF_ENABLED`, `LOGIN_RATE_LIMIT_MAX`, `LOGIN_RATE_LIMIT_WINDOW_SECONDS`, `ACCOUNT_LOCKOUT_THRESHOLD`, `ACCOUNT_LOCKOUT_MINUTES` | Argon2 hashing, httpOnly JWT cookies, refresh rotation + reuse detection, CSRF double-submit, 5-try lockout |
| Mailer | `MAILER_MODE`, `DEV_MAIL_DIR`, `MAILER_FROM`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_USE_TLS` | `dev` prints links to console and saves `.txt` files under `dev-mail/`; `smtp` sends real email |
| Google OAuth | `GOOGLE_OAUTH_ENABLED`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` | Optional; login button hides automatically when disabled/unconfigured |
| Web Push | `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT` | Generated via `scripts/generate_vapid_keys.py --write-env` |

## Running the App

### Development Mode (HMR)

Terminal 1 — FastAPI backend:
```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Terminal 2 — Vite frontend (proxies `/api/*` to `127.0.0.1:8000`):
```powershell
cd web
npm run dev -- --host 127.0.0.1 --port 5173
```

Open `http://127.0.0.1:5173`. API docs live at `http://127.0.0.1:8000/docs` and health check at `GET /health`.

### PWA Mode (Production Build + Service Worker)

Vite dev disables service worker precaching by default. To test the full Workbox Service Worker, offline fallback, and installability locally:

```powershell
cd web
npm run build
npm run preview -- --host 127.0.0.1 --port 4173
```

Keep FastAPI running on `127.0.0.1:8000` (`vite preview` proxies `/api/*` to `127.0.0.1:8000`) and open `http://127.0.0.1:4173`.

## Testing, Type Checking & Linting

```powershell
# Backend tests (CGPA, Scheduler, Auth/Onboarding, Phase 4 Study/Placement/Settings, Phase 5 Push/PWA)
.\.venv\Scripts\python.exe -m pytest -v

# Python linter
.\.venv\Scripts\python.exe -m ruff check app scripts tests

# Frontend TypeScript check + production PWA build
cd web; npm run build; cd ..

# Frontend offline queue & sync conflict unit tests
node --test web/tests/offlineQueue.test.mjs

# Clean local caches and build outputs (keeps .env, data/, and venvs)
.\.venv\Scripts\python.exe scripts/clean.py
cd web; npm run clean; cd ..
```

## Build & Production Deployment

1. **Generate secrets & push keys:** Set a strong random `JWT_SECRET`, `COOKIE_SECURE=true`, `MAILER_MODE=smtp` (with SMTP credentials), `FRONTEND_URL=https://your-domain.example`, and `VAPID_SUBJECT=mailto:you@your-domain.example` alongside keys from `scripts/generate_vapid_keys.py`.
2. **Apply migrations:**
   ```bash
   .venv/bin/python -m alembic upgrade head
   ```
3. **Build the PWA bundle:**
   ```bash
   cd web && npm ci && npm run build
   ```
4. **Serve behind HTTPS reverse proxy (Nginx / Caddy):**
   - Serve `web/dist/` statically with SPA history fallback (`try_files $uri /index.html;`) and `Cache-Control: no-cache` on `/sw.js`, `/index.html`, and `/manifest.webmanifest`.
   - Proxy `/api/` (stripping the `/api` prefix) to `uvicorn app.main:app --host 127.0.0.1 --port 8000` with `X-Forwarded-For` and `X-Forwarded-Proto https`.
   - Note: Web Push requires HTTPS in production (localhost works over HTTP for development).

## Modules & Key Endpoints

- **Auth & Onboarding (`/auth`, `/onboarding`):** Argon2id/bcrypt password hashing, `httpOnly` JWT access/refresh cookies with token-family reuse detection, CSRF double-submit protection, login rate limiting + 15-minute lockout, email verification & single-use password reset tokens, optional Google OAuth, and 4-step resumable onboarding.
- **Chat (`/chat`, `/chat/status`, `/chat/sessions`, `/chat/history/{session_id}`):** Loads `prompts/system.txt`, retrieves top memories, injects tasks/exams/marks/profile context, and streams Ollama replies via SSE (`text/event-stream`).
- **Tasks (`/tasks`):** Full CRUD with required `estimated_minutes`, `marks_weightage`, `slip_count`, and recurrence (`none|daily|weekly|monthly`). Supports offline creation/updates via IndexedDB queue + Workbox sync.
- **Academics (`/academics`):** Semesters, courses (including 0-credit courses), assessments, editable grading scale, deterministic SGPA/CGPA + end-sem target calculator, effort-ROI ranking, backward exam study plans, study focus session tracking, and spaced repetition (`1`, `3`, `7`, `21` days) teaching/quiz flow.
- **Placement (`/placement`):** 15-question diagnostic, 12-week roadmap checklist, adaptive daily practice set, 4-stage coding mentor (`hint_1` -> `hint_2` -> `approach` -> `code`), mock interviews, line-by-line resume review, and company tracker kanban with automatic CGPA cutoff & deadline warnings.
- **Scheduler (`/scheduler`):** 7 AM morning plan (`3` must-do + `3` should-do, overload flags), 9 PM evening check-in (slipped twice prompt), IST midnight rollover, and weekly review summary.
- **Push Notifications & Settings (`/notifications`, `/settings`):** Opt-in VAPID subscription management, quiet hours enforcement (`morning_plan`, `task_due_1h`, `evening_checkin`, `exam_3d`), theme preference (`light|dark|system`), JSON data export, and confirmed account deletion.
