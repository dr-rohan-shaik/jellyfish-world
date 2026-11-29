"""Type definitions for Jev-style decision engine."""
from enum import Enum
from dataclasses import dataclass
from typing import Optional, Literal, Any
from pydantic import BaseModel


class DecisionType(str, Enum):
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
    explanation: Optional[str] = None
    
    class Config:
        extra = "allow"  # Allow additional fields like choice, score, value


class DecisionResponse(BaseModel):
    """Response wrapper for decisions."""
    success: bool
    decision: Optional[Decision] = None
    error: Optional[str] = None
    alternatives: list[str] = []


class ModelBackend(str, Enum):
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