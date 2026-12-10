"""The briefs bundled with the backend (for serverless deploys) must match the repo-root copy."""

from app.resources import BUNDLED_BRIEFS, REPO_BRIEFS, default_briefs_path


def test_bundled_briefs_are_identical_to_the_repo_copy():
    assert BUNDLED_BRIEFS.read_bytes() == REPO_BRIEFS.read_bytes()


def test_repo_copy_is_preferred_when_present():
    assert default_briefs_path() == REPO_BRIEFS
