"""AI module for training and predicting signal outcomes."""

from ai.features import FEATURE_NAMES, FeatureVector, features_from_record, features_from_signal
from ai.model import PredictionResult, SignalPredictor
from ai.trainer import ModelTrainer, TrainingResult

__all__ = [
    "FEATURE_NAMES",
    "FeatureVector",
    "ModelTrainer",
    "PredictionResult",
    "SignalPredictor",
    "TrainingResult",
    "features_from_record",
    "features_from_signal",
]
