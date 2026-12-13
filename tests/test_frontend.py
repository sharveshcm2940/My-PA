"""Smoke and design-constraint tests for the static paper-planner frontend."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


def test_frontend_routes_serve_cleanly(client: TestClient) -> None:
    index = client.get("/")
    assert index.status_code == 200
    assert "Sensei" in index.text
    assert "Personal Study Planner" in index.text

    for path in (
        "/static/styles.css",
        "/static/js/app.js",
        "/static/js/api.js",
        "/static/js/icons.js",
        "/static/js/views/today.js",
        "/static/js/views/chat.js",
        "/static/js/views/tasks.js",
        "/static/js/views/marks.js",
        "/static/js/views/placement.js",
        "/static/js/views/review.js",
    ):
        resp = client.get(path)
        assert resp.status_code == 200, f"Failed serving {path}"


def test_frontend_adheres_to_paper_palette_and_hard_no_list() -> None:
    css = (FRONTEND_DIR / "styles.css").read_text(encoding="utf-8")
    for token in ("#FAF7F2", "#2B2623", "#C2603E", "#5E7F6A", "#1F1C1A", "16px", "1.6", "8px"):
        assert token in css

    assert "backdrop-filter" not in css.lower()
    assert "linear-gradient" not in css.lower()

    banned = ("ai-powered", "sparkle", "magic-wand", "typing-dots", "robot")
    all_files = [
        FRONTEND_DIR / "index.html",
        FRONTEND_DIR / "styles.css",
        *(FRONTEND_DIR / "js").rglob("*.js"),
    ]
    for file_path in all_files:
        text = file_path.read_text(encoding="utf-8")
        lower = text.lower()
        for word in banned:
            assert word not in lower, f"Banned term '{word}' found in {file_path}"
        # Ensure no emoji characters in UI source
        assert not any(ord(ch) > 0x2700 for ch in text if ch not in {"—", "–", "·", "•"}), (
            f"Unexpected high-codepoint symbol/emoji in {file_path}"
        )

    today_js = (FRONTEND_DIR / "js" / "views" / "today.js").read_text(encoding="utf-8")
    tasks_js = (FRONTEND_DIR / "js" / "views" / "tasks.js").read_text(encoding="utf-8")
    assert "Nothing planned yet. Add the first thing that's worrying you." in today_js
    assert "Nothing planned yet. Add the first thing that's worrying you." in tasks_js
