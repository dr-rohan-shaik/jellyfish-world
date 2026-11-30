"""Bar Renderer for Jellyfish World Persistent Terminal Bar.

Provides:
- BarConfig dataclass for configuration
- MoodGlyph class for mood-to-glyph mappings
- BarRenderer class for composing bar content
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.text import Text
from rich.theme import Theme

from src.ai.metrics import get_all_metrics_summary
from src.bridge.mcp_server import STATE, _state_lock
from src.companion.agent_watcher import get_agent_confidence_map, get_recent_agent_events
from src.companion.work_context import get_git_status_summary
from src.ui.palette import MOOD_COLORS, Palette, is_no_color


class MoodGlyph:
    """Mood-to-glyph mappings for compact bar display."""

    _glyphs = {
        "calm": "🌊",
        "sparkle": "✨",
        "curious": "🔍",
        "playful": "🌟",
        "thinking": "🤔",
        "searching": "🔎",
        "writing": "✍️",
        "debugging": "🐞",
        "testing": "🧪",
        "refactoring": "🔧",
    }

    @classmethod
    def get(cls, mood: str) -> str:
        """Get the glyph for a given mood."""
        return cls._glyphs.get(mood.lower(), cls._glyphs["calm"])

    @classmethod
    def get_all(cls) -> dict[str, str]:
        """Return all mood-glyph mappings."""
        return cls._glyphs.copy()


@dataclass
class BarConfig:
    """Configuration for the status bar."""

    position: str = "bottom"  # "top" or "bottom"
    interval: float = 1.0  # Update interval in seconds
    compact: bool = False  # Compact single-line mode
    sections: list[str] = field(
        default_factory=lambda: [
            "identity",
            "decisions",
            "git",
            "agents",
            "agents_detailed",
            "tests",
        ]
    )
    show_decisions: bool = True  # Show confidence indicator section

    @classmethod
    def from_args(
        cls,
        position: str = "bottom",
        interval: float = 1.0,
        compact: bool = False,
        sections: list[str] | None = None,
        show_decisions: bool = True,
    ) -> BarConfig:
        """Create config from CLI arguments."""
        return cls(
            position=position,
            interval=interval,
            compact=compact,
            sections=sections
            or ["identity", "decisions", "git", "agents", "agents_detailed", "tests"],
            show_decisions=show_decisions,
        )

    @classmethod
    def from_toml(cls, path: Path) -> BarConfig:
        """Load config from TOML file (placeholder for future use)."""
        # TODO: Implement TOML config loading
        return cls()


class BarRenderer:
    """Composes bar content from jellyfish state and environment."""

    def __init__(self, config: BarConfig):
        self.config = config
        self._console: Console | None = None

    def _get_console(self) -> Console:
        """Get or create the Rich console."""
        if self._console is None:
            theme = (
                Theme()
                if is_no_color()
                else Theme(
                    {
                        "bar.identity": "bold cyan",
                        "bar.mood": "bold",
                        "bar.git": "yellow",
                        "bar.agents": "magenta",
                        "bar.tests": "green",
                        "bar.warning": "red",
                    }
                )
            )
            self._console = Console(theme=theme, no_color=is_no_color())
        return self._console

    def _render_identity_section(self, compact: bool = False) -> Text:
        """Render the jellyfish identity section.

        Shows: name, number, founder badge, mood glyph
        """
        with _state_lock:
            name = STATE.get("name", "Aurelia")
            number = STATE.get("number", 1)
            is_founder = STATE.get("is_founder", False)
            mood = STATE.get("mood", "calm")

        number_str = f"#{number:05d}"
        founder_badge = "★" if is_founder else ""
        mood_glyph = MoodGlyph.get(mood)
        mood_color = MOOD_COLORS.get(mood, Palette.CYAN)

        text = Text()

        if compact:
            # Compact: 🪼 Aurelia #00001 ✨ calm
            text.append("🪼 ", style="bold cyan")
            text.append(f"{name} ", style="bold cyan")
            text.append(f"{number_str} ", style="dim")
            if founder_badge:
                text.append(f"{founder_badge} ", style="bold gold")
            text.append(f"{mood_glyph} ", style=f"bold {mood_color}")
            text.append(mood, style=mood_color)
        else:
            # Full: [🪼 Aurelia #00001 ★] ✨ calm
            text.append("🪼 ", style="bold cyan")
            text.append(f"{name} ", style="bold cyan")
            text.append(f"{number_str}", style="dim")
            if founder_badge:
                text.append(f" {founder_badge}", style="bold gold")
            text.append(" | ", style="dim")
            text.append(f"{mood_glyph} ", style=f"bold {mood_color}")
            text.append(mood, style=mood_color)

        return text

    def _render_git_section(self, compact: bool = False) -> Text:
        """Render the git status section.

        Shows: branch, modified file count
        """
        try:
            git_info = get_git_status_summary()
        except Exception:
            git_info = {"is_git": False, "branch": "", "modified_count": 0}

        text = Text()

        if not git_info.get("is_git", False):
            text.append("🌐 no-git", style="dim")
        else:
            branch = git_info.get("branch", "main") or "main"
            mod_count = git_info.get("modified_count", 0)

            if compact:
                text.append(f"📁 {branch}", style="cyan")
                if mod_count > 0:
                    text.append(f"+{mod_count}", style="yellow")
            else:
                text.append(" | ", style="dim")
                text.append(f"📁 {branch}", style="cyan")
                if mod_count > 0:
                    text.append(f" +{mod_count}", style="yellow")

        return text

    def _render_agents_section(self, compact: bool = False) -> Text:
        """Render the agent activity section.

        Shows: most recent agent event
        """
        events = get_recent_agent_events()

        text = Text()

        if not events:
            if compact:
                text.append("🔭 idle", style="dim")
            else:
                text.append(" | ", style="dim")
                text.append("🔭 idle", style="dim")
        else:
            last_event = events[0] if events else {}
            agent = last_event.get("agent", "Agent")
            mood = last_event.get("mood", "calm")

            mood_glyph = MoodGlyph.get(mood)
            mood_color = MOOD_COLORS.get(mood, Palette.CYAN)

            if compact:
                text.append(f"🤖 {agent[:8]}", style="magenta")
                text.append(f"{mood_glyph}", style=f"bold {mood_color}")
            else:
                text.append(" | ", style="dim")
                text.append(f"🤖 {agent}", style="bold magenta")
                text.append(f" {mood_glyph}", style=f"bold {mood_color}")

        return text

    def _render_agents_detailed_section(self, compact: bool = False) -> Text:
        """Render detailed per-agent metrics with mini jellyfish and bars.

        Shows: each connected agent with confidence, novelty, coherence, latency bars
        """
        confidence_map = get_agent_confidence_map()
        metrics_summaries = get_all_metrics_summary()

        text = Text()

        if not confidence_map and not metrics_summaries:
            if compact:
                text.append("🤖 no agents", style="dim")
            else:
                text.append(" | ", style="dim")
                text.append("🤖 no agents", style="dim")
            return text

        # Build agent list from both sources
        agents: dict[str, dict] = {}
        for agent, data in confidence_map.items():
            agents[agent] = {
                "confidence": data.get("confidence", 0) / 100.0,  # Normalize to 0-1
                "mood": data.get("last_mood", "calm"),
                "last_event": data.get("last_event", ""),
            }
        for m in metrics_summaries:
            agent = m.get("agent", "")
            if agent:
                if agent not in agents:
                    agents[agent] = {}
                agents[agent].update(m)

        if compact:
            # Compact: show top 3 agents with mini bars
            sorted_agents = sorted(
                agents.items(), key=lambda x: x[1].get("confidence", 0), reverse=True
            )[:3]
            for i, (agent, data) in enumerate(sorted_agents):
                if i > 0:
                    text.append(" ", style="dim")

                conf = data.get("confidence", 0)
                novelty = data.get("novelty", 0)
                coherence = data.get("coherence", 0)
                latency = data.get("latency_ms", 0)

                # Mini jellyfish glyph based on confidence
                if conf >= 0.8:
                    glyph = "🟢"
                elif conf >= 0.6:
                    glyph = "🟡"
                else:
                    glyph = "🔴"

                text.append(f"{glyph}", style="bold")
                text.append(f"{agent[:6]}", style="magenta")

                # Mini horizontal bars (5 chars each)
                conf_bar = "█" * int(conf * 5) + "░" * (5 - int(conf * 5))
                text.append(
                    f" C:{conf_bar}",
                    style="green" if conf >= 0.6 else "yellow" if conf >= 0.4 else "red",
                )

                if novelty > 0:
                    nov_bar = "█" * int(novelty * 5) + "░" * (5 - int(novelty * 5))
                    text.append(f" N:{nov_bar}", style="cyan")

                if latency > 0:
                    # Latency bar: lower is better (green), higher is worse (red)
                    lat_score = max(0, 1 - min(1, latency / 5000))  # Normalize: 5s = 0
                    lat_bar = "█" * int(lat_score * 5) + "░" * (5 - int(lat_score * 5))
                    text.append(
                        f" L:{lat_bar}",
                        style="green"
                        if lat_score >= 0.6
                        else "yellow"
                        if lat_score >= 0.3
                        else "red",
                    )
        else:
            # Full: show all agents with detailed bars
            for i, (agent, data) in enumerate(agents.items()):
                if i > 0:
                    text.append(" | ", style="dim")

                conf = data.get("confidence", 0)
                novelty = data.get("novelty", 0)
                coherence = data.get("coherence", 0)
                latency = data.get("latency_ms", 0)
                token_rate = data.get("token_rate", 0)
                mood = data.get("mood", "calm")

                mood_glyph = MoodGlyph.get(mood)
                mood_color = MOOD_COLORS.get(mood, Palette.CYAN)

                # Confidence
                conf_pct = int(conf * 100)
                if conf >= 0.8:
                    conf_color = "green"
                    conf_glyph = "🟢"
                elif conf >= 0.6:
                    conf_color = "yellow"
                    conf_glyph = "🟡"
                else:
                    conf_color = "red"
                    conf_glyph = "🔴"

                text.append(f"🤖 {agent} ", style="bold magenta")
                text.append(f"{mood_glyph} ", style=f"bold {mood_color}")
                text.append(f"{conf_glyph} ", style=f"bold {conf_color}")
                text.append(f"{conf_pct}%", style=conf_color)

                # Novelty bar (10 chars)
                if novelty > 0:
                    nov_bar = "█" * int(novelty * 10) + "░" * (10 - int(novelty * 10))
                    text.append(f" 🌌 {nov_bar}", style="cyan")

                # Coherence bar (10 chars)
                if coherence > 0:
                    coh_bar = "█" * int(coherence * 10) + "░" * (10 - int(coherence * 10))
                    text.append(f" 🧩 {coh_bar}", style="magenta")

                # Latency
                if latency > 0:
                    text.append(f" ⚡ {latency:.0f}ms", style="yellow" if latency < 1000 else "red")

                # Token rate
                if token_rate > 0:
                    text.append(f" 📝 {token_rate:.0f}t/s", style="green")

        return text

    def _render_tests_section(self, compact: bool = False) -> Text:
        """Render the test status section.

        Shows: last test result (pass/fail/running)
        """
        # Check for test result marker file
        test_marker = Path(".jellyfish.test_status")

        text = Text()

        if not test_marker.exists():
            if compact:
                text.append("🧪 —", style="dim")
            else:
                text.append(" | ", style="dim")
                text.append("🧪 —", style="dim")
        else:
            try:
                content = test_marker.read_text().strip()
                status, message = content.split("|", 1) if "|" in content else (content, "")
            except Exception:
                status, message = "unknown", ""

            if compact:
                if status == "pass":
                    text.append("✅", style="bold green")
                elif status == "fail":
                    text.append("❌", style="bold red")
                elif status == "running":
                    text.append("🏃", style="yellow")
                else:
                    text.append("❓", style="dim")
            else:
                text.append(" | ", style="dim")
                if status == "pass":
                    text.append(f"✅ {message or 'passed'}", style="bold green")
                elif status == "fail":
                    text.append(f"❌ {message or 'failed'}", style="bold red")
                elif status == "running":
                    text.append(f"🏃 {message or 'running'}", style="yellow")
                else:
                    text.append("❓ unknown", style="dim")

        return text

    def _render_decisions_section(self, compact: bool = False) -> Text:
        """Render the decisions/confidence section.

        Shows: confidence level indicator, last decision type/result
        """
        with _state_lock:
            last_decision = STATE.get("last_decision")

        text = Text()

        if last_decision is None:
            if compact:
                text.append("🌊 idle", style="dim")
            else:
                text.append(" | ", style="dim")
                text.append("🌊 idle", style="dim")
        else:
            conf = last_decision.get("confidence", 0.0)
            decision_val = last_decision.get("decision", "")
            decision_type = last_decision.get("type", "").replace("decision_", "")
            backend = last_decision.get("model_backend", "heuristic")

            # Confidence color
            if conf >= 0.8:
                conf_color = "green"
                conf_glyph = "🟢"
            elif conf >= 0.6:
                conf_color = "yellow"
                conf_glyph = "🟡"
            else:
                conf_color = "red"
                conf_glyph = "🔴"

            if compact:
                # Compact: 🧠 🟢 85% choice
                text.append(f"{conf_glyph} ", style=f"bold {conf_color}")
                text.append(f"{conf * 100:.0f}%", style=conf_color)
                text.append(f" {decision_type[:4]}", style="dim")
            else:
                # Full: | 🧠 🟢 85% choice (heuristic): "use TypeScript"
                text.append(" | ", style="dim")
                text.append("🧠 ", style="bold cyan")
                text.append(f"{conf_glyph} ", style=f"bold {conf_color}")
                text.append(f"{conf * 100:.0f}%", style=conf_color)
                text.append(f" {decision_type}", style="dim")
                text.append(f" ({backend})", style="dim")
                if decision_val:
                    text.append(": ", style="dim")
                    # Truncate decision value
                    dv = str(decision_val)
                    if len(dv) > 30:
                        dv = dv[:27] + "..."
                    text.append(f'"{dv}"', style="bold")

        return text

    def compose(
        self,
        position: str | None = None,
        sections: list[str] | None = None,
        compact: bool | None = None,
    ) -> Text:
        """Compose the full bar content.

        Args:
            position: Override position (top/bottom) - not used in text render
            sections: Override sections to display
            compact: Override compact mode

        Returns:
            Rich Text object ready for console rendering
        """
        sections = sections or self.config.sections
        compact = compact if compact is not None else self.config.compact

        text = Text()

        # Build sections
        section_parts = []
        for section_name in sections:
            section_name = section_name.strip().lower()

            if section_name == "identity":
                section_parts.append(self._render_identity_section(compact))
            elif section_name == "decisions":
                section_parts.append(self._render_decisions_section(compact))
            elif section_name == "git":
                section_parts.append(self._render_git_section(compact))
            elif section_name == "agents":
                section_parts.append(self._render_agents_section(compact))
            elif section_name == "agents_detailed":
                section_parts.append(self._render_agents_detailed_section(compact))
            elif section_name == "tests":
                section_parts.append(self._render_tests_section(compact))

        # Join with separators
        for i, part in enumerate(section_parts):
            if i > 0 and not compact:
                text.append(" | ", style="dim")
            text.append_text(part)

        return text

    def compose_str(self, **kwargs: Any) -> str:
        """Compose bar as plain text (no styling).

        Useful for tests or fallback when rich is not available.
        """
        text = self.compose(**kwargs)
        return text.plain


def create_bar_renderer(
    position: str = "bottom",
    interval: float = 1.0,
    compact: bool = False,
    sections: list[str] | None = None,
    show_decisions: bool = True,
) -> BarRenderer:
    """Factory function to create a BarRenderer with config."""
    config = BarConfig.from_args(
        position=position,
        interval=interval,
        compact=compact,
        sections=sections,
        show_decisions=show_decisions,
    )
    return BarRenderer(config)
