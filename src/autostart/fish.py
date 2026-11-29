"""Fish shell autostart script injection for Jellyfish World."""

from __future__ import annotations

import datetime
import shutil
from pathlib import Path

from src.autostart.bash import (
    has_jellyfish_block,
    inject_block,
    remove_block,
)


def backup_file(path: Path) -> Path | None:
    """Create timestamped backup of config file."""
    if not path.exists():
        return None
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    bak_path = path.parent / f"{path.name}.bak.{timestamp}"
    shutil.copy2(path, bak_path)
    return bak_path


def get_fish_config_paths() -> list[Path]:
    """Return common fish configuration file locations."""
    home = Path.home()
    fish_dir = home / ".config" / "fish"
    return [
        fish_dir / "config.fish",
        fish_dir / "fish_variables",
        home / ".fishrc",
    ]


def locate_fish_config() -> Path | None:
    """Find existing fish config."""
    for p in get_fish_config_paths():
        if p.exists():
            return p
    fish_dir = Path.home() / ".config" / "fish"
    if fish_dir.exists():
        return fish_dir / "config.fish"
    return fish_dir / "config.fish"


def enable_fish_prompt(python_path: str, cli_path: str) -> tuple[bool, str, Path | None]:
    """Enable jellyfish prompt bar in fish config."""
    config_path = locate_fish_config()
    if config_path is None:
        return False, "No fish config file found", None

    bak = backup_file(config_path) if config_path.exists() else None
    block = _generate_fish_block(python_path, cli_path)
    content = config_path.read_text(encoding="utf-8") if config_path.exists() else ""
    new_content = inject_block(content, block)

    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(new_content, encoding="utf-8")
    return True, f"Injected into {config_path}", bak


def _generate_fish_block(python_path: str, cli_path: str) -> str:
    """Generate fish-compatible prompt block."""
    py = str(python_path).replace("\\", "/")
    cli = str(cli_path).replace("\\", "/")

    return (
        f"# >>> jellyfish-prompt\n"
        f"# Jellyfish World prompt bar integration for Fish shell\n"
        f"if not set -q JELLY_PROMPT\n"
        f"    set -g JELLY_PROMPT 1\n"
        f"    {py} {cli} prompt --shell fish 2>/dev/null | source\n"
        f"end\n"
        f"# <<< jellyfish-prompt\n"
    )


def disable_fish_prompt() -> tuple[bool, str, Path | None]:
    """Disable jellyfish prompt bar from fish config."""
    config_path = locate_fish_config()
    if not config_path or not config_path.exists():
        return False, "No fish config file found", None

    content = config_path.read_text(encoding="utf-8")
    if not has_jellyfish_block(content):
        return False, "No jellyfish block found", None

    bak = backup_file(config_path)
    new_content = remove_block(content)
    config_path.write_text(new_content, encoding="utf-8")
    return True, "Removed jellyfish prompt block from fish", bak


def is_fish_prompt_enabled() -> bool:
    """Check if prompt bar is enabled in fish config."""
    for p in get_fish_config_paths():
        if p.exists():
            content = p.read_text(encoding="utf-8")
            if has_jellyfish_block(content):
                return True
    return False
