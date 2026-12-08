from __future__ import annotations

import pytest

from engine.app.core.retry import RetryPolicy


def test_should_retry_respects_max_retries() -> None:
    policy = RetryPolicy(max_retries=2, backoff_seconds=1, backoff_factor=2)
    assert policy.should_retry(1) is True   # first attempt failed -> can retry
    assert policy.should_retry(2) is True   # second attempt failed -> can retry
    assert policy.should_retry(3) is False  # third attempt failed -> no more retries


def test_no_retries_means_fail_immediately() -> None:
    policy = RetryPolicy(max_retries=0)
    assert policy.should_retry(1) is False


def test_backoff_grows_exponentially_and_caps() -> None:
    policy = RetryPolicy(max_retries=5, backoff_seconds=1, backoff_factor=2, max_backoff_seconds=5)
    assert policy.next_delay_seconds(1) == 1.0
    assert policy.next_delay_seconds(2) == 2.0
    assert policy.next_delay_seconds(3) == 4.0
    assert policy.next_delay_seconds(4) == 5.0  # capped


def test_retry_policy_validates_input() -> None:
    with pytest.raises(ValueError):
        RetryPolicy(max_retries=-1)
    with pytest.raises(ValueError):
        RetryPolicy(backoff_factor=0.5)
