"""Safe online SQLite backup utility for Sensei (WAL-safe via sqlite3.backup)."""

from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.config import get_settings


def create_backup(db_path: Path, backup_dir: Path, keep: int = 14) -> Path:
    """Create a WAL-safe online SQLite backup and prune old snapshots."""
    if not db_path.exists():
        raise FileNotFoundError(f"Database file not found: {db_path}")

    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest_path = backup_dir / f"sensei_{timestamp}.db"
    if dest_path.exists():
        # Avoid collision if called twice in the same second.
        dest_path = backup_dir / f"sensei_{timestamp}_{datetime.now().strftime('%f')}.db"

    src_conn = sqlite3.connect(str(db_path), timeout=30.0)
    dst_conn = sqlite3.connect(str(dest_path))
    try:
        src_conn.backup(dst_conn)
        dst_conn.commit()
        check_row = dst_conn.execute("PRAGMA integrity_check").fetchone()
        if not check_row or check_row[0] != "ok":
            raise RuntimeError(f"Backup integrity check failed: {check_row}")
    except Exception:
        dst_conn.close()
        if dest_path.exists():
            dest_path.unlink()
        raise
    else:
        dst_conn.close()
    finally:
        src_conn.close()

    if keep > 0:
        snapshots = sorted(
            backup_dir.glob("sensei_*.db"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for stale in snapshots[keep:]:
            stale.unlink(missing_ok=True)

    return dest_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a safe online backup of Sensei SQLite DB.")
    parser.add_argument("--keep", type=int, default=14, help="Number of recent backups to keep (default: 14).")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Output directory for backups (default: <db_dir>/backups).",
    )
    args = parser.parse_args()

    settings = get_settings()
    if settings.db_path == ":memory:":
        print("Cannot back up an in-memory SQLite database.", file=sys.stderr)
        return 1

    db_path = Path(settings.db_path)
    backup_dir = args.out_dir if args.out_dir is not None else db_path.parent / "backups"

    created = create_backup(db_path=db_path, backup_dir=backup_dir, keep=args.keep)
    size_kb = created.stat().st_size / 1024
    print(f"Backup OK (integrity_check=ok): {created} ({size_kb:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
