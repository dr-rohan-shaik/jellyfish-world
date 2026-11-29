"""Jellyfish World Python SDK.

Simple typed decisions for your code:

    from jellyfish import decide, DecisionType

    # Choice decision
    result = decide(DecisionType.CHOICE, "What should I eat?", ["pizza", "salad", "sushi"])
    print(result.choice)  # "salad"
    print(result.confidence)  # 0.72

    # Boolean decision
    result = decide(DecisionType.BOOL, "Should I refactor this?")
    print(result.decision)  # True/False

    # Score decision
    result = decide(DecisionType.SCORE, "How confident am I?")
    print(result.score)  # 0.85

    # Enum decision
    result = decide(DecisionType.ENUM, "Pick a priority", options=["low", "medium", "high", "critical"])
    print(result.value)  # "high"

All decisions run locally with calibrated confidence. No API keys required.
"""

from __future__ import annotations

from src.ai.decision_engine import decide_offline as decide
from src.ai.types import Decision, DecisionType, ModelBackend

__version__ = "0.1.0"

__all__ = [
    "decide",
    "DecisionType",
    "Decision",
    "ModelBackend",
]
