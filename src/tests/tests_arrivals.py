import random
import pytest
import math

from src.loadgen.arrivals import Arrival, poisson_arrivals

def test_generate_arrivals():
    rng = random.Random(42)
    arrivals = poisson_arrivals(
        rate = 10, duration_s=10,
        class_mix = {
            "interactive": 0.3,
            "standard": 0.5,
            "batch": 0.2
        },
        rng = rng
    )
    assert len(arrivals) > 0

def test_arrival_timestamps():
    arrivals = poisson_arrivals(
        10, 10,
        {"interactive": 0.3, "standard": 0.7},
        random.Random(42)
    )

    timestamps = [a.offset_s for a in arrivals]

    assert all(0 < t < 10 for t in timestamps)
    assert timestamps == sorted(timestamps)

def test_unique_request_ids():
    arrivals = poisson_arrivals(
        10, 10,
        {"interactive": 0.3, "standard": 0.7},
        random.Random(42)
    )

    ids = [a.request_id for a in arrivals]

    assert len(ids) == len(set(ids))

def test_valid_sla_classes():
    class_mix = {
        "interactive": 0.3,
        "standard": 0.5,
        "batch": 0.2
    }

    arrivals = poisson_arrivals(
        10, 10, class_mix, random.Random(42)
    )

    valid_classes = set(class_mix.keys())

    assert all(a.sla_class in valid_classes for a in arrivals)

def test_reproducibility():
    class_mix = {
        "interactive": 0.3,
        "standard": 0.7
    }

    arrivals1 = poisson_arrivals(
        10, 10, class_mix, random.Random(42)
    )

    arrivals2 = poisson_arrivals(
        10, 10, class_mix, random.Random(42)
    )

    assert arrivals1 == arrivals2
@pytest.mark.parametrize("rate, duration", [
    (0, 10),
    (-5, 10),
    (10, 0),
    (10, -5),
])
def invalid_parameter(rate, duration, expected):
    rng = random.Random(42)
    class_mix = {
        "interactive": 0.3,
        "standard": 0.5,
        "batch": 0.2
    }
    with pytest.raises(ValueError):
        poisson_arrivals(rate, duration, class_mix, rng)