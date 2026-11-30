"""Unit tests for Persistent Jellyfish Terminal Bar.

Tests the bar renderer, StatusBar class, and CLI integration.
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.bridge.mcp_server import _STATE, _state_lock
from src.companion.bar_renderer import BarConfig, BarRenderer, MoodGlyph, create_bar_renderer


class TestMoodGlyph:
    """Tests for MoodGlyph class - mood to glyph mappings."""

    def test_get_calm_glyph(self):
        """Test calm mood returns water wave glyph."""
        assert MoodGlyph.get("calm") == "🌊"
        assert MoodGlyph.get("CALM") == "🌊"

    def test_get_sparkle_glyph(self):
        """Test sparkle mood returns sparkle glyph."""
        assert MoodGlyph.get("sparkle") == "✨"
        assert MoodGlyph.get("SPARKLE") == "✨"

    def test_get_curious_glyph(self):
        """Test curious mood returns magnifying glass glyph."""
        assert MoodGlyph.get("curious") == "🔍"

    def test_get_playful_glyph(self):
        """Test playful mood returns star glyph."""
        assert MoodGlyph.get("playful") == "🌟"

    def test_get_unknown_glyph_returns_calm(self):
        """Test unknown mood returns calm glyph as default."""
        assert MoodGlyph.get("unknown") == "🌊"
        assert MoodGlyph.get("") == "🌊"

    def test_get_all_returns_copy(self):
        """Test get_all returns a copy, not the original dict."""
        all_glyphs = MoodGlyph.get_all()
        assert "calm" in all_glyphs
        assert "sparkle" in all_glyphs

        # Modifying returned dict shouldn't affect class
        all_glyphs["new_mood"] = "🆕"
        assert MoodGlyph.get("new_mood") == "🌊"  # Still calm because it's a copy


class TestBarConfig:
    """Tests for BarConfig dataclass."""

    def test_default_values(self):
        """Test default configuration values."""
        config = BarConfig()
        assert config.position == "bottom"
        assert config.interval == 1.0
        assert config.compact is False
        assert config.sections == [
            "identity",
            "decisions",
            "git",
            "agents",
            "agents_detailed",
            "tests",
        ]

    def test_custom_values(self):
        """Test custom configuration values."""
        config = BarConfig(position="top", interval=0.5, compact=True, sections=["identity", "git"])
        assert config.position == "top"
        assert config.interval == 0.5
        assert config.compact is True
        assert config.sections == ["identity", "git"]

    def test_from_args_full_params(self):
        """Test from_args with all parameters."""
        config = BarConfig.from_args(
            position="top",
            interval=2.0,
            compact=True,
            sections=["git", "tests"],
        )
        assert config.position == "top"
        assert config.interval == 2.0
        assert config.compact is True
        assert config.sections == ["git", "tests"]

    def test_from_args_minimal(self):
        """Test from_args with minimal parameters."""
        config = BarConfig.from_args()
        assert config.position == "bottom"
        assert config.interval == 1.0
        assert config.compact is False
        assert config.sections == [
            "identity",
            "decisions",
            "git",
            "agents",
            "agents_detailed",
            "tests",
        ]


class TestBarRenderer:
    """Tests for BarRenderer compose method."""

    def test_render_identity_compact(self):
        """Test identity section in compact mode shows mood glyph."""
        with _state_lock:
            _STATE["name"] = "Aurelia"
            _STATE["mood"] = "calm"

        config = BarConfig(sections=["identity"], compact=True)
        renderer = BarRenderer(config)
        result = renderer.compose()

        plain = result.plain
        assert "🪼" in plain
        assert "Aurelia" in plain

    def test_render_identity_full(self):
        """Test identity section in full mode."""
        with _state_lock:
            _STATE["name"] = "Aurelia"
            _STATE["mood"] = "sparkle"
            _STATE["number"] = 1

        config = BarConfig(sections=["identity"], compact=False)
        renderer = BarRenderer(config)
        result = renderer.compose()

        plain = result.plain
        assert "🪼" in plain
        assert "Aurelia" in plain
        assert "✨" in plain

    def test_render_git_no_git_repo(self):
        """Test git section when not in a git repo."""
        with patch("src.companion.bar_renderer.get_git_status_summary") as mock:
            mock.return_value = {"is_git": False, "branch": "", "modified_count": 0}
            config = BarConfig(sections=["git"], compact=False)
            renderer = BarRenderer(config)
            result = renderer.compose()

        plain = result.plain
        assert "no-git" in plain

    def test_render_git_with_changes(self):
        """Test git section with modified files."""
        with patch("src.companion.bar_renderer.get_git_status_summary") as mock:
            mock.return_value = {"is_git": True, "branch": "main", "modified_count": 3}
            config = BarConfig(sections=["git"], compact=False)
            renderer = BarRenderer(config)
            result = renderer.compose()

        plain = result.plain
        assert "main" in plain
        assert "+" in plain or "3" in plain

    def test_render_agents_no_events(self):
        """Test agents section when no events exist."""
        with patch("src.companion.bar_renderer.get_recent_agent_events") as mock:
            mock.return_value = []
            config = BarConfig(sections=["agents"], compact=False)
            renderer = BarRenderer(config)
            result = renderer.compose()

        plain = result.plain
        assert "idle" in plain.lower() or "🔭" in plain

    def test_render_agents_with_events(self):
        """Test agents section with recent events."""
        with patch("src.companion.bar_renderer.get_recent_agent_events") as mock:
            mock.return_value = [
                {"agent": "Claude Code", "event": "refactoring auth.py", "mood": "curious"},
            ]
            config = BarConfig(sections=["agents"], compact=False)
            renderer = BarRenderer(config)
            result = renderer.compose()

        plain = result.plain
        assert "Claude" in plain or "Code" in plain

    def test_render_tests_no_marker(self):
        """Test tests section when no test marker exists."""
        with patch("src.companion.bar_renderer.Path.exists") as mock:
            mock.return_value = False
            config = BarConfig(sections=["tests"], compact=False)
            renderer = BarRenderer(config)
            result = renderer.compose()

        plain = result.plain
        assert "🧪" in plain

    def test_compose_all_sections_together(self):
        """Test composing all sections together."""
        with _state_lock:
            _STATE["name"] = "Aurelia"
            _STATE["mood"] = "calm"

        with patch("src.companion.bar_renderer.get_git_status_summary") as mock_git:
            mock_git.return_value = {"is_git": True, "branch": "feature", "modified_count": 5}
            with patch("src.companion.bar_renderer.get_recent_agent_events") as mock_events:
                mock_events.return_value = [
                    {"agent": "OpenCode", "event": "running tests", "mood": "calm"},
                ]
                with patch("src.companion.bar_renderer.Path.exists") as mock_exists:
                    mock_exists.return_value = False

                    config = BarConfig(compact=False)
                    renderer = BarRenderer(config)
                    result = renderer.compose()

        plain = result.plain
        # Should contain indicators from multiple sections
        assert "🪼" in plain  # Jellyfish icon
        assert "feature" in plain  # Git branch

    def test_mood_changes_reflected_in_bar(self):
        """Integration test: mood changes are reflected in bar content."""
        config = BarConfig(sections=["identity"], compact=True)
        renderer = BarRenderer(config)

        # Test different moods
        with _state_lock:
            _STATE["mood"] = "calm"
        result_calm = renderer.compose()
        assert "🌊" in result_calm.plain

        with _state_lock:
            _STATE["mood"] = "sparkle"
        result_sparkle = renderer.compose()
        assert "✨" in result_sparkle.plain

        with _state_lock:
            _STATE["mood"] = "curious"
        result_curious = renderer.compose()
        assert "🔍" in result_curious.plain

        with _state_lock:
            _STATE["mood"] = "playful"
        result_playful = renderer.compose()
        assert "🌟" in result_playful.plain

    def test_founder_badge_displayed(self):
        """Test that founder badge appears when is_founder is True."""
        config = BarConfig(sections=["identity"], compact=False)
        renderer = BarRenderer(config)

        with _state_lock:
            _STATE["is_founder"] = True
        result = renderer.compose()

        plain = result.plain
        # Should have founder star
        assert "★" in plain


class TestCreateBarRenderer:
    """Tests for the factory function."""

    def test_creates_renderer_with_defaults(self):
        """Test create_bar_renderer creates renderer with correct config."""
        renderer = create_bar_renderer()
        assert isinstance(renderer, BarRenderer)
        assert renderer.config.position == "bottom"
        assert renderer.config.interval == 1.0

    def test_creates_renderer_with_custom_params(self):
        """Test create_bar_renderer with custom parameters."""
        renderer = create_bar_renderer(
            position="top",
            interval=0.5,
            compact=True,
            sections=["git", "tests"],
        )
        assert renderer.config.position == "top"
        assert renderer.config.interval == 0.5
        assert renderer.config.compact is True
        assert renderer.config.sections == ["git", "tests"]


class TestStatusBar:
    """Tests for StatusBar class (import from src.ui.bar)."""

    def test_status_bar_init_defaults(self):
        """Test StatusBar initialization with defaults."""
        from src.ui.bar import StatusBar

        bar = StatusBar()
        assert bar.position == "bottom"
        assert bar.interval == 1.0
        assert bar.compact is False
        assert bar.sections == ["identity", "git", "agents", "tests"]
        assert bar._running is False

    def test_status_bar_init_custom(self):
        """Test StatusBar initialization with custom values."""
        from src.ui.bar import StatusBar

        bar = StatusBar(position="top", interval=0.5, compact=True, sections=["identity"])
        assert bar.position == "top"
        assert bar.interval == 0.5
        assert bar.compact is True
        assert bar.sections == ["identity"]

    def test_status_bar_get_bar_row_top(self):
        """Test bar row calculation for top position."""
        from src.ui.bar import StatusBar

        bar = StatusBar(position="top")
        row = bar._get_bar_row()
        assert row == 1

    def test_status_bar_cleanup(self):
        """Test that cleanup clears the bar line without error."""
        from src.ui.bar import StatusBar

        bar = StatusBar(position="bottom")
        # Call cleanup - should not raise
        bar._cleanup()


class TestEmitPromptCode:
    """Tests for emit_prompt_code function."""

    def test_emits_output(self, capsys):
        """Test that emit_prompt_code produces output."""
        from src.ui.bar import emit_prompt_code

        emit_prompt_code(quiet=False)
        captured = capsys.readouterr()

        # Should have produced some output
        assert len(captured.out) > 0

    def test_quiet_mode_no_output(self, capsys):
        """Test that quiet mode produces no output."""
        from src.ui.bar import emit_prompt_code

        emit_prompt_code(quiet=True)
        captured = capsys.readouterr()

        assert captured.out == ""

    def test_powershell_emits_prompt_function(self, capsys):
        """Test PowerShell target emits a valid prompt function."""
        from src.ui.bar import emit_prompt_code

        emit_prompt_code(shell="powershell")
        captured = capsys.readouterr()

        assert "function prompt" in captured.out

    def test_bash_emits_ps1(self, capsys):
        """Test bash target emits PS1 assignment."""
        from src.ui.bar import emit_prompt_code

        emit_prompt_code(shell="bash")
        captured = capsys.readouterr()

        assert "PS1=" in captured.out

    def test_fish_emits_fish_prompt_function(self, capsys):
        """Test fish target emits a fish_prompt function."""
        from src.ui.bar import emit_prompt_code

        emit_prompt_code(shell="fish")
        captured = capsys.readouterr()

        assert "function fish_prompt" in captured.out


class TestRunBar:
    """Tests for run_bar function."""

    def test_creates_status_bar(self):
        """Test that run_bar creates a StatusBar instance."""
        from src.ui.bar import StatusBar, run_bar

        # Mock the run method to prevent blocking
        with patch.object(StatusBar, "run"):
            run_bar(position="bottom", interval=1.0, compact=False, sections=None)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
