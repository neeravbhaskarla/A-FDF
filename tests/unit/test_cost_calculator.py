"""Tests for observability/cost_calculator.py."""

from __future__ import annotations

from observability.cost_calculator import (
    WARN_THRESHOLD_USD,
    CostCalculator,
    cost_of,
    rate_for,
)
from observability.token_counter import TokenCounter


def test_cost_of_sonnet():
    # 1_000_000 input @ $3 + 1_000_000 output @ $15 = $18
    assert cost_of(
        model="claude-sonnet-4-6", input_tokens=1_000_000, output_tokens=1_000_000
    ) == 18.0


def test_unknown_model_uses_default():
    in_rate, out_rate = rate_for("nonexistent-model-9")
    assert (in_rate, out_rate) == (3.0, 15.0)


def test_calculator_reports_zero_when_no_tokens():
    calc = CostCalculator(TokenCounter())
    report = calc.report("task_x")
    assert report.usd == 0.0
    assert report.warning is None


def test_calculator_emits_warning_once_above_threshold():
    tc = TokenCounter()
    # 2M input tokens @ sonnet = $6 — over the $5 threshold.
    tc.record("task_x", input_tokens=2_000_000, output_tokens=0)
    calc = CostCalculator(tc)
    first = calc.report("task_x")
    assert first.usd >= WARN_THRESHOLD_USD
    assert first.warning is not None
    second = calc.report("task_x")
    assert second.warning is None  # warn-once semantics
