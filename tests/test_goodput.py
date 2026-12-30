import pytest
from common.goodput import SLATarget, RequestResult, meets_sla, goodput

T = {"interactive": SLATarget(500, 50), "batch": SLATarget(e2e_ms=60000)}


def test_meets_both_targets():
    assert meets_sla(RequestResult("interactive", True, 400, 40), T["interactive"])

def test_ttft_violation():
    assert not meets_sla(RequestResult("interactive", True, 600, 40), T["interactive"])

def test_itl_violation():
    assert not meets_sla(RequestResult("interactive", True, 400, 80), T["interactive"])

def test_batch_ignores_itl():
    assert meets_sla(RequestResult("batch", True, 900, 700, 3000), T["batch"])

def test_batch_over_deadline():
    assert not meets_sla(RequestResult("batch", True, 900, 20, 61000), T["batch"])

def test_failed_request_never_counts():
    assert not meets_sla(RequestResult("interactive", False, None, None), T["interactive"])

def test_single_token_response_has_no_itl():
    assert meets_sla(RequestResult("interactive", True, 300, None), T["interactive"])

def test_goodput_counts_only_compliant():
    rs = [RequestResult("interactive", True, 400, 40),
          RequestResult("interactive", True, 900, 40),
          RequestResult("batch", True, 5000, 100, 8000)]
    assert goodput(rs, T, duration_s=2.0) == 1.0

def test_goodput_rejects_bad_duration():
    with pytest.raises(ValueError):
        goodput([], T, 0)
