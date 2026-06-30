"""AI model inference for trading signal prediction."""

from __future__ import annotations

import pickle
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ai.features import FeatureVector, features_from_signal
from config.settings import settings
from indicators.realtime import IndicatorSnapshot
from twap_detector import TwapSignal


@dataclass(frozen=True, slots=True)
class PredictionResult:
    """AI prediction result with a human-readable explanation."""

    success_probability: float
    expected_profit: float
    risk: float
    explanation: str
    top_factors: tuple[str, ...]


class SignalPredictor:
    """Load a trained model artifact and predict signal outcome metrics."""

    def __init__(self, model_path: Path | str | None = None) -> None:
        """Create a predictor and optionally point it at a model artifact."""
        self.model_path = Path(model_path or settings.model_path)
        self._artifact: dict[str, Any] | None = None

    @property
    def is_loaded(self) -> bool:
        """Return whether a model artifact is loaded in memory."""
        return self._artifact is not None

    def load(self) -> None:
        """Load the model artifact from disk."""
        if not self.model_path.exists():
            raise FileNotFoundError(f"model artifact not found: {self.model_path}")
        with self.model_path.open("rb") as file:
            self._artifact = pickle.load(file)

    def predict(
        self,
        *,
        twap: TwapSignal,
        indicators: IndicatorSnapshot,
        score: float,
        price: float | None = None,
        funding: float | None = None,
    ) -> PredictionResult:
        """Predict success probability, expected profit, risk, and explanation."""
        if self._artifact is None:
            self.load()
        assert self._artifact is not None
        features = features_from_signal(
            twap=twap, indicators=indicators, score=score, price=price, funding=funding
        )
        return self.predict_features(features)

    def predict_features(self, features: FeatureVector) -> PredictionResult:
        """Predict from a prepared feature vector."""
        if self._artifact is None:
            self.load()
        assert self._artifact is not None

        model_type = self._artifact.get("model_type", "baseline")
        if model_type == "sklearn":
            probability, expected_profit, risk = self._predict_sklearn(features)
        else:
            probability, expected_profit, risk = self._predict_baseline(features)
        top_factors = self._top_factors(features)
        explanation = self._explain(probability, expected_profit, risk, top_factors)
        return PredictionResult(
            success_probability=round(probability, 4),
            expected_profit=round(expected_profit, 6),
            risk=round(risk, 6),
            explanation=explanation,
            top_factors=top_factors,
        )

    def _predict_sklearn(self, features: FeatureVector) -> tuple[float, float, float]:
        """Run inference through scikit-learn estimators."""
        assert self._artifact is not None
        row = [list(features.values)]
        classifier = self._artifact["success_model"]
        profit_model = self._artifact["profit_model"]
        risk_model = self._artifact["risk_model"]
        if hasattr(classifier, "predict_proba"):
            probability = float(classifier.predict_proba(row)[0][1])
        else:
            probability = float(classifier.predict(row)[0])
        expected_profit = float(profit_model.predict(row)[0])
        risk = abs(float(risk_model.predict(row)[0]))
        return probability, expected_profit, risk

    def _predict_baseline(self, features: FeatureVector) -> tuple[float, float, float]:
        """Run inference through the lightweight baseline artifact."""
        assert self._artifact is not None
        feature_map = features.as_dict()
        score_component = max(0.0, min(feature_map.get("score", 0.0), 100.0)) / 100.0
        base_success = float(self._artifact.get("success_rate", 0.5))
        probability = (base_success * 0.65) + (score_component * 0.35)
        expected_profit = float(self._artifact.get("avg_profit", 0.0)) * (0.5 + score_component)
        risk = abs(float(self._artifact.get("avg_drawdown", 0.0))) * (1.25 - (score_component * 0.5))
        return max(0.0, min(probability, 1.0)), expected_profit, max(risk, 0.0)

    @staticmethod
    def _top_factors(features: FeatureVector, limit: int = 4) -> tuple[str, ...]:
        """Return the strongest non-directional features for explanation."""
        ignored = {"direction_long", "direction_short"}
        ordered = sorted(
            ((name, abs(value)) for name, value in features.as_dict().items() if name not in ignored),
            key=lambda item: item[1],
            reverse=True,
        )
        return tuple(name for name, value in ordered[:limit] if value > 0)

    @staticmethod
    def _explain(
        probability: float, expected_profit: float, risk: float, top_factors: tuple[str, ...]
    ) -> str:
        """Build a short explanation for the AI decision."""
        factors = ", ".join(top_factors) if top_factors else "no dominant numeric factors"
        return (
            f"Model estimates {probability * 100:.1f}% success probability, "
            f"expected profit {expected_profit:.4f}, risk {risk:.4f}. "
            f"Main drivers: {factors}."
        )
