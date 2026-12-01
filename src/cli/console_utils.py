"""Console utilities for cross-platform Unicode handling."""

from __future__ import annotations

import os
import sys
from typing import TYPE_CHECKING

from rich.console import Console

if TYPE_CHECKING:
    from rich.theme import Theme


def _console_supports_utf8() -> bool:
    """Check if the current console supports UTF-8 output."""
    # On Windows, check if we're in a modern terminal (WT, ConEmu, etc.) with UTF-8
    if sys.platform == "win32":
        # Windows Terminal, ConEmu, etc. typically set these
        if os.environ.get("WT_SESSION") or os.environ.get("ConEmuANSI") == "ON":
            return True
        # Check for explicit UTF-8 code page
        try:
            import ctypes

            return bool(ctypes.windll.kernel32.GetConsoleOutputCP() == 65001)
        except Exception:
            return False
    # Unix-like: generally UTF-8 capable
    return True


def get_console(
    *,
    force_ascii: bool = False,
    theme: Theme | None = None,
) -> Console:
    """Create a Console with appropriate encoding for the platform.

    Args:
        force_ascii: Force ASCII-only output (no emoji/Unicode)
        theme: Optional Rich theme

    Returns:
        Console instance configured for the current platform
    """
    if force_ascii or not _console_supports_utf8():
        # Use ASCII-safe console: strip emoji, use text alternatives
        return Console(
            theme=theme,
            force_terminal=True,
            force_jupyter=False,
            legacy_windows=not _console_supports_utf8(),
        )

    # UTF-8 capable: use standard console with UTF-8 encoding
    return Console(
        theme=theme,
        force_terminal=True,
        force_jupyter=False,
    )


# ASCII-safe glyph replacements for common emoji
ASCII_GLYPHS = {
    "🪼": "[jelly]",
    "✨": "*",
    "🌊": "~",
    "🧠": "[brain]",
    "🔴": "[red]",
    "🟢": "[green]",
    "🟡": "[yellow]",
    "🔵": "[blue]",
    "❌": "[X]",
    "✅": "[OK]",
    "⚠️": "[!]",
    "🤖": "[bot]",
    "💡": "[idea]",
    "🐛": "[bug]",
    "🔧": "[tool]",
    "📦": "[pkg]",
    "🔄": "[sync]",
    "🎯": "[target]",
    "📊": "[chart]",
    "📝": "[note]",
    "🎨": "[art]",
    "⚡": "[zap]",
    "🚀": "[rocket]",
    "💚": "[heart]",
    "💙": "[heart]",
    "💜": "[heart]",
    "🧡": "[heart]",
    "💛": "[heart]",
    "❤️": "[heart]",
    "🖤": "[heart]",
    "🤍": "[heart]",
    "★": "*",
    "☆": "*",
    "♥": "<3",
    "♦": "<>",
    "♣": "[]",
    "♠": "[]",
}


def strip_emoji(text: str, force: bool = False) -> str:
    """Replace emoji with ASCII alternatives.

    Args:
        text: Input text possibly containing emoji
        force: Force replacement even if console supports UTF-8

    Returns:
        Text with emoji replaced by ASCII alternatives
    """
    if not force and _console_supports_utf8():
        return text
    result = text
    for emoji, replacement in ASCII_GLYPHS.items():
        result = result.replace(emoji, replacement)
    return result
