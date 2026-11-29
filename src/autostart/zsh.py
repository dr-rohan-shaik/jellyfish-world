"""Zsh-specific autostart script injection for Jellyfish World."""

from __future__ import annotations

import datetime
import shutil
from pathlib import Path

from src.autostart.bash import (
    generate_shell_block,
    has_jellyfish_block,
    inject_block,
    remove_block,
)


def backup_zsh_config(path: Path) -> Path | None:
    """Create timestamped backup of zsh config."""
    if not path.exists():
        return None
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    bak_path = path.parent / f"{path.name}.bak.{timestamp}"
    shutil.copy2(path, bak_path)
    return bak_path


def get_zsh_config_paths() -> list[Path]:
    """Return common zsh configuration file locations."""
    home = Path.home()
    return [
        home / ".zshrc",
        home / ".zprofile",
        home / ".zshenv",
    ]


def locate_zsh_config() -> Path | None:
    """Find existing zsh config."""
    for p in get_zsh_config_paths():
        if p.exists():
            return p
    for p in get_zsh_config_paths():
        if p.suffix == ".zshrc":
            return p
    return get_zsh_config_paths()[0]


def enable_zsh_prompt(python_path: str, cli_path: str) -> tuple[bool, str, Path | None]:
    """Enable jellyfish prompt bar in zsh config."""
    config_path = locate_zsh_config()
    if config_path is None:
        return False, "No zsh config file found", None

    bak = backup_zsh_config(config_path) if config_path.exists() else None
    block = generate_shell_block(python_path, cli_path)
    content = config_path.read_text(encoding="utf-8") if config_path.exists() else ""
    new_content = inject_block(content, block)

    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(new_content, encoding="utf-8")
    return True, f"Injected into {config_path}", bak


def disable_zsh_prompt() -> tuple[bool, str, Path | None]:
    """Disable jellyfish prompt bar from zsh config."""
    config_path = locate_zsh_config()
    if not config_path or not config_path.exists():
        return False, "No zsh config file found", None

    content = config_path.read_text(encoding="utf-8")
    if not has_jellyfish_block(content):
        return False, "No jellyfish block found", None

    bak = backup_zsh_config(config_path)
    new_content = remove_block(content)
    config_path.write_text(new_content, encoding="utf-8")
    return True, "Removed jellyfish prompt block from zsh", bak


def is_zsh_prompt_enabled() -> bool:
    """Check if prompt bar is enabled in zsh config."""
    for p in get_zsh_config_paths():
        if p.exists():
            content = p.read_text(encoding="utf-8")
            if has_jellyfish_block(content):
                return True
    return False
