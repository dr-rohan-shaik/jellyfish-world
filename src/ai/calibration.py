"""Calibration system for Jev-style decision engine.

Provides temperature scaling and isotonic regression for confidence calibration.
"""

from __future__ import annotations

import pickle
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from pydantic import BaseModel

from src.ai.types import Decision


@dataclass
class CalibrationConfig:
    """Configuration for calibration."""

    enabled: bool = True
    method: str = "temperature"  # "temperature" | "isotonic" | "platt"
    temperature: float = 1.0
    min_samples: int = 50  # Minimum samples before calibrating
    save_path: str = "data/calibration.pkl"


class Calibrator(ABC):
    """Abstract base class for confidence calibrators."""

    @abstractmethod
    def calibrate(self, confidences: np.ndarray, correct: np.ndarray) -> np.ndarray:
        """Calibrate raw confidences based on correctness history.

        Args:
            confidences: Raw confidence scores from model [0, 1]
            correct: Binary array of whether decisions were correct (1) or not (0)

        Returns:
            Calibrated confidence scores
        """
        pass

    @abstractmethod
    def update(self, confidence: float, correct: bool) -> None:
        """Update calibrator with new observation."""
        pass

    @abstractmethod
    def get_params(self) -> dict[str, Any]:
        """Get calibrator parameters for serialization."""
        pass

    @classmethod
    @abstractmethod
    def from_params(cls, params: dict[str, Any]) -> Calibrator:
        """Create calibrator from serialized parameters."""
        pass


class TemperatureScaling(Calibrator):
    """Temperature scaling calibrator.

    Applies T > 1 to soften overconfident predictions, T < 1 to sharpen.
    Learns optimal T from validation data.
    """

    def __init__(self, temperature: float = 1.0, min_samples: int = 50):
        self.temperature = max(0.01, temperature)
        self.min_samples = min_samples
        self._confidences: list[float] = []
        self._correct: list[bool] = []

    def calibrate(self, confidences: np.ndarray, correct: np.ndarray) -> np.ndarray:
        """Apply temperature scaling to confidences."""
        if len(confidences) < self.min_samples:
            return confidences

        # Learn optimal temperature using gradient descent on NLL
        # For binary: minimize -sum(y * log(p) + (1-y) * log(1-p))
        # where p = sigmoid(logits / T)
        logits = np.log(confidences / (1 - confidences + 1e-8) + 1e-8)

        T = 1.0
        lr = 0.01
        for _ in range(100):
            scaled = 1 / (1 + np.exp(-logits / T))
            # Gradient of NLL wrt T
            grad = np.sum((scaled - correct) * (-logits / T**2) * scaled * (1 - scaled))
            T -= lr * grad
            T = max(0.01, min(10.0, T))

        self.temperature = T
        return 1 / (1 + np.exp(-logits / T))

    def update(self, confidence: float, correct: bool) -> None:
        """Store observation for later recalibration."""
        self._confidences.append(confidence)
        self._correct.append(correct)

        # Recalibrate periodically
        if len(self._confidences) >= self.min_samples and len(self._confidences) % 10 == 0:
            self._recalibrate()

    def _recalibrate(self) -> None:
        """Recalibrate temperature from stored observations."""
        if len(self._confidences) < self.min_samples:
            return

        conf_array = np.array(self._confidences)
        correct_array = np.array(self._correct, dtype=float)

        logits = np.log(conf_array / (1 - conf_array + 1e-8) + 1e-8)

        T = 1.0
        lr = 0.01
        for _ in range(100):
            scaled = 1 / (1 + np.exp(-logits / T))
            grad = np.sum((scaled - correct_array) * (-logits / T**2) * scaled * (1 - scaled))
            T -= lr * grad
            T = max(0.01, min(10.0, T))

        self.temperature = T

    def get_params(self) -> dict[str, Any]:
        return {
            "type": "temperature",
            "temperature": self.temperature,
            "min_samples": self.min_samples,
        }

    @classmethod
    def from_params(cls, params: dict[str, Any]) -> TemperatureScaling:
        return cls(
            temperature=params.get("temperature", 1.0),
            min_samples=params.get("min_samples", 50),
        )


