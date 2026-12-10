"""The default congestion proxy is a documented config file, validated on load, and always 'modelled'."""

import json
from datetime import date

import pytest

from app.logistics import default_profile, load_profile, recommend_arrival
from app.logistics.arrival import DEFAULT_PROFILE_PATH

MONDAY = date(2026, 12, 7)


def test_default_profile_states_its_assumptions_and_basis():
    p = default_profile()
    assert p.version
    assert len(p.assumptions) >= 3
    assert any("not measured" in a.lower() for a in p.assumptions)
    assert set(range(p.open_hour, p.close_hour)) <= set(p.hourly)
    assert set(p.day_factor) == set(range(7))


def test_recommend_arrival_uses_the_default_profile_when_none_is_given():
    slots = recommend_arrival("Tomatoes", MONDAY)
    assert len(slots) == 3
    assert all(s.basis == "modelled" for s in slots)


def _write(tmp_path, **changes):
    raw = json.loads(DEFAULT_PROFILE_PATH.read_text(encoding="utf-8"))
    raw.update(changes)
    path = tmp_path / "profile.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    return path


@pytest.mark.parametrize("changes", [
    {"basis": "measured"},                       # the proxy may never claim to be measured
    {"hourly": {"4": "1.5"}},                    # out of [0, 1] and missing hours
    {"open_hour": 18, "close_hour": 4},
    {"weights": {"congestion": "-1", "freshness": "0.4"}},
    {"default_perishability": "unknown-class"},
    {"assumptions": []},
])
def test_invalid_profiles_are_rejected(tmp_path, changes):
    with pytest.raises(ValueError):
        load_profile(_write(tmp_path, **changes))


def test_a_valid_copy_loads(tmp_path):
    assert load_profile(_write(tmp_path)).version == default_profile().version
