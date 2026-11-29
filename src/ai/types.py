"""Type definitions for Jev-style decision engine."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel


class DecisionType(StrEnum):
    """Types of decisions the Jev engine can return."""

    CHOICE = "choice"
    BOOL = "bool"
    SCORE = "score"
    ENUM = "enum"


class Decision(BaseModel):
    """Standardized decision output from Jev engine."""

    type: str  # "decision_choice", "decision_bool", etc.
    context: str
    confidence: float  # 0.0 to 1.0 calibrated score
    calibrated: bool = True
    model_backend: str = "unknown"
    explanation: str | None = None
    # Per-type result fields (exactly one is set, depending on `type`)
    choice: str | None = None
    decision: bool | None = None
    score: float | None = None
    value: str | None = None
    # Metadata
    options: list[str] | None = None
    latency_ms: float | None = None


class DecisionResponse(BaseModel):
    """Response wrapper for decisions."""

    success: bool
    decision: Decision | None = None
    error: str | None = None
    alternatives: list[str] = []


class ModelBackend(StrEnum):
    """Available model backends."""

    AUTO = "auto"
    ONNX = "onnx"
    CACTUS_MLX = "cactus_mlx"
    CACTUS_COMPUTE = "cactus_compute"
    HEURISTIC = "heuristic"


@dataclass
class DecisionRequest:
    """Request to make a decision."""

    decision_type: DecisionType
    context: str
    options: list[str] | None = None
    model_backend: ModelBackend = ModelBackend.AUTO
    temperature: float = 0.7  # For online models
    top_k: int = 1  # For deterministic selection

    def to_dict(self) -> dict[str, Any]:
        return {
            "decision_type": self.decision_type.value,
            "context": self.context,
            "options": self.options,
            "model_backend": self.model_backend.value,
            "temperature": self.temperature,
            "top_k": self.top_k,
        }


@dataclass
class CalibrationRecord:
    """Record for calibrating confidence scores."""

    context: str
    model_output: float  # Raw model confidence
    actual: bool  # Whether prediction was correct
    timestamp: float


# Calibration thresholds
CONFIDENCE_THRESHOLDS = {
    "high": 0.80,
    "medium": 0.60,
    "low": 0.0,
}


def get_confidence_label(confidence: float) -> Literal["high", "medium", "low"]:
    """Get human-readable confidence label."""
    if confidence >= CONFIDENCE_THRESHOLDS["high"]:
        return "high"
    elif confidence >= CONFIDENCE_THRESHOLDS["medium"]:
        return "medium"
    return "low"
