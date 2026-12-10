from pathlib import Path

import pytest

from app.domain.trading.brief import BriefSet, load_briefs

BRIEFS_PATH = Path(__file__).resolve().parents[2] / "practice_briefs.json"


@pytest.fixture(scope="session")
def briefs() -> BriefSet:
    return load_briefs(BRIEFS_PATH)


SCENARIO_IDS = [f"MB{i:02d}" for i in range(1, 11)]
