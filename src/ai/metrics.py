"""Real-time metrics computation for Jellyfish World.

Provides:
- Novelty: How new/different the current agent output is
- Coherence: How consistent/structured the output is
- Latency: Response time tracking
- Token rate: Tokens per second throughput
"""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any


@dataclass
class AgentMetrics:
    """Real-time metrics for a single agent."""

    agent_name: str
    confidence: float = 0.0  # 0.0 - 1.0 (existing)
    novelty: float = 0.0  # 0.0 - 1.0 (how novel/different)
    coherence: float = 0.0  # 0.0 - 1.0 (how structured/consistent)
    latency_ms: float = 0.0  # Response latency in ms
    token_rate: float = 0.0  # Tokens per second
    last_update: float = field(default_factory=time.time)
    event_count: int = 0

    # Rolling windows for trend computation
    _novelty_history: deque[float] = field(default_factory=lambda: deque[float](maxlen=20))
    _coherence_history: deque[float] = field(default_factory=lambda: deque[float](maxlen=20))
    _latency_history: deque[float] = field(default_factory=lambda: deque[float](maxlen=20))
    _token_history: deque[float] = field(default_factory=lambda: deque[float](maxlen=20))

    def update_confidence(self, value: float) -> None:
        self.confidence = max(0.0, min(1.0, value))
        self.last_update = time.time()

    def update_novelty(self, value: float) -> None:
        self.novelty = max(0.0, min(1.0, value))
        self._novelty_history.append(value)
        self.last_update = time.time()

    def update_coherence(self, value: float) -> None:
        self.coherence = max(0.0, min(1.0, value))
        self._coherence_history.append(value)
        self.last_update = time.time()

    def update_latency(self, ms: float) -> None:
        self.latency_ms = max(0.0, ms)
        self._latency_history.append(ms)
        self.last_update = time.time()

    def update_token_rate(self, tokens_per_sec: float) -> None:
        self.token_rate = max(0.0, tokens_per_sec)
        self._token_history.append(tokens_per_sec)
        self.last_update = time.time()

    def get_novelty_trend(self) -> str:
        """Return trend indicator: 📈 📉 ➡️"""
        if len(self._novelty_history) < 2:
            return "➡️"
        recent = list(self._novelty_history)[-3:]
        if recent[-1] > recent[0] * 1.1:
            return "📈"
        elif recent[-1] < recent[0] * 0.9:
            return "📉"
        return "➡️"

    def get_latency_trend(self) -> str:
        """Return latency trend indicator."""
        if len(self._latency_history) < 2:
            return "➡️"
        recent = list(self._latency_history)[-3:]
        if recent[-1] > recent[0] * 1.2:
            return "📈"  # Getting slower
        elif recent[-1] < recent[0] * 0.8:
            return "📉"  # Getting faster
        return "➡️"

    def get_avg_latency(self) -> float:
        if not self._latency_history:
            return self.latency_ms
        return sum(self._latency_history) / len(self._latency_history)

    def get_avg_token_rate(self) -> float:
        if not self._token_history:
            return self.token_rate
        return sum(self._token_history) / len(self._token_history)

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent": self.agent_name,
            "confidence": round(self.confidence, 3),
            "novelty": round(self.novelty, 3),
            "coherence": round(self.coherence, 3),
            "latency_ms": round(self.latency_ms, 1),
            "token_rate": round(self.token_rate, 1),
            "avg_latency_ms": round(self.get_avg_latency(), 1),
            "avg_token_rate": round(self.get_avg_token_rate(), 1),
            "novelty_trend": self.get_novelty_trend(),
            "latency_trend": self.get_latency_trend(),
            "event_count": self.event_count,
            "last_update": self.last_update,
        }


# Global metrics registry
_metrics_registry: dict[str, AgentMetrics] = {}


def get_metrics(agent_name: str) -> AgentMetrics:
    """Get or create metrics for an agent."""
    if agent_name not in _metrics_registry:
        _metrics_registry[agent_name] = AgentMetrics(agent_name=agent_name)
    return _metrics_registry[agent_name]


def get_all_metrics() -> dict[str, AgentMetrics]:
    """Get all agent metrics."""
    return _metrics_registry.copy()


