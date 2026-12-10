"""Locate bundled data files whether the code runs from the repo or from a deployed ``backend/`` only.

The canonical demo briefs (original, illustrative scenarios) live at ``<repo>/practice_briefs.json``.
Serverless builds that use
``backend/`` as the project root (Vercel) cannot see the repo root, so an identical copy ships in
``app/data/practice_briefs.json``; ``tests/unit/test_resources.py`` fails if the two drift apart.
"""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
REPO_BRIEFS = REPO_ROOT / "practice_briefs.json"
BUNDLED_BRIEFS = Path(__file__).resolve().parent / "data" / "practice_briefs.json"


def default_briefs_path() -> Path:
    """The repo-root briefs when present, else the copy bundled with the backend."""
    return REPO_BRIEFS if REPO_BRIEFS.is_file() else BUNDLED_BRIEFS
