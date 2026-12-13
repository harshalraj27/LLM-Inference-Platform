import random
import pytest
import math

from src.loadgen.arrivals import Arrival, poisson_arrivals, bursty_arrivals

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
@pytest.mark.parametrize("rate, duration, class_mix", [
    (0, 10, {"interactive": 0.3, "standard": 0.7}),
    (-5, 10, {"interactive": 0.3, "standard": 0.7}),
    (10, 0, {"interactive": 0.3, "standard": 0.7}),
    (10, -5, {"interactive": 0.3, "standard": 0.7}),
    (10, 10, None),
    (10, 10, {"interactive": 1.0, "standard": -0.1}),
    (10, 10, {"interactive": 1.2, "standard": 0.3}),
    (10, 10, {"interactive": float("nan"), "standard": float("nan")}),
])
def test_invalid_parameter(rate, duration, class_mix):
    rng = random.Random(42)
    with pytest.raises(ValueError):
        poisson_arrivals(rate, duration, class_mix, rng)


def test_poisson_average_arrivals():
    rate = 10
    duration = 10
    simulations = 500
    total_arrivals = 0
    for seed in range(simulations):
        rng = random.Random(seed)
        arrivals = poisson_arrivals(
            rate,
            duration,
            {"interactive": 1.0},
            rng
        )
        total_arrivals += len(arrivals)
    tolerance = 10
    observed_mean = total_arrivals / simulations
    expected_mean = rate * duration

    assert abs(observed_mean - expected_mean) < tolerance

def test_sla_class_distribution():
    class_mix = {
        "interactive": 0.3,
        "standard": 0.5,
        "batch": 0.2
    }
    arrivals = poisson_arrivals(
        rate=1000,
        duration_s=10,
        class_mix=class_mix,
        rng=random.Random(42)
    )
    total = len(arrivals)
    assert total > 0
    count = {
        class_id: sum(a.sla_class == class_id for a in arrivals)
        for class_id in class_mix
    }

    for class_id, probability in class_mix.items():
        observed_ratio = count[class_id] / total
        assert math.isclose(
            observed_ratio,
            probability,
            abs_tol=0.02
        )

def test_bursty_distribution():
    class_mix = {
        "interactive": 0.3,
        "standard": 0.5,
        "batch": 0.2
    }
    rng = random.Random(42)
    arrivals = bursty_arrivals(30, class_mix, rng)
    ids = [a.request_id for a in arrivals]
    timestamps = [a.offset_s for a in arrivals]
    assert len(ids) == len(set(ids))
    assert timestamps == sorted(timestamps)
    assert all(0 < t < 30 for t in timestamps)

def test_bursty_reproducibility():
    class_mix = {"interactive": 0.3, "standard": 0.7}

    arrivals1 = bursty_arrivals(30, class_mix, random.Random(42))
    arrivals2 = bursty_arrivals(30, class_mix, random.Random(42))

    assert arrivals1 == arrivals2

def test_bursty_valid_classes():
    class_mix = {"interactive": 0.3, "standard": 0.5, "batch": 0.2}

    arrivals = bursty_arrivals(30, class_mix, random.Random(42))

    valid_classes = set(class_mix.keys())

    assert all(a.sla_class in valid_classes for a in arrivals)

@pytest.mark.parametrize("duration, class_mix", [
    (0, {"interactive": 1.0}),
    (-5, {"interactive": 1.0}),
    (float("nan"), {"interactive": 1.0}),
    (30, None),
    (30, {"interactive": -0.1, "standard": 1.1}),
    (30, {"interactive": float("nan"), "standard": float("nan")}),
    (30, {"interactive": 0.3, "standard": 0.3}),
])
def test_bursty_invalid_parameters(duration, class_mix):
    with pytest.raises(ValueError):
        bursty_arrivals(duration, class_mix, random.Random(42))