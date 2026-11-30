"""Terminal status bar for Jellyfish World prompt integration.

Provides:
- emit_prompt_code(): Output shell code for PS1/PROMPT integration
- run_bar(): Run interactive status bar (legacy)
"""

from __future__ import annotations

import shutil
import signal
import sys
import threading
import time

from rich.console import Console
from rich.live import Live
from rich.theme import Theme

from src.ai.metrics import get_all_metrics_summary
from src.bridge.mcp_server import _STATE, _state_lock, get_events
from src.companion.agent_watcher import get_agent_confidence_map
from src.companion.bar_renderer import BarConfig, BarRenderer, MoodGlyph
from src.ui.palette import get_theme, is_no_color


class StatusBar:
    """Manages a persistent terminal bar display using rich.Live.

    The bar renders at a fixed position (top or bottom of terminal)
    and updates at a configurable interval. It coexists with normal
    shell usage - user types commands in the middle area.
    """

    def __init__(
        self,
        position: str = "bottom",
        interval: float = 1.0,
        compact: bool = False,
        sections: list[str] | None = None,
    ):
        self.position = position
        self.interval = interval
        self.compact = compact
        self.sections = sections or ["identity", "git", "agents", "tests"]
        self._running = False
        self._lock = threading.RLock()
        self._original_terminal_size = shutil.get_terminal_size((80, 24))

        # Initialize console with theme
        if is_no_color():
            theme = Theme()
        else:
            theme = get_theme()
        self.console = Console(
            theme=theme,
            no_color=is_no_color(),
            legacy_windows=(sys.platform == "win32"),
        )

        # Create renderer
        config = BarConfig.from_args(
            position=position,
            interval=interval,
            compact=compact,
            sections=self.sections,
        )
        self.renderer = BarRenderer(config)

    def _get_terminal_size(self) -> tuple[int, int]:
        """Get current terminal dimensions."""
        size = shutil.get_terminal_size(self._original_terminal_size)
        return (size.columns, size.lines)

    def _get_bar_row(self) -> int:
        """Calculate the terminal row where the bar should render."""
        _, rows = self._get_terminal_size()
        if self.position == "top":
            return 1
        else:  # bottom
            return rows

    def _create_ansi_wrapper(self, content: str) -> str:
        """Wrap content with ANSI escape codes to position at fixed row.

        Uses save/restore cursor pattern so user's cursor position is preserved.
        """
        row = self._get_bar_row()

        # ANSI escape sequences
        SAVE_CURSOR = "\033[s"
        RESTORE_CURSOR = "\033[u"
        MOVE_TO_ROW = f"\033[{row};1H"
        CLEAR_LINE = "\033[2K"

        # Build the sequence: save cursor, move to bar row, clear line, render, restore cursor
        return f"{SAVE_CURSOR}{MOVE_TO_ROW}{CLEAR_LINE}{content}{RESTORE_CURSOR}"

    def _render_frame(self) -> str:
        """Render a single frame of the bar content."""
        bar_content = self.renderer.compose(self.position)

        # Use console.render to get the raw ANSI output
        with self.console.capture() as capture:
            self.console.print(bar_content, end="")

        raw_content = capture.get()

        # Wrap with ANSI positioning
        return self._create_ansi_wrapper(raw_content)

    def run(self) -> None:
        """Run the persistent bar display loop.

        Blocks until interrupted (Ctrl+C). The bar updates at the
        configured interval while allowing normal terminal usage.
        """
        self._running = True

        # Set up signal handler for graceful shutdown
        original_sigint = signal.signal(signal.SIGINT, self._signal_handler)
        original_sigterm = signal.signal(signal.SIGTERM, self._signal_handler)

        try:
            # Use Live with screen=False to keep content in main buffer
            # refresh_per_second controls max update rate
            with Live(
                console=self.console,
                refresh_per_second=max(1, int(1 / self.interval)),
                screen=False,
                transient=False,
            ) as live:
                # Initial render
                frame_content = self._render_frame()
                live.update(frame_content, refresh=True)

                while self._running:
                    time.sleep(self.interval)
                    if self._running:
                        frame_content = self._render_frame()
                        live.update(frame_content, refresh=True)

        except KeyboardInterrupt:
            pass
        finally:
            self._cleanup()
            # Restore original signal handlers
            if original_sigint is not None:
                signal.signal(signal.SIGINT, original_sigint)
            if original_sigterm is not None:
                signal.signal(signal.SIGTERM, original_sigterm)

    def _signal_handler(self, signum, frame):
        """Handle SIGINT/SIGTERM for graceful shutdown."""
        self._running = False
        self._cleanup()
        sys.exit(0)

    def _cleanup(self) -> None:
        """Clean up terminal state on exit."""
        self._running = False

        # Clear the bar line
        row = self._get_bar_row()
        CLEAR_LINE = "\033[2K"
        MOVE_TO_ROW = f"\033[{row};1H"
        RESTORE_CURSOR = "\033[u"

        sys.stdout.write(f"{MOVE_TO_ROW}{CLEAR_LINE}{RESTORE_CURSOR}")
        sys.stdout.flush()

        # Show a peaceful exit message
        self.console.print("\n[dim]Jellyfish bar drifted away peacefully. 🌊[/dim]", end="")
        sys.stdout.flush()


