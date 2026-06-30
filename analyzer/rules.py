"""Signal classification rules based on final score."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from analyzer.scorer import SignalScore


class SignalAction(StrEnum):
    """Action category assigned to a scored signal."""

    IGNORE = "Ignore"
    WATCH = "Watch"
    POSSIBLE_ENTRY = "Possible Entry"
    STRONG_ENTRY = "Strong Entry"


@dataclass(frozen=True, slots=True)
class RuleThresholds:
    """Score boundaries used by signal classification rules."""

    watch: float = 60.0
    possible_entry: float = 75.0
    strong_entry: float = 85.0

    def validate(self) -> None:
        """Validate that thresholds are ordered from weakest to strongest."""
        if not (0 <= self.watch < self.possible_entry < self.strong_entry <= 100):
            raise ValueError("thresholds must satisfy 0 <= watch < possible_entry < strong_entry <= 100")


@dataclass(frozen=True, slots=True)
class SignalDecision:
    """Rule decision for a scored signal."""

    action: SignalAction
    score: float
    should_notify: bool
    should_track: bool
    reason: str


class SignalRules:
    """Classify scored signals into Ignore, Watch, Possible Entry, or Strong Entry."""

    def __init__(self, thresholds: RuleThresholds | None = None) -> None:
        """Create signal rules with configurable score thresholds."""
        self.thresholds = thresholds or RuleThresholds()
        self.thresholds.validate()

    def classify(self, score: float | SignalScore) -> SignalDecision:
        """Classify a numeric score or SignalScore object into an action decision."""
        value = self._extract_score(score)
        if value < self.thresholds.watch:
            return SignalDecision(
                action=SignalAction.IGNORE,
                score=value,
                should_notify=False,
                should_track=False,
                reason="Score below 60: ignore signal",
            )
        if value < self.thresholds.possible_entry:
            return SignalDecision(
                action=SignalAction.WATCH,
                score=value,
                should_notify=True,
                should_track=True,
                reason="Score 60-75: watch market conditions",
            )
        if value < self.thresholds.strong_entry:
            return SignalDecision(
                action=SignalAction.POSSIBLE_ENTRY,
                score=value,
                should_notify=True,
                should_track=True,
                reason="Score 75-85: possible entry setup",
            )
        return SignalDecision(
            action=SignalAction.STRONG_ENTRY,
            score=value,
            should_notify=True,
            should_track=True,
            reason="Score 85+: strong entry setup",
        )

    def is_actionable(self, score: float | SignalScore) -> bool:
        """Return whether score is high enough for possible or strong entry."""
        decision = self.classify(score)
        return decision.action in {SignalAction.POSSIBLE_ENTRY, SignalAction.STRONG_ENTRY}

    def should_ignore(self, score: float | SignalScore) -> bool:
        """Return whether score should be ignored."""
        return self.classify(score).action == SignalAction.IGNORE

    @staticmethod
    def _extract_score(score: float | SignalScore) -> float:
        """Normalize a raw score or SignalScore into a bounded numeric score."""
        value = score.score if isinstance(score, SignalScore) else float(score)
        if value < 0:
            return 0.0
        if value > 100:
            return 100.0
        return round(value, 2)