def compute_novelty(event_text: str, agent_history: list[str]) -> float:
    """Compute novelty score based on semantic difference from history.

    Novelty = how different this event is from recent agent outputs.
    Uses simple n-gram Jaccard similarity for speed.
    """
    if not event_text or not agent_history:
        return 0.5  # Neutral novelty for first events

    # Simple word-level n-gram similarity (fast, no embeddings)
    def get_ngrams(text: str, n: int = 2) -> set[str]:
        words = text.lower().split()
        return (
            {f"{words[i]} {words[i + 1]}" for i in range(len(words) - n + 1)}
            if len(words) >= n
            else set()
        )

    current_ngrams = get_ngrams(event_text)
    if not current_ngrams:
        return 0.0

    # Compare against recent history (last 10 events)
    history_text = " ".join(agent_history[-10:])
    history_ngrams = get_ngrams(history_text)

    if not history_ngrams:
        return 1.0  # Completely novel if no history

    # Jaccard similarity
    intersection = len(current_ngrams & history_ngrams)
    union = len(current_ngrams | history_ngrams)
    similarity = intersection / union if union > 0 else 0.0

    # Novelty is inverse of similarity
    return 1.0 - similarity


def compute_coherence(event_text: str) -> float:
    """Compute coherence score based on structure and consistency.

    Coherence = how well-structured and consistent the output is.
    Heuristics: sentence completeness, code/formatting presence, repetition avoidance.
    """
    if not event_text:
        return 0.0

    text = event_text.strip()
    score = 0.5  # Base score

    # Factor 1: Complete sentences (ends with punctuation)
    sentences = [
        s.strip() for s in text.replace("!", ".").replace("?", ".").split(".") if s.strip()
    ]
    if sentences:
        complete_ratio = sum(1 for s in sentences if s[-1] in ".!?") / len(sentences)
        score += 0.15 * complete_ratio

    # Factor 2: Code/formatting indicators (structured output)
    code_indicators = [
        "```",
        "`",
        "def ",
        "class ",
        "function",
        "import ",
        "const ",
        "let ",
        "var ",
    ]
    if any(ind in text for ind in code_indicators):
        score += 0.15

    # Factor 3: Low repetition (unique word ratio)
    words = text.lower().split()
    if words:
        unique_ratio = len(set(words)) / len(words)
        score += 0.1 * unique_ratio

    # Factor 4: Reasonable length (not too short, not too long)
    length = len(words)
    if 5 <= length <= 200:
        score += 0.1
    elif length > 500:
        score -= 0.1  # Penalize overly verbose

    return max(0.0, min(1.0, score))


def compute_latency(start_time: float, end_time: float | None = None) -> float:
    """Compute latency in milliseconds."""
    end = end_time or time.time()
    return (end - start_time) * 1000


def compute_token_rate(text: str, latency_ms: float) -> float:
    """Estimate tokens per second (rough: ~1.3 tokens/word for English)."""
    if latency_ms <= 0:
        return 0.0
    word_count = len(text.split())
    estimated_tokens = word_count * 1.3
    return (estimated_tokens / latency_ms) * 1000  # tokens/sec


def update_agent_metrics(
    agent_name: str,
    event_text: str,
    confidence: float,
    start_time: float | None = None,
    agent_history: list[str] | None = None,
) -> AgentMetrics:
    """Update all metrics for an agent from a new event."""
    metrics = get_metrics(agent_name)
    metrics.event_count += 1

    # Update confidence
    metrics.update_confidence(confidence)

    # Compute and update novelty
    history = agent_history or []
    novelty = compute_novelty(event_text, history)
    metrics.update_novelty(novelty)

    # Compute and update coherence
    coherence = compute_coherence(event_text)
    metrics.update_coherence(coherence)

    # Compute latency and token rate if timing provided
    if start_time is not None:
        latency = compute_latency(start_time)
        metrics.update_latency(latency)
        token_rate = compute_token_rate(event_text, latency)
        metrics.update_token_rate(token_rate)

    return metrics


def get_agent_metrics_summary(agent_name: str) -> dict[str, Any] | None:
    """Get formatted metrics summary for display."""
    if agent_name not in _metrics_registry:
        return None
    return _metrics_registry[agent_name].to_dict()


def get_all_metrics_summary() -> list[dict[str, Any]]:
    """Get all metrics summaries sorted by last update."""
    summaries = [m.to_dict() for m in _metrics_registry.values()]
    summaries.sort(key=lambda x: x["last_update"], reverse=True)
    return summaries
