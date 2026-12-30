import pytest

from common.schemas import Request
from gateway.policies import make_tier_policy

@pytest.mark.parametrize("name", ["always-small", "always-large", "random", "by-class"])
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