import random
from collections import defaultdict
from typing import Protocol

from common.schemas import Request, ReplicaState


class TierPolicy(Protocol):
    name: str
    def choose_tier(self, request: Request) -> str: ...


class ReplicaPicker(Protocol):
    name: str
    def pick(self, tier: str, candidates: list[ReplicaState]) -> ReplicaState: ...


# ---- tier policies (router baselines) ----
class AlwaysTier:
    def __init__(self, tier: str):
        self.tier = tier
        self.name = f"always-{tier}"

    def choose_tier(self, request: Request) -> str:
        return self.tier


class RandomTier:
    name = "random"

    def __init__(self, p_small: float = 0.5, rng: random.Random | None = None):
        self.p_small = p_small
        self.rng = rng or random.Random()

    def choose_tier(self, request: Request) -> str:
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
