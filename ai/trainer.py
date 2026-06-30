"""Training pipeline for the AI signal prediction model."""

from __future__ import annotations

import pickle
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ai.features import FEATURE_NAMES, features_from_record, is_completed_record, success_label
from config.settings import settings
if TYPE_CHECKING:
    from database.models import SignalRecord
    from database.repository import SignalRepository
else:
    SignalRecord = Any
    SignalRepository = Any


@dataclass(frozen=True, slots=True)
class TrainingResult:
    """Summary of a model training run."""

    trained: bool
    model_path: Path
    sample_count: int
    model_type: str
    metrics: dict[str, float]
    reason: str


class ModelTrainer:
    """Train and persist AI models after enough historical signals exist."""

    def __init__(
        self,
        *,
        min_samples: int | None = None,
        model_path: Path | str | None = None,
    ) -> None:
        """Create a model trainer with configurable sample threshold and path."""
        self.min_samples = min_samples or settings.min_signals_for_training
        self.model_path = Path(model_path or settings.model_path)

    async def train_from_repository(self, repository: SignalRepository) -> TrainingResult:
        """Load completed signals from the repository and train when enough exist."""
        records = await repository.list_recent(limit=100_000)
        return self.train(records)

    def train(self, records: list[SignalRecord]) -> TrainingResult:
        """Train a model from historical signal records and save the artifact."""
        completed = [record for record in records if is_completed_record(record)]
        if len(completed) < self.min_samples:
            return TrainingResult(
                trained=False,
                model_path=self.model_path,
                sample_count=len(completed),
                model_type="none",
                metrics={},
                reason=f"Need at least {self.min_samples} completed signals, got {len(completed)}",
            )

        artifact = self._train_artifact(completed)
        self.model_path.parent.mkdir(parents=True, exist_ok=True)
        with self.model_path.open("wb") as file:
            pickle.dump(artifact, file)
        return TrainingResult(
            trained=True,
            model_path=self.model_path,
            sample_count=len(completed),
            model_type=str(artifact["model_type"]),
            metrics=dict(artifact.get("metrics", {})),
            reason="Model trained successfully",
        )

    def _train_artifact(self, records: list[SignalRecord]) -> dict[str, Any]:
        """Train sklearn models when available, otherwise train a baseline artifact."""
        try:
            return self._train_sklearn(records)
        except ImportError:
            return self._train_baseline(records)

    def _train_sklearn(self, records: list[SignalRecord]) -> dict[str, Any]:
        """Train scikit-learn classifiers and regressors."""
        from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
        from sklearn.metrics import accuracy_score, mean_absolute_error
        from sklearn.model_selection import train_test_split

        x = [list(features_from_record(record).values) for record in records]
        y_success = [success_label(record) for record in records]
        y_profit = [float(record.profit or 0.0) for record in records]
        y_risk = [abs(float(record.max_drawdown or 0.0)) for record in records]

        stratify = y_success if len(set(y_success)) > 1 else None
        split = train_test_split(
            x, y_success, y_profit, y_risk, test_size=0.2, random_state=42, stratify=stratify
        )
        x_train, x_test, success_train, success_test, profit_train, profit_test, risk_train, risk_test = split

        success_model = RandomForestClassifier(n_estimators=150, random_state=42, class_weight="balanced")
        profit_model = RandomForestRegressor(n_estimators=150, random_state=42)
        risk_model = RandomForestRegressor(n_estimators=150, random_state=42)

        success_model.fit(x_train, success_train)
        profit_model.fit(x_train, profit_train)
        risk_model.fit(x_train, risk_train)

        metrics = {
            "success_accuracy": float(accuracy_score(success_test, success_model.predict(x_test))),
            "profit_mae": float(mean_absolute_error(profit_test, profit_model.predict(x_test))),
            "risk_mae": float(mean_absolute_error(risk_test, risk_model.predict(x_test))),
        }
        return {
            "model_type": "sklearn",
            "feature_names": FEATURE_NAMES,
            "success_model": success_model,
            "profit_model": profit_model,
            "risk_model": risk_model,
            "metrics": metrics,
            "sample_count": len(records),
        }

    def _train_baseline(self, records: list[SignalRecord]) -> dict[str, Any]:
        """Train a lightweight statistical baseline when scikit-learn is unavailable."""
        profits = [float(record.profit or 0.0) for record in records]
        drawdowns = [abs(float(record.max_drawdown or 0.0)) for record in records]
        successes = [success_label(record) for record in records]
        success_rate = sum(successes) / len(successes)
        avg_profit = sum(profits) / len(profits)
        avg_drawdown = sum(drawdowns) / len(drawdowns)
        return {
            "model_type": "baseline",
            "feature_names": FEATURE_NAMES,
            "success_rate": success_rate,
            "avg_profit": avg_profit,
            "avg_drawdown": avg_drawdown,
            "metrics": {
                "success_rate": success_rate,
                "avg_profit": avg_profit,
                "avg_drawdown": avg_drawdown,
            },
            "sample_count": len(records),
        }