def run_bar(
    position: str = "bottom",
    interval: float = 1.0,
    compact: bool = False,
    sections: list[str] | None = None,
) -> None:
    """Convenience function to run the status bar.

    Args:
        position: "top" or "bottom" (default: bottom)
        interval: Update interval in seconds (default: 1.0)
        compact: Minimal single-line mode (default: False)
        sections: List of sections to display (default: all)
    """
    bar = StatusBar(
        position=position,
        interval=interval,
        compact=compact,
        sections=sections,
    )
    bar.run()


def emit_prompt_code(
    position: str = "bottom",
    sections: list[str] | None = None,
    compact: bool = False,
    quiet: bool = False,
    interval: float = 1.0,
    shell: str = "auto",
) -> None:
    """Emit shell code for prompt integration.

    Outputs shell code that can be sourced (bash/zsh), evaluated (fish),
    or dot-sourced (PowerShell) to show jellyfish identity in the prompt.
    """
    with _state_lock:
        name = _STATE.get("name", "Aurelia")
        mood = _STATE.get("mood", "calm")
        taps = _STATE.get("tap_count", 0)

    mood_glyph = MoodGlyph.get(mood)
    base = f"{mood_glyph} {name}|{taps}"

    # Add per-agent metrics if not compact
    if not compact:
        confidence_map = get_agent_confidence_map()
        metrics_summaries = get_all_metrics_summary()

        if confidence_map or metrics_summaries:
            # Build combined agent data
            agents: dict[str, dict] = {}
            for agent, data in confidence_map.items():
                agents[agent] = {
                    "confidence": data.get("confidence", 0) / 100.0,
                    "mood": data.get("last_mood", "calm"),
                    "last_event": data.get("last_event", ""),
                }
            for m in metrics_summaries:
                agent = m.get("agent", "")
                if agent:
                    if agent not in agents:
                        agents[agent] = {}
                    agents[agent].update(m)

            # Add agent indicators to prompt
            agent_parts = []
            for agent, data in sorted(
                agents.items(), key=lambda x: x[1].get("confidence", 0), reverse=True
            )[:3]:
                conf = data.get("confidence", 0)
                novelty = data.get("novelty", 0)
                latency = data.get("latency_ms", 0)

                # Confidence glyph
                if conf >= 0.8:
                    conf_glyph = "🟢"
                elif conf >= 0.6:
                    conf_glyph = "🟡"
                else:
                    conf_glyph = "🔴"

                # Mood glyph
                mood = data.get("mood", "calm")
                agent_glyph = MoodGlyph.get(mood)

                # Build mini status: 🤖claude 🟢85% 🌌████░ ⚡120ms
                part = f"🤖{agent[:6]} {agent_glyph} {conf_glyph}{int(conf * 100)}%"
                if novelty > 0:
                    nov_bar = "█" * int(novelty * 5) + "░" * (5 - int(novelty * 5))
                    part += f" 🌌{nov_bar}"
                if latency > 0:
                    part += f" ⚡{latency:.0f}ms"
                agent_parts.append(part)

            if agent_parts:
                base += " | " + " · ".join(agent_parts)

        events = get_events(10)
        if events:
            last_event = events[-1].get("event", "")[:30]
            base += f" ⋯{last_event}"

    prompt_text = base

    if quiet:
        return

    if shell == "auto":
        shell = "powershell" if sys.platform == "win32" else "bash"

    if shell == "powershell":
        # PowerShell function prompt with proper newline handling
        # Escape single quotes in prompt_text for PowerShell
        escaped_text = prompt_text.replace("'", "''")
        output = f'function prompt {{ "`n{escaped_text} > " }}'
    elif shell == "fish":
        # Fish function - escape single quotes
        escaped_text = prompt_text.replace("'", "\\'")
        output = f"function fish_prompt\n    echo -n '{escaped_text} > '\nend"
    else:  # bash / zsh
        newline_prefix = "\\n" if position == "bottom" else ""
        # Escape single quotes in prompt_text for bash/zsh
        escaped_text = prompt_text.replace("'", "'\\''")
        output = f"PS1='{newline_prefix}\\[\\e[96m\\]{escaped_text}\\[\\e[0m\\] \\$ '"

    print(output)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Persistent Jellyfish Terminal Bar")
    parser.add_argument(
        "--position", choices=["top", "bottom"], default="bottom", help="Bar position"
    )
    parser.add_argument("--interval", type=float, default=1.0, help="Update interval in seconds")
    parser.add_argument("--compact", action="store_true", help="Compact single-line mode")
    parser.add_argument(
        "--sections", type=str, help="Comma-separated sections (identity,git,agents,tests)"
    )

    args = parser.parse_args()

    sections = None
    if args.sections:
        sections = [s.strip() for s in args.sections.split(",")]

    run_bar(
        position=args.position,
        interval=args.interval,
        compact=args.compact,
        sections=sections,
    )
