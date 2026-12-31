import random
from collections import defaultdict
from typing import Protocol

from common.schemas import Request, ReplicaState


class TierPolicy(Protocol):
    name: str
    def choose_tier(self, request: Request, states: dict[str, list[ReplicaState]]) -> str: ...


class ReplicaPicker(Protocol):
    name: str
    def pick(self, tier: str, candidates: list[ReplicaState]) -> ReplicaState: ...

# ---- tier policies (router baselines) ----
class AlwaysTier:
    def __init__(self, tier: str):
        self.tier = tier
        self.name = f"always-{tier}"

    def choose_tier(self, request: Request, states: dict[str, list[ReplicaState]]) -> str:
        return self.tier

class ByClassTier:
    name = "by-class"
    def choose_tier(self, request: Request, states: dict[str, list[ReplicaState]]) -> str:
        return "large" if request.sla_class=="batch" else "small"

class LoadAwareTier:
    name = "load-aware"
    def __init__(self, limit: int = 100):
        self.limit = limit
    def choose_tier(self, request: Request, states: dict[str, list[ReplicaState]]) -> str:
        if request.sla_class=="batch":
            return "large"
        elif request.sla_class=="standard" and sum(state.outstanding for state in states['small'])>=self.limit:
            return "large"
        else:
            return "small"

class ShedStandardTier:
    name = "shed-standard"
    def __init__(self, limit: int = 100):
        self.limit = limit
    def choose_tier(self, request: Request, states: dict[str, list[ReplicaState]]) -> str|None:
        if request.sla_class=="batch":
            return "large"
        elif request.sla_class=="standard" and sum(state.outstanding for state in states['small'])>=self.limit:
            return None
        else:
            return "small"

class RandomTier:
    name = "random"

    def __init__(self, p_small: float = 0.5, rng: random.Random | None = None):
        self.p_small = p_small
        self.rng = rng or random.Random()

    def choose_tier(self, request: Request, states: dict[str, list[ReplicaState]]) -> str:
        return "small" if self.rng.random() < self.p_small else "large"


# ---- replica pickers (load-balancing baselines) ----
class RoundRobin:
    name = "round-robin"

    def __init__(self):
        self._counter: dict[str, int] = defaultdict(int)

    def pick(self, tier: str, candidates: list[ReplicaState]) -> ReplicaState:
        i = self._counter[tier]
        self._counter[tier] += 1
        return candidates[i % len(candidates)]


class PowerOfTwoChoices:
    name = "p2c"

    def __init__(self, rng: random.Random | None = None):
        self.rng = rng or random.Random()

    def pick(self, tier: str, candidates: list[ReplicaState]) -> ReplicaState:
        if len(candidates) == 1:
            return candidates[0]
        a, b = self.rng.sample(candidates, 2)
        return a if a.outstanding <= b.outstanding else b


# ---- registry: pick policies by name from env/config ----
def make_tier_policy(name: str):
    if name == "always-small":
        return AlwaysTier("small")
    if name == "always-large":
        return AlwaysTier("large")
    if name == "random":
        return RandomTier()
    if name == "by-class":
        return ByClassTier()
    if name== "load-aware":
        return LoadAwareTier()
    if name=="shed-standard":
        return ShedStandardTier()
    raise ValueError(f"unknown tier policy: {name}")


def make_picker(name: str):
    if name == "round-robin":
        return RoundRobin()
    if name == "p2c":
        return PowerOfTwoChoices()
    raise ValueError(f"unknown replica picker: {name}")
