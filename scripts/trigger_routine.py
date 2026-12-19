"""Dev CLI utility to immediately trigger 7 AM and/or 10 PM routine notifications for testing."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_settings
from app.db import db_session, init_db
from app.services import notification_service, scheduler_service


def main() -> int:
    parser = argparse.ArgumentParser(description="Trigger Sensei 7 AM / 10 PM notifications immediately.")
    parser.add_argument(
        "--kind",
        choices=["morning", "evening", "both"],
        default="both",
        help="Which routine notification to trigger (default: both).",
    )
    parser.add_argument(
        "--email",
        default=None,
        help="Target specific user email (defaults to all users in the DB).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        default=True,
        help="Trigger immediately even if already sent today (default).",
    )
    parser.add_argument(
        "--no-force",
        action="store_true",
        help="Respect existing daily dedupe key instead of re-sending today.",
    )
    args = parser.parse_args()

    settings = get_settings()
    init_db(settings.db_path)
    force_kinds = None if args.no_force else ({"morning", "evening"} if args.kind == "both" else {args.kind})

    with db_session(settings.db_path) as conn:
        if args.email:
            users = conn.execute("SELECT id, email, name FROM users WHERE LOWER(email) = LOWER(?)", (args.email.strip(),)).fetchall()
        else:
            users = conn.execute("SELECT id, email, name FROM users ORDER BY id ASC").fetchall()

        if not users:
            print("No users found to notify.")
            return 1

        now_local = datetime.now(scheduler_service.get_tz(settings.timezone))
        for u in users:
            sent = notification_service.evaluate_and_send_for_user(
                conn,
                user_id=int(u["id"]),
                now_local=now_local,
                settings=settings,
                force_kinds=force_kinds,
            )
            print(f"User {u['email']} (id={u['id']}): triggered {len(sent)} notification(s).")
            for item in sent:
                print(f"  - [{item.notification_type}] ({item.status}) {item.title} :: {item.body}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
