import pytest

from common.schemas import Request
from gateway.policies import make_tier_policy
from common.schemas import ReplicaState, Replica

@pytest.mark.parametrize("name", ["always-small", "always-large", "random", "by-class", "load-aware"])
def test_policy_has_its_registered_name(name):
    assert make_tier_policy(name).name == name


@pytest.mark.parametrize("sla_class, tier", [
    ("interactive", "small"),
    ("standard", "small"),
    ("batch", "large"),
    ("interative", "small"),      # typo: unknown classes go to small
])
def test_by_class_routing(sla_class, tier):
    request = Request(id="r1", prompt="hi", sla_class=sla_class)
    assert make_tier_policy("by-class").choose_tier(request, {}) == tier

@pytest.mark.parametrize("sla_class, outstanding, tier", [
    ("standard", 59, "small"),
    ("standard", 60, "large"),
    ("interactive", 60, "small"),           # interactive never moves
])
def test_load_aware(sla_class, outstanding, tier):
    request = Request(id="r1", prompt="hi", sla_class=sla_class)
    states = {
        "small": [
            ReplicaState(
                replica=Replica(tier="small", url="http://test"),
                outstanding=outstanding,
            )
        ]
    }
    assert make_tier_policy("load-aware").choose_tier(request, states) == tier