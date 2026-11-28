"""How long activated skills stay in context.

The policy is *pure*: it takes the current list of active skill names (oldest first)
and returns a new list. Keeping state out of the policy means the list can live in
LangGraph state and be checkpointed per conversation thread.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from skill_runtime.errors import SkillLimitError


class LifecycleMode(StrEnum):
    PERSISTENT = "persistent"  # skills stay active until explicitly deactivated
    BOUNDED = "bounded"  # at most N skills; least recently activated is evicted
    EPHEMERAL = "ephemeral"  # skills are cleared at the end of every turn


@dataclass(frozen=True)
class ActivationChange:
    active: list[str]
    evicted: list[str] = field(default_factory=list)
    already_active: bool = False


@dataclass(frozen=True)
class LifecyclePolicy:
    mode: LifecycleMode = LifecycleMode.PERSISTENT
    max_active: int = 5
    pinned: frozenset[str] = frozenset()

    def __init__(
        self,
        mode: LifecycleMode | str = LifecycleMode.PERSISTENT,
        max_active: int = 5,
        pinned: Iterable[str] = (),
    ):
        mode = LifecycleMode(mode)
        pinned = frozenset(pinned)
        if max_active < 1:
            raise ValueError("max_active must be at least 1")
        if mode is LifecycleMode.BOUNDED and len(pinned) > max_active:
            raise ValueError("More pinned skills than max_active allows")
        object.__setattr__(self, "mode", mode)
        object.__setattr__(self, "max_active", max_active)
        object.__setattr__(self, "pinned", pinned)

    def initial(self) -> list[str]:
        return sorted(self.pinned)

    def activate(self, active: Sequence[str], name: str) -> ActivationChange:
        current = list(active)
        if name in current:
            # Re-activation counts as "recently used" for bounded eviction.
            current.remove(name)
            current.append(name)
            return ActivationChange(active=current, already_active=True)

        evicted: list[str] = []
        if self.mode is LifecycleMode.BOUNDED:
            while len(current) >= self.max_active:
                victim = next((s for s in current if s not in self.pinned), None)
                if victim is None:
                    raise SkillLimitError(
                        f"Cannot activate {name!r}: {self.max_active} skills are active "
                        "and all of them are pinned"
                    )
                current.remove(victim)
                evicted.append(victim)
        current.append(name)
        return ActivationChange(active=current, evicted=evicted)

    def deactivate(self, active: Sequence[str], name: str) -> list[str]:
        if name in self.pinned:
            raise SkillLimitError(f"Skill {name!r} is pinned and cannot be deactivated")
        return [s for s in active if s != name]

    def end_turn(self, active: Sequence[str]) -> list[str]:
        if self.mode is LifecycleMode.EPHEMERAL:
            return [s for s in active if s in self.pinned]
        return list(active)
