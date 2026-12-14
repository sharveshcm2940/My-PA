"""Remove local Python caches and frontend build outputs safely (keeps .env, data/, and venvs)."""

from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", ".venv", "node_modules", "data", "dev-mail"}
CACHE_DIR_NAMES = {"__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache", "coverage"}
CACHE_FILE_SUFFIXES = (".pyc", ".pyo", ".tsbuildinfo")


def _dir_size(path: Path) -> int:
    total = 0
    for item in path.rglob("*"):
        if item.is_file():
            try:
                total += item.stat().st_size
            except OSError:
                pass
    return total


def clean_workspace(root: Path = ROOT) -> tuple[int, int]:
    """Delete cache directories and build outputs under root; return (items_removed, bytes_freed)."""
    removed = 0
    freed = 0

    targets: list[Path] = []
    for path in root.rglob("*"):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.is_dir() and (
            path.name in CACHE_DIR_NAMES
            or path in {root / "web" / "dist", root / "web" / ".vite", root / "web" / "coverage"}
        ):
            targets.append(path)

    for target in sorted(targets, key=lambda p: len(p.parts), reverse=True):
        if target.exists():
            freed += _dir_size(target)
            shutil.rmtree(target, ignore_errors=True)
            removed += 1

    for path in root.rglob("*"):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.is_file() and path.suffix in CACHE_FILE_SUFFIXES:
            try:
                freed += path.stat().st_size
                path.unlink()
                removed += 1
            except OSError:
                pass

    return removed, freed


if __name__ == "__main__":
    count, bytes_freed = clean_workspace()
    print(f"Cleaned {count} cache/build item(s), freed {bytes_freed / (1024 * 1024):.2f} MiB.")
