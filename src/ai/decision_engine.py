"""Decision Engine for Jellyfish World - Jev-style typed decisions.

Provides:
- decide_offline(): Typed decision API with calibrated confidence
- decide_choice(): Choice decision (backward compatible)
- is_decision_query(): Detect decision queries
- extract_options(): Extract options from text

Uses model backend with fallback chain:
1. cactus-mlx (Mac with mlx)
2. cactus-compute (pip installable)
3. ONNX runtime (local models)
4. Heuristic fallback
"""

from __future__ import annotations

import hashlib
import logging
import re
import time

from src.ai.calibration import get_calibration_manager
from src.ai.model_backend import ModelResult, get_registry
from src.ai.types import Decision, DecisionType, ModelBackend

logger = logging.getLogger("jellyfish.ai.decision_engine")


def is_decision_query(text: str) -> bool:
    """Determine if a user message is asking the jellyfish to make a decision."""
    lower = text.lower().strip()

    # Explicit decision keywords - must be clear decision requests
    explicit_triggers = [
        "decide",
        "choose",
        "pick",
        "should i",
        "which one",
        "which is better",
        "preference between",
    ]
    if any(w in lower for w in explicit_triggers):
        return True

    # If asking identity / info ("who", "what", "where", "why", "are you", "tell me")
    info_triggers = ["who are", "what are", "are you", "tell me", "explain", "how do", "why"]
    if any(it in lower for it in info_triggers):
        return False

    # Check for " vs " or " versus " - these are clear comparison requests
    if " vs " in lower or " versus " in lower:
        # But exclude common phrases like "pros vs cons" without a decision context
        words = lower.split()
        if len(words) <= 10:  # Short comparisons are likely decisions
            return True

    # Short choices like "tea or coffee" - must be very short and clear
    if " or " in lower:
        words = lower.split()
        # Only trigger for very short, clear choice requests (3-6 words typical)
        if 3 <= len(words) <= 6:
            # Exclude conversational "or" usage
            if not any(
                w in lower for w in ["maybe", "perhaps", "could", "would", "might", "think", "feel"]
            ):
                return True

    # Comma-separated options only if it looks like a list of alternatives
    # and doesn't look like a sentence fragment
    if "," in lower:
        parts = [p.strip() for p in lower.split(",") if p.strip()]
        if 2 <= len(parts) <= 4:
            # Check if each part is a simple noun phrase (not a full clause)
            all_simple = all(len(p.split()) <= 3 for p in parts)
            if all_simple and not lower.endswith("?"):
                return True

    return False


def extract_options(text: str) -> list[str]:
    """Extract candidate options from natural language text."""
    lower = text.lower()

    # Clean up trigger prefixes
    prefixes = [
        r"^decide\s+(something\s+to\s+eat\s+|between\s+|for\s+me\s+)?",
        r"^choose\s+(between\s+)?",
        r"^pick\s+(between\s+)?",
        r"^which\s+is\s+better\s+",
        r"^should\s+i\s+(have|do|pick|choose)\s+",
    ]
    cleaned = lower
    for p in prefixes:
        cleaned = re.sub(p, "", cleaned).strip()

    # Split by delimiters: " vs ", " versus ", commas, or " or "
    if " vs " in cleaned:
        raw_opts = cleaned.split(" vs ")
    elif " versus " in cleaned:
        raw_opts = cleaned.split(" versus ")
    elif "," in cleaned:
        parts = cleaned.split(",")
        raw_opts = []
        for p in parts:
            if " or " in p:
                raw_opts.extend(p.split(" or "))
            else:
                raw_opts.append(p)
    elif " or " in cleaned:
        raw_opts = cleaned.split(" or ")
    else:
        raw_opts = [cleaned]

    # Clean individual options
    options = []
    stopwords = {"and", "maybe", "a", "an", "the", "some", "between", "something", "to", "eat"}
    for opt in raw_opts:
        opt_clean = re.sub(r"[^\w\s]", "", opt).strip()
        words = [w for w in opt_clean.split() if w not in stopwords]
        final_str = " ".join(words) if words else opt_clean
        if final_str:
            options.append(final_str.capitalize())

    return options


def decide_choice(
    situation: str,
    options: list[str],
    jellyfish_name: str = "Aurelia",
    mood: str = "calm",
) -> tuple[str, float, str]:
    """Evaluate options and pick one calmly (backward compatible).

    Returns:
        (choice: str, confidence: float, explanation: str)
    """
    if not options:
        return "Stillness", 0.50, "The currents offer no clear path; wait for the tide to turn."

    if len(options) == 1:
        return (
            options[0],
            0.95,
            f"Only {options[0]} floats before us. Trust the current and proceed.",
        )

    # Deterministic scoring based on seed hash of the situation and options
    scores = []
    for opt in options:
        h = int(hashlib.sha256(f"{situation}:{opt}".encode()).hexdigest(), 16)
        score = (h % 100) + 1
        scores.append(score)

    total = sum(scores)
    probs = [s / total for s in scores]
    best_idx = max(range(len(options)), key=lambda i: probs[i])

    picked = options[best_idx]
    confidence = probs[best_idx]

    reasons = [
        f"Between these, my translucent bell drifts toward {picked} ({confidence * 100:.0f}% confidence). It carries a smoother current.",
        f"Floating quietly through the choices, {picked} shines with a clearer bioluminescent glow ({confidence * 100:.0f}% confidence).",
        f"I suggest {picked} ({confidence * 100:.0f}% confidence). It brings balance and ease to the moment.",
    ]
    h_reason = int(hashlib.sha256(f"reason:{picked}".encode()).hexdigest(), 16)
    reason = reasons[h_reason % len(reasons)]

    ponytail_note = (
        " Skip what isn't needed. Reuse what's already here. "
        "Standard lib > dependency > one line > minimum that works. "
        "Validation, error handling, security, accessibility — never cut."
    )
    return picked, confidence, reason + ponytail_note


# ─── New Jev-style API ─────────────────────────────────────────────────────────


def decide_offline(
    decision_type: str | DecisionType,
    context: str,
    options: list[str] | None = None,
    model_backend: str | ModelBackend = ModelBackend.AUTO,
    jellyfish_name: str = "Aurelia",
    mood: str = "calm",
    seed: int = 0,
) -> Decision:
    """Make a typed decision using offline model backend.

    This is the main Jev-style API - returns typed decisions with calibrated confidence.

    Args:
        decision_type: Type of decision (choice, bool, score, enum)
        context: Decision context/query
        options: Available options for choice decisions
        model_backend: Backend to use (auto selects best available)
        jellyfish_name: User's jellyfish name
        mood: Current mood (affects explanation style)
        seed: Random seed for deterministic results (default 0)

    Returns:
        Decision object with typed output and calibrated confidence
    """
    if isinstance(decision_type, str):
        decision_type = DecisionType(decision_type)

    start_time = time.time()

    # Get backend registry
    registry = get_registry(seed=seed)

    # Make decision
    model_result: ModelResult = registry.decide(
        context=context,
        options=options or [],
        decision_type=decision_type,
        backend=model_backend.value if isinstance(model_backend, ModelBackend) else model_backend,
    )

    latency_ms = (time.time() - start_time) * 1000

    # Apply calibration to raw confidence
    try:
        calibrator = get_calibration_manager()
        raw_confidence = model_result.confidence
        confidence = calibrator.get_calibrated_confidence(raw_confidence)
    except Exception:
        # Calibration is best-effort; never block a decision
        confidence = model_result.confidence

    # Build output based on decision type
    ponytail_note = (
        " Skip what isn't needed. Reuse what's already here. "
        "Standard lib > dependency > one line > minimum that works. "
        "Validation, error handling, security, accessibility — never cut."
    )

    if decision_type == DecisionType.CHOICE:
        choice = model_result.output

        explanation = _build_explanation(
            choice=choice,
            confidence=confidence,
            context=context,
            mood=mood,
            jellyfish_name=jellyfish_name,
        )

        return Decision(
            type="decision_choice",
            context=context,
            choice=choice,
            options=options or [],
            confidence=confidence,
            explanation=explanation,
            model_backend=model_result.backend,
            calibrated=confidence != raw_confidence,
            latency_ms=latency_ms,
        )

    elif decision_type == DecisionType.BOOL:
        output = model_result.output

        explanation = (
            "A calm current suggests "
            + ("yes" if output else "no")
            + f" ({confidence * 100:.0f}% confidence)."
            + ponytail_note
        )

        return Decision(
            type="decision_bool",
            context=context,
            decision=output,
            confidence=confidence,
            explanation=explanation,
            model_backend=model_result.backend,
            calibrated=confidence != raw_confidence,
            latency_ms=latency_ms,
        )

    elif decision_type == DecisionType.SCORE:
        score = model_result.output

        return Decision(
            type="decision_score",
            context=context,
            score=round(score, 4),
            confidence=confidence,
            explanation=f"The tide reads {score:.1%} ({confidence * 100:.0f}% confidence)."
            + ponytail_note,
            model_backend=model_result.backend,
            calibrated=confidence != raw_confidence,
            latency_ms=latency_ms,
        )

    else:  # ENUM
        value = model_result.output

        return Decision(
            type="decision_enum",
            context=context,
            value=value,
            confidence=confidence,
            explanation=f"The deep currents whisper {value} ({confidence * 100:.0f}% confidence)."
            + ponytail_note,
            model_backend=model_result.backend,
            calibrated=confidence != raw_confidence,
            latency_ms=latency_ms,
        )


def _build_explanation(
    choice: str,
    confidence: float,
    context: str,
    mood: str,
    jellyfish_name: str,
) -> str:
    """Build poetic explanation for a choice decision."""
    reasons = [
        f"Between these, my translucent bell drifts toward {choice} ({confidence * 100:.0f}% confidence). It carries a smoother current.",
        f"Floating quietly through the choices, {choice} shines with a clearer bioluminescent glow ({confidence * 100:.0f}% confidence).",
        f"I suggest {choice} ({confidence * 100:.0f}% confidence). It brings balance and ease to the moment.",
    ]

    # Hash the choice for deterministic reason selection
    h = int(hashlib.sha256(f"reason:{choice}".encode()).hexdigest(), 16)
    reason = reasons[h % len(reasons)]

    # Ponytail-style reasoning: the smallest complete change
    ponytail_note = (
        " Skip what isn't needed. Reuse what's already here. "
        "Standard lib > dependency > one line > minimum that works. "
        "Validation at trust boundaries, error handling, security, accessibility — never cut."
    )
    return reason + ponytail_note


# Convenience alias
decide = decide_offline
