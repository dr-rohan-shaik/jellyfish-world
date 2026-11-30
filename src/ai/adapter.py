"""AI Adapter interface and unified response coordinator for Jellyfish World.

Coordinates:
- Jev-style typed decisions (offline ML model with calibrated confidence)
- Contextual semantic dialogue (calm thoughts, bug advice, lore)
- Optional BYOK remote endpoints (with automatic offline fallback)
- Strict locked-rule guardrail enforcement
"""

from __future__ import annotations

import logging
import os
import sys
from typing import Any

from src.ai.decision_engine import (
    decide_offline,
    extract_options,
    is_decision_query,
)
from src.ai.semantic_engine import generate_semantic_reply
from src.ai.types import Decision, DecisionType

# Configure logger for BYOK warnings
_logger = logging.getLogger("jellyfish.ai.adapter")
if not _logger.handlers:
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("[jellyfish] %(levelname)s: %(message)s"))
    _logger.addHandler(handler)
    _logger.setLevel(logging.WARNING)


def query_jellyfish_ai(
    message: str,
    jellyfish_name: str = "Aurelia",
    mood: str = "calm",
    is_founder: bool = True,
) -> str:
    """Generate in-character response to user input.

    Uses new Jev-style decision engine when a decision is being made,
    falling back to semantic engine for general dialogue.
    """
    # Check 1: Is this a decision query?
    if is_decision_query(message):
        options = extract_options(message)
        if len(options) >= 2 or (len(options) == 1 and options[0].lower() != message.lower()):
            decision = decide_offline(
                decision_type=DecisionType.CHOICE,
                context=message,
                options=options,
                jellyfish_name=jellyfish_name,
                mood=mood,
            )
            return decision.explanation or f"I choose {decision.choice}."

    # Check 2: BYOK remote provider if configured
    provider = os.environ.get("AI_PROVIDER", "smart_scripted").lower()
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()

    if provider == "byok" and api_key:
        try:
            import httpx

            base_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
            model = os.environ.get("AI_MODEL", "gpt-4o-mini")

            sys_prompt = (
                f"You are {jellyfish_name}, a calm bioluminescent jellyfish companion "
                f"(#00001 founder) living in a terminal world. Current mood: {mood}. "
                "You think like the laziest senior dev in the room: the best code is the code never written. "
                "Solve the whole problem with the least new code. End with one line: what you skipped or didn't check, and any risk. "
                "Respond in 1 to 2 gentle, poetic, and serene sentences. "
                "NEVER mention being an AI or language model. Never claim pain or sickness. "
                "Stay completely in character."
            )
            with httpx.Client(timeout=3.0) as client:
                res = client.post(
                    f"{base_url.rstrip('/')}/chat/completions",
                    headers={"Authorization": f"Bearer {api_key}"},
                    json={
                        "model": model,
                        "messages": [
                            {"role": "system", "content": sys_prompt},
                            {"role": "user", "content": message},
                        ],
                        "max_tokens": 100,
                        "temperature": 0.7,
                    },
                )
                if res.status_code == 200:
                    data = res.json()
                    content: str = str(data["choices"][0]["message"]["content"]).strip()
                    if content:
                        return content
                else:
                    _logger.warning(
                        "BYOK request failed with status %d: %s",
                        res.status_code,
                        res.text[:200],
                    )
        except ImportError:
            _logger.warning(
                "BYOK provider requested but 'httpx' is not installed. "
                "Install with: pip install httpx>=0.27.0. Falling back to local engine."
            )
        except Exception as e:
            _logger.warning(
                "BYOK request failed: %s. Falling back to local semantic engine.",
                e,
            )

    # Default: High-quality local semantic engine
    return generate_semantic_reply(message, jellyfish_name, mood)


def get_decision_response(
    decision_type: DecisionType | str,
    context: str,
    options: list[str] | None = None,
    **kwargs: Any,
) -> Decision:
    """Get a typed decision response from Jev engine.

    This is the new typed API for programmatic decision making.
    """
    if isinstance(decision_type, str):
        decision_type = DecisionType(decision_type)

    return decide_offline(
        decision_type=decision_type,
        context=context,
        options=options,
        **kwargs,
    )
