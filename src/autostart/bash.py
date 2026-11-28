"""Bash/Zsh autostart script injection for Jellyfish World."""
from __future__ import annotations

import datetime
import os
import shutil
from pathlib import Path
from typing import Any


def get_bash_config_paths() -> list[Path]:
    """Return common bash/zsh configuration file locations."""
    home = Path.home()
    return [
        home / ".bashrc",
        home / ".bash_profile",
        home / ".profile",
        home / ".zshrc",
        home / ".zprofile",
    ]


def locate_shell_config() -> Path | None:
    """Find existing shell config or return None."""
    for p in get_bash_config_paths():
        if p.exists():
            return p
    for p in get_bash_config_paths():
        if p.suffix == ".bashrc" or p.suffix == ".zshrc":
            return p
    return get_bash_config_paths()[0]


def has_jellyfish_block(content: str) -> bool:
    """Check if config already has jellyfish prompt block."""
    return "# >>> jellyfish-prompt" in content and "# <<< jellyfish-prompt" in content


def generate_shell_block(python_path: str, cli_path: str) -> str:
    """Generate the shell profile block for prompt bar."""
    py = str(python_path).replace("\\", "/")
    cli = str(cli_path).replace("\\", "/")

    return (
        f"# >>> jellyfish-prompt\n"
        f"# Jellyfish World prompt bar integration\n"
        f"if [ -z \"$JELLY_PROMPT\" ]; then\n"
        f"    export JELLY_PROMPT=1\n"
        f'    eval "$("{py}" "{cli}" prompt --shell bash 2>/dev/null)"\n'
        f"fi\n"
        f"# <<< jellyfish-prompt\n"
    )


def backup_file(path: Path) -> Path | None:
    """Create timestamped backup of config file."""
    if not path.exists():
        return None
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    bak_path = path.parent / f"{path.name}.bak.{timestamp}"
    shutil.copy2(path, bak_path)
    return bak_path


def inject_block(content: str, block: str) -> str:
    """Insert block into config content."""
    if has_jellyfish_block(content):
        before = content.split("# >>> jellyfish-prompt")[0].rstrip()
        after = content.split("# <<< jellyfish-prompt")[1].lstrip()
        return f"{before}\n\n{block}\n{after}".strip() + "\n"
    sep = "\n\n" if content.strip() else ""
    return content.rstrip() + sep + "\n" + block


def remove_block(content: str) -> str:
    """Remove jellyfish block from config."""
    if not has_jellyfish_block(content):
        return content
    before = content.split("# >>> jellyfish-prompt")[0].rstrip()
    after = content.split("# <<< jellyfish-prompt")[1].lstrip()
    if before and after:
        return f"{before}\n\n{after}".strip() + "\n"
    elif before:
        return before.strip() + "\n"
    elif after:
        return after.strip() + "\n"
    return ""


def enable_shell_prompt(python_path: str, cli_path: str) -> tuple[bool, str, Path | None]:
    """Enable jellyfish prompt bar in shell config."""
    config_path = locate_shell_config()
    if config_path is None:
        return False, "No shell config file found", None

    bak = backup_file(config_path)
    block = generate_shell_block(python_path, cli_path)
    content = config_path.read_text(encoding="utf-8") if config_path.exists() else ""
    new_content = inject_block(content, block)

    config_path.write_text(new_content, encoding="utf-8")
    return True, f"Injected into {config_path}", bak


def disable_shell_prompt() -> tuple[bool, str, Path | None]:
    """Disable jellyfish prompt bar from shell config."""
    config_path = locate_shell_config()
    if not config_path or not config_path.exists():
        return False, "No shell config file found", None

    content = config_path.read_text(encoding="utf-8")
    if not has_jellyfish_block(content):
        return False, "No jellyfish block found", None

    bak = backup_file(config_path)
    new_content = remove_block(content)
    config_path.write_text(new_content, encoding="utf-8")
    return True, "Removed jellyfish prompt block", bak


def is_shell_prompt_enabled() -> bool:
    """Check if prompt bar is enabled in any shell config."""
    for p in get_bash_config_paths():
        if p.exists():
            content = p.read_text(encoding="utf-8")
            if has_jellyfish_block(content):
                return True
    return False