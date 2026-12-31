import pytest

from common.schemas import Request
from gateway.policies import make_tier_policy
from common.schemas import ReplicaState, Replica

@pytest.mark.parametrize("name", ["always-small", "always-large", "random", "by-class", "load-aware", "shed-standard"])
def test_policy_has_its_registered_name(name):
    assert make_tier_policy(name).name == name


@pytest.mark.parametrize("sla_class, tier", [
    ("interactive", "small"),
    ("standard", "small"),
    ("batch", "large"),
    ("interative", "small"),
])
def test_by_class_routing(sla_class, tier):
    request = Request(id="r1", prompt="hi", sla_class=sla_class)
    assert make_tier_policy("by-class").choose_tier(request, {}) == tier

@pytest.mark.parametrize("sla_class, outstanding, tier", [
    ("standard", 99, "small"),
    ("standard", 100, "large"),
    ("interactive", 100, "small"),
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

@pytest.mark.parametrize("sla_class, outstanding, tier", [
    ("standard", 99, "small"),
    ("standard", 100, None),
    ("interactive", 100, "small"),
    ("batch", 100, "large"),
])
def test_shed_standard(sla_class, outstanding, tier):
    request = Request(id="r1", prompt="hi", sla_class=sla_class)
    states = {
        "small": [
            ReplicaState(
                replica=Replica(tier="small", url="http://test"),
                outstanding=outstanding,
            )
        ]
    }
    assert make_tier_policy("shed-standard").choose_tier(request, states) == tier