"""Tests for signal classification rules."""

from __future__ import annotations

from analyzer import RuleThresholds, SignalAction, SignalDecision, SignalRules, SignalScore
from twap_detector import TwapDirection


def test_signal_rules_classify_boundaries() -> None:
    """Rules classify every score boundary exactly once."""
    rules = SignalRules()

    assert rules.classify(59.99).action == SignalAction.IGNORE
    assert rules.classify(60.0).action == SignalAction.WATCH
    assert rules.classify(74.99).action == SignalAction.WATCH
    assert rules.classify(75.0).action == SignalAction.POSSIBLE_ENTRY
    assert rules.classify(84.99).action == SignalAction.POSSIBLE_ENTRY
    assert rules.classify(85.0).action == SignalAction.STRONG_ENTRY


def test_signal_rules_flags_notification_and_tracking() -> None:
    """Ignored signals stay quiet, while all watched signals are tracked."""
    ignore = SignalRules().classify(20.0)
    watch = SignalRules().classify(70.0)

    assert isinstance(ignore, SignalDecision)
    assert ignore.should_notify is False
    assert ignore.should_track is False
    assert watch.should_notify is True
    assert watch.should_track is True


def test_signal_rules_accept_signal_score_objects() -> None:
    """Rules accept the SignalScore object produced by the scorer."""
    signal_score = SignalScore(
        coin="BTC",
        direction=TwapDirection.LONG,
        score=88.5,
        raw_score=88.5,
    )

    decision = SignalRules().classify(signal_score)

    assert decision.action == SignalAction.STRONG_ENTRY
    assert SignalRules().is_actionable(signal_score) is True
    assert SignalRules().should_ignore(signal_score) is False


def test_signal_rules_validate_custom_thresholds() -> None:
    """Custom thresholds must be ordered."""
    try:
        SignalRules(RuleThresholds(watch=80.0, possible_entry=70.0, strong_entry=90.0))
    except ValueError as exc:
        assert "thresholds" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_signal_rules_clamp_out_of_range_scores() -> None:
    """Rules clamp numeric scores into the 0-100 range."""
    rules = SignalRules()

    assert rules.classify(-10.0).score == 0.0
    assert rules.classify(150.0).score == 100.0
    assert rules.classify(150.0).action == SignalAction.STRONG_ENTRY
