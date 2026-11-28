from __future__ import annotations

import pytest

from skill_runtime import LifecycleMode, LifecyclePolicy, SkillLimitError


def test_persistent_keeps_everything():
    policy = LifecyclePolicy()
    active = []
    for name in "abcdefg":
        active = policy.activate(active, name).active
    assert active == list("abcdefg")
    assert policy.end_turn(active) == active


def test_bounded_evicts_least_recently_activated():
    policy = LifecyclePolicy(LifecycleMode.BOUNDED, max_active=2)
    active = policy.activate([], "a").active
    active = policy.activate(active, "b").active
    active = policy.activate(active, "a").active  # refresh "a"
    change = policy.activate(active, "c")
    assert change.evicted == ["b"]
    assert change.active == ["a", "c"]


def test_bounded_never_evicts_pinned():
    policy = LifecyclePolicy("bounded", max_active=2, pinned=["p"])
    active = policy.initial()
    active = policy.activate(active, "a").active
    assert policy.activate(active, "b").active == ["p", "b"]


def test_bounded_all_pinned_raises():
    policy = LifecyclePolicy("bounded", max_active=1, pinned=["p"])
    with pytest.raises(SkillLimitError):
        policy.activate(policy.initial(), "a")


def test_ephemeral_clears_unpinned_at_end_of_turn():
    policy = LifecyclePolicy("ephemeral", pinned=["p"])
    active = policy.activate(policy.initial(), "a").active
    assert active == ["p", "a"]
    assert policy.end_turn(active) == ["p"]


def test_pinned_cannot_be_deactivated():
    policy = LifecyclePolicy(pinned=["p"])
    with pytest.raises(SkillLimitError):
        policy.deactivate(["p"], "p")
    assert policy.deactivate(["p", "a"], "a") == ["p"]


def test_invalid_configuration():
    with pytest.raises(ValueError):
        LifecyclePolicy(max_active=0)
    with pytest.raises(ValueError):
        LifecyclePolicy("bounded", max_active=1, pinned=["a", "b"])
