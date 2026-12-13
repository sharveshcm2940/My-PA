# Sensei — Personal Study Assistant Backend

Offline, zero-cost backend for a personal study mentor, teacher, and task commander built with **FastAPI**, **SQLite**, and a local **Ollama** LLM.

## Project Structure

```text
Sensei/
├── app/
│   ├── main.py                  # FastAPI app, lifespan, error handlers
│   ├── config.py                # Typed settings from .env
│   ├── db.py                    # SQLite connection & schema setup
│   ├── exceptions.py            # Domain exceptions & JSON error handlers
│   ├── routers/                 # HTTP endpoints (chat, tasks, academics, placement, memory, scheduler)
│   ├── schemas/                 # Pydantic v2 request/response validation models
│   └── services/                # Business logic, CGPA math, embeddings, Ollama client, scheduler
├── prompts/
│   └── system.txt               # Sensei system prompt
├── tests/
│   ├── conftest.py
│   ├── test_cgpa.py             # Unit & API tests for CGPA/SGPA calculations
│   ├── test_scheduler.py        # Unit & API tests for 7 AM / 9 PM scheduling logic
│   └── test_api_modules.py      # Integration tests for Tasks, Placement, Memory, and streaming Chat
├── .env.example
├── requirements.txt
└── README.md
```

## Prerequisites (100% Offline & Free)

1. **Python 3.12+**
2. **Ollama** installed locally: https://ollama.com/download

Pull a local chat model and an embedding model once while online (afterward everything runs completely offline):

```bash
ollama pull llama3.2
ollama pull nomic-embed-text
```

> If `nomic-embed-text` is unavailable or Ollama is temporarily stopped, the Memory module automatically falls back to deterministic local n-gram hash embeddings so notes and search continue working offline.

## Setup

1. Create and activate a virtual environment, then install dependencies:

   **Windows (PowerShell):**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

   **macOS / Linux:**
   ```bash
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```

2. Configure environment variables:

   ```powershell
   Copy-Item .env.example .env
   ```

   Edit `.env` to set your preferred local Ollama model (`OLLAMA_MODEL`), embedding model (`OLLAMA_EMBED_MODEL`), timezone (`TIMEZONE`), and schedule hours (`DAILY_PLAN_HOUR=7`, `DAILY_REVIEW_HOUR=21`).

3. Start the Ollama daemon (if not already running):

   ```bash
   ollama serve
   ```

4. Run the FastAPI server:

   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
   ```

5. Open the paper-planner frontend at `http://127.0.0.1:8000/` (interactive API docs are at `http://127.0.0.1:8000/docs`, health check at `GET /health`).

## Modules & Key Endpoints

- **Chat (`POST /chat`, `GET /chat/history/{session_id}`):**
  Loads `prompts/system.txt`, retrieves relevant memories via embedding similarity, injects active tasks, upcoming exams, recent marks, and placement status, and streams the Ollama reply over Server-Sent Events (`text/event-stream`).

  Example streaming request:
  ```bash
  curl -N -X POST http://127.0.0.1:8000/chat \
    -H "Content-Type: application/json" \
    -d '{"message": "what should I do now?", "session_id": "main"}'
  ```

- **Tasks (`/tasks`):**
  Full CRUD with `title`, `course_category`, `due_date`, `priority` (`low|medium|high|urgent`), `estimated_minutes` (**required**—omitting it returns HTTP `422` asking for a time estimate), optional `marks_weightage`, `status` (`pending|in_progress|completed|missed|cancelled`), `slip_count`, and `recurrence` (`none|daily|weekly|monthly`). Completing a recurring task automatically creates the next occurrence.

- **Academics (`/academics`):**
  - Manage `semesters`, `courses` (including 0-credit courses and `study_hours_estimate`), internal/assignment/exam `assessments`, and editable `grading-scale` (`GET`/`PUT /academics/grading-scale`).
  - `GET /academics/cgpa` returns recorded and projected CGPA plus semester breakdown.
  - `POST /academics/cgpa/target-sgpa` computes the required SGPA to reach a target CGPA.
  - `POST /academics/cgpa/endsem-targets` computes the exact end-semester marks needed per course to hit a target SGPA or CGPA, showing full step-by-step working.
  - `GET /academics/courses/roi` ranks active courses by marks gained per hour of effort.
  - `POST` / `GET /academics/courses/{course_id}/study-plan` builds a backward study plan from `exam_date` covering topics, revision cycles, and past-paper practice.
  - **Teaching Mode (`/academics/teach/*`):** Start a lesson + quiz (`POST /academics/teach/start`), submit answers (`POST /academics/teach/sessions/{id}/submit`), fetch due weak points (`GET /academics/teach/due-reviews`), and review them across spaced intervals of **1, 3, 7, and 21 days** (`POST /academics/teach/weak-points/{id}/review`).

- **Placement (`/placement`):**
  - Track `topics` (`aptitude`, `dsa`, `core_cs`, `sql`, `hr`, `communication`, etc.), `practice` logs (including `solved_without_ai`), `mocks`, and `GET /placement/summary`.
  - **15-Question Diagnostic & 12-Week Roadmap:** `POST /placement/diagnostic/start`, `POST /placement/diagnostic/{id}/submit`, `GET /placement/roadmap`.
  - **Adaptive Daily Practice Set:** `POST /placement/daily-practice/generate` (1 aptitude, 1 DSA coding problem, 1 core CS concept with difficulty adapted from recent results) and `POST /placement/daily-practice/{date}/submit`.
  - **4-Stage Coding Mentor:** `POST /placement/mentor/start` + `POST /placement/mentor/{id}/reveal` enforces progressive reveal (`hint_1` -> `hint_2` -> `approach` -> `code`), rejecting attempts to jump straight to code.
  - **Mock Interviews:** `POST /placement/interviews/start` + `POST /placement/interviews/{id}/respond` asks strict follow-up questions and grades `correctness`, `clarity`, and `confidence`.
  - **Company Tracker with Cutoff Warnings:** `/placement/companies` tracks `min_cgpa`, `deadline_date`, `rounds`, and `status`, automatically flagging `cutoff_warning` when your recorded CGPA is below the cutoff.
  - **Resume Review:** `POST /placement/resume-review` returns specific line-by-line fixes.

- **Memory (`/memory`):**
  Store notes or summarize chat sessions (`POST /memory/summarize-session`) with embeddings and retrieve top matches via `GET /memory/search?q=...`.

- **Task Engine & Scheduler (`/scheduler`):**
  Background asyncio scheduler triggers:
  - **7:00 AM (`POST /scheduler/run-morning?free_hours=4.0`):** Ranks tasks by deadline, marks weightage (from task or matching course assessments), and effort with a one-line explanation per item; caps Today's Plan at **3 must-do** and **3 should-do** items; detects time overload when demand exceeds `free_hours` and proposes concrete `move` or `drop` recommendations.
  - **9:00 PM (`POST /scheduler/run-evening`, `POST /scheduler/reviews/{review_date}/submit`):** Asks what got done, moves unfinished items (incrementing `slip_count`), and asks one direct follow-up question about why whenever a task has slipped 2+ times.
  - **Weekly Review (`GET /scheduler/weekly-review`):** Computes 7-day completion rate, time spent per subject, and the single habit to fix next week from evidence.
  Endpoints: `/scheduler/run-morning`, `/scheduler/plan/today`, `/scheduler/run-evening`, `/scheduler/review/today`, `/scheduler/reviews/pending`, `/scheduler/reviews/{review_date}/submit`, `/scheduler/weekly-review`.

## Running Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