class IsotonicRegression(Calibrator):
    """Isotonic regression calibrator (non-parametric, monotonic).

    More flexible than temperature scaling but requires more data.
    """

    def __init__(self, min_samples: int = 100):
        self.min_samples = min_samples
        self._confidences: list[float] = []
        self._correct: list[bool] = []
        self._bins: (
            tuple[np.ndarray, np.ndarray] | tuple[np.ndarray, np.ndarray, np.ndarray] | None
        ) = None

    def calibrate(self, confidences: np.ndarray, correct: np.ndarray) -> np.ndarray:
        """Fit isotonic regression and calibrate."""
        if len(confidences) < self.min_samples:
            return confidences

        # Use sklearn's isotonic regression if available
        try:
            from sklearn.isotonic import IsotonicRegression as SklearnIR  # type: ignore[import-untyped]

            ir = SklearnIR(out_of_bounds="clip")
            ir.fit(confidences, correct)
            self._bins = (ir.X_min_, ir.X_max_, ir.f_)  # type: ignore[assignment]
            return ir.transform(confidences)  # type: ignore[no-any-return]
        except ImportError:
            # Fallback: simple binning
            return self._bin_calibrate(confidences, correct)  # type: ignore[no-any-return]

    def _bin_calibrate(self, confidences: np.ndarray, correct: np.ndarray) -> np.ndarray:
        """Simple binning-based calibration as fallback."""
        n_bins = min(10, len(confidences) // 5)
        bins = np.linspace(0, 1, n_bins + 1)
        calibrated: np.ndarray = np.zeros_like(confidences)

        for i in range(n_bins):
            mask = (confidences >= bins[i]) & (confidences < bins[i + 1])
            if i == n_bins - 1:
                mask = mask | (confidences == 1.0)
            if np.any(mask):
                bin_correct = correct[mask].mean()
                calibrated[mask] = bin_correct

        self._bins = (bins, calibrated)
        return calibrated

    def update(self, confidence: float, correct: bool) -> None:
        self._confidences.append(confidence)
        self._correct.append(correct)

        if len(self._confidences) >= self.min_samples and len(self._confidences) % 20 == 0:
            self._recalibrate()

    def _recalibrate(self) -> None:
        if len(self._confidences) < self.min_samples:
            return
        self.calibrate(np.array(self._confidences), np.array(self._correct, dtype=float))

    def get_params(self) -> dict[str, Any]:
        return {
            "type": "isotonic",
            "min_samples": self.min_samples,
            "bins": self._bins[0].tolist() if self._bins is not None else None,
            "values": self._bins[1].tolist() if self._bins is not None else None,
        }

    @classmethod
    def from_params(cls, params: dict[str, Any]) -> IsotonicRegression:
        cal = cls(min_samples=params.get("min_samples", 100))
        if params.get("bins") is not None:
            cal._bins = (np.array(params["bins"]), np.array(params["values"]))
        return cal


class PlattScaling(Calibrator):
    """Platt scaling calibrator (logistic regression on confidence).

    Models P(y=1|f) = 1 / (1 + exp(A*f + B))
    """

    def __init__(self, min_samples: int = 50):
        self.min_samples = min_samples
        self.A = 0.0
        self.B = 0.0
        self._confidences: list[float] = []
        self._correct: list[bool] = []

    def calibrate(self, confidences: np.ndarray, correct: np.ndarray) -> np.ndarray:
        if len(confidences) < self.min_samples:
            return confidences

        # Fit logistic regression: log(p/(1-p)) = A*f + B
        # Use simple gradient descent
        logits = np.log(confidences / (1 - confidences + 1e-8) + 1e-8)

        A, B = 1.0, 0.0
        lr = 0.01
        for _ in range(100):
            p = 1 / (1 + np.exp(-(A * logits + B)))
            dA = np.sum((p - correct) * logits)
            dB = np.sum(p - correct)
            A -= lr * dA
            B -= lr * dB

        self.A, self.B = A, B
        return 1 / (1 + np.exp(-(A * logits + B)))

    def update(self, confidence: float, correct: bool) -> None:
        self._confidences.append(confidence)
        self._correct.append(correct)

        if len(self._confidences) >= self.min_samples and len(self._confidences) % 10 == 0:
            self._recalibrate()

    def _recalibrate(self) -> None:
        if len(self._confidences) < self.min_samples:
            return
        self.calibrate(np.array(self._confidences), np.array(self._correct, dtype=float))

    def get_params(self) -> dict[str, Any]:
        return {
            "type": "platt",
            "A": self.A,
            "B": self.B,
            "min_samples": self.min_samples,
        }

    @classmethod
    def from_params(cls, params: dict[str, Any]) -> PlattScaling:
        cal = cls(min_samples=params.get("min_samples", 50))
        cal.A = params.get("A", 0.0)
        cal.B = params.get("B", 0.0)
        return cal


class CalibrationRecord(BaseModel):
    """Record for calibrating confidence scores."""

    context: str
    model_output: float  # Raw model confidence
    actual: bool  # Whether prediction was correct
    timestamp: float
    decision_type: str = ""
    confidence: float = 0.0
    predicted: dict[str, Any] | None = None


class CalibrationManager:
    """Manages calibration for decision engine."""

    def __init__(self, config: CalibrationConfig | None = None):
        self.config = config or CalibrationConfig()
        self._calibrator: Calibrator | None = None
        self._records: list[CalibrationRecord] = []
        self._load()

    def _create_calibrator(self) -> Calibrator:
        """Create calibrator based on config."""
        if self.config.method == "temperature":
            return TemperatureScaling(
                temperature=self.config.temperature,
                min_samples=self.config.min_samples,
            )
        elif self.config.method == "isotonic":
            return IsotonicRegression(min_samples=self.config.min_samples)
        elif self.config.method == "platt":
            return PlattScaling(min_samples=self.config.min_samples)
        else:
            return TemperatureScaling()

    def _load(self) -> None:
        """Load calibration state from disk."""
        path = Path(self.config.save_path)
        if path.exists():
            try:
                with open(path, "rb") as f:
                    data = pickle.load(f)
                cal_type = data.get("type", "temperature")
                if cal_type == "temperature":
                    self._calibrator = TemperatureScaling.from_params(data)
                elif cal_type == "isotonic":
                    self._calibrator = IsotonicRegression.from_params(data)
                elif cal_type == "platt":
                    self._calibrator = PlattScaling.from_params(data)
                self._records = data.get("records", [])
            except Exception:
                self._calibrator = self._create_calibrator()
        else:
            self._calibrator = self._create_calibrator()

    def save(self) -> None:
        """Save calibration state to disk."""
        path = Path(self.config.save_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "type": self.config.method,
            "records": [r.model_dump() for r in self._records[-1000:]],  # Keep last 1000
        }
        if self._calibrator:
            data.update(self._calibrator.get_params())
        with open(path, "wb") as f:
            pickle.dump(data, f)

    def record_decision(self, decision: Decision, was_correct: bool) -> None:
        """Record a decision outcome for calibration."""
        record = CalibrationRecord(
            context=decision.context,
            model_output=decision.confidence,
            actual=was_correct,
            timestamp=0.0,  # Not used in current logic
            decision_type=decision.type.replace("decision_", ""),
            confidence=decision.confidence,
            predicted=decision.model_dump(),
        )
        self._records.append(record)

        if self._calibrator and self.config.enabled:
            self._calibrator.update(decision.confidence, was_correct)

    def get_calibrated_confidence(self, confidence: float) -> float:
        """Get calibrated confidence for a single prediction."""
        if not self.config.enabled or self._calibrator is None:
            return confidence

        calibrated = self._calibrator.calibrate(np.array([confidence]), np.array([1.0]))
        return float(calibrated[0])

    def get_calibration_stats(self) -> dict[str, Any]:
        """Get calibration statistics."""
        if not self._records:
            return {"total": 0, "accuracy": 0.0, "ece": 0.0}

        confidences = np.array([r.confidence for r in self._records])
        correct = np.array([r.actual for r in self._records], dtype=float)

        # Expected Calibration Error (ECE)
        n_bins = 10
        bins = np.linspace(0, 1, n_bins + 1)
        ece = 0.0
        for i in range(n_bins):
            mask = (confidences >= bins[i]) & (confidences < bins[i + 1])
            if i == n_bins - 1:
                mask = mask | (confidences == 1.0)
            if np.any(mask):
                bin_conf = confidences[mask].mean()
                bin_acc = correct[mask].mean()
                ece += len(confidences[mask]) / len(confidences) * abs(bin_conf - bin_acc)

        return {
            "total": len(self._records),
            "accuracy": float(correct.mean()),
            "ece": float(ece),
            "method": self.config.method,
            "temperature": getattr(self._calibrator, "temperature", None)
            if self._calibrator
            else None,
        }


# Global calibration manager instance
_calibration_manager: CalibrationManager | None = None


def get_calibration_manager(config: CalibrationConfig | None = None) -> CalibrationManager:
    """Get or create the global calibration manager."""
    global _calibration_manager
    if _calibration_manager is None:
        _calibration_manager = CalibrationManager(config)
    return _calibration_manager


def reset_calibration_manager() -> None:
    """Reset the global calibration manager (for testing)."""
    global _calibration_manager
    _calibration_manager = None
