import random
import pytest
import math

from loadgen.arrivals import Arrival, poisson_arrivals, bursty_arrivals, _generate_modes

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
    tolerance = 1.8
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

    arrivals, _ = bursty_arrivals(
        30, class_mix, 0.3, 0.2,
        (2, 10), (20, 50), 1,
        random.Random(42)
    )

    ids = [a.request_id for a in arrivals]
    timestamps = [a.offset_s for a in arrivals]

    assert len(ids) == len(set(ids))
    assert timestamps == sorted(timestamps)
    assert all(0 < t < 30 for t in timestamps)

def test_bursty_reproducibility():
    class_mix = {"interactive": 0.3, "standard": 0.7}

    arrivals1, _ = bursty_arrivals(
        30, class_mix, 0.3, 0.2,
        (2, 10), (20, 50), 1,
        random.Random(42)
    )

    arrivals2, _ = bursty_arrivals(
        30, class_mix, 0.3, 0.2,
        (2, 10), (20, 50), 1,
        random.Random(42)
    )

    assert arrivals1 == arrivals2

def test_bursty_valid_classes():
    class_mix = {
        "interactive": 0.3,
        "standard": 0.5,
        "batch": 0.2
    }

    arrivals, _ = bursty_arrivals(
        30, class_mix, 0.3, 0.2,
        (2, 10), (20, 50), 1,
        random.Random(42)
    )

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
        bursty_arrivals(
            duration, class_mix, 0.3, 0.2,
            (2, 10), (20, 50), 1,
            random.Random(42)
        )

def test_burst_stationary_fraction():
    alpha = 0.1
    beta = 0.2
    num_segments = 50000

    modes = _generate_modes(
        num_segments,
        alpha,
        beta,
        random.Random(42)
    )

    observed_fraction = modes.count("burst") / num_segments
    expected_fraction = alpha / (alpha + beta)

    assert math.isclose(
        observed_fraction,
        expected_fraction,
        abs_tol=0.01
    )

def test_average_burst_duration():
    alpha = 0.1
    beta = 0.2
    num_segments = 100000

    modes = _generate_modes(
        num_segments,
        alpha,
        beta,
        random.Random(42)
    )

    burst_lengths = []
    current_length = 0

    for mode in modes:
        if mode == "burst":
            current_length += 1
        else:
            if current_length > 0:
                burst_lengths.append(current_length)
                current_length = 0

    observed_mean = sum(burst_lengths) / len(burst_lengths)
    expected_mean = 1 / beta

    assert math.isclose(
        observed_mean,
        expected_mean,
        abs_tol=0.25
    )

def test_markov_reproducibility():
    alpha = 0.1
    beta = 0.2
    num_segments = 1000

    modes1 = _generate_modes(
        num_segments,
        alpha,
        beta,
        random.Random(42)
    )

    modes2 = _generate_modes(
        num_segments,
        alpha,
        beta,
        random.Random(42)
    )

    assert modes1 == modes2

def test_burst_ends_after_one_segment():
    modes = _generate_modes(
        1000,
        0.1,
        1.0,
        random.Random(42)
    )

    for i in range(1, len(modes)):
        if modes[i - 1] == "burst":
            assert modes[i] == "normal"

def test_normal_always_transitions_to_burst():
    modes = _generate_modes(
        1000,
        1.0,
        0.2,
        random.Random(42)
    )

    for i in range(1, len(modes)):
        if modes[i - 1] == "normal":
            assert modes[i] == "burst"

@pytest.mark.parametrize("duration, segment", [
    (2.1, 0.3),
    (4.2, 0.15),
    (4.2, 0.6),
    (10, 1),
    (10, 3),
])
def test_bursty_segment_float_edges(duration, segment):
    arrivals, _ = bursty_arrivals(
        duration, {"interactive": 1.0}, 0.3, 0.2,
        (2, 10), (20, 50), segment,
        random.Random(42)
    )
    assert all(0 < a.offset_s <= duration for a in arrivals)


def _index_of_dispersion(arrivals, duration_s, bin_s=1.0):
    num_bins = int(duration_s / bin_s)
    counts = [0] * num_bins
    for a in arrivals:
        counts[min(int(a.offset_s / bin_s), num_bins - 1)] += 1
    mean = sum(counts) / num_bins
    var = sum((c - mean) ** 2 for c in counts) / (num_bins - 1)
    return var / mean


def test_poisson_is_not_overdispersed():
    arrivals = poisson_arrivals(10, 600, {"interactive": 1.0}, random.Random(42))
    assert 0.8 < _index_of_dispersion(arrivals, 600) < 1.2


def test_bursty_is_overdispersed():
    arrivals, _ = bursty_arrivals(
        600, {"interactive": 1.0}, 0.1, 0.2,
        (2, 10), (20, 50), 1,
        random.Random(42)
    )
    assert _index_of_dispersion(arrivals, 600) > 3