"""Autostart manager orchestrating PowerShell, Bash, Zsh, and Fish configurations.

Implements:
- jelly autostart status
- jelly autostart on [--yes]
- jelly autostart off [--yes]
- jelly prompt --shell bash|zsh|fish|auto --enable/--disable
"""

from __future__ import annotations

import sys
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from src.autostart.bash import (
    disable_shell_prompt,
    enable_shell_prompt,
    get_bash_config_paths,
)
from src.autostart.fish import disable_fish_prompt, enable_fish_prompt, is_fish_prompt_enabled
from src.autostart.powershell import (
    apply_powershell_autostart,
    generate_powershell_block,
    locate_active_profile,
    remove_powershell_autostart,
)
from src.autostart.powershell import (
    has_jellyfish_block as has_ps_block,
)
from src.autostart.zsh import disable_zsh_prompt, enable_zsh_prompt, is_zsh_prompt_enabled
from src.ui.palette import Palette


def get_default_paths() -> tuple[str, str]:
    py_path = sys.executable
    repo_root = Path(__file__).resolve().parent.parent.parent
    cli_path = str(repo_root / "src" / "cli" / "jelly.py")
    return py_path, cli_path


def show_status(console: Console) -> None:
    table = Table(title="Jellyfish World — Terminal Autostart Status", border_style=Palette.CYAN)
    table.add_column("Shell", style="bold")
    table.add_column("Target Location", style="dim")
    table.add_column("Status", justify="center")

    ps_profile = locate_active_profile()
    ps_active = False
    if ps_profile.exists():
        content = ps_profile.read_text(encoding="utf-8")
        ps_active = has_ps_block(content)
    ps_status = "[bold green]ENABLED[/bold green]" if ps_active else "[dim red]DISABLED[/dim red]"
    table.add_row("PowerShell", str(ps_profile), ps_status)

    zsh_active = is_zsh_prompt_enabled()
    zsh_path = next(iter(get_bash_config_paths())) if get_bash_config_paths() else "~/.zshrc"
    zsh_status = "[bold green]ENABLED[/bold green]" if zsh_active else "[dim red]DISABLED[/dim red]"
    table.add_row("Zsh (~/.zshrc)", str(zsh_path), zsh_status)

    fish_active = is_fish_prompt_enabled()
    fish_path = str(Path.home() / ".config" / "fish" / "config.fish")
    fish_status = (
        "[bold green]ENABLED[/bold green]" if fish_active else "[dim red]DISABLED[/dim red]"
    )
    table.add_row("Fish", fish_path, fish_status)

    console.print(table)


def enable_autostart(console: Console, assume_yes: bool = False) -> bool:
    py_path, cli_path = get_default_paths()
    ps_profile = locate_active_profile()
    ps_block = generate_powershell_block(py_path, cli_path)

    console.print(
        Panel(
            f"[bold cyan]Planned Changes for Terminal Autostart:[/bold cyan]\n\n"
            f"[bold]PowerShell Profile:[/bold] {ps_profile}\n"
            f"[dim]Will create a timestamped backup copy before modifying.[/dim]\n"
            f"Block to insert:\n[green]{ps_block.strip()}[/green]",
            title="Autostart Confirmation Preview",
            border_style=Palette.GOLD,
        )
    )

    if not assume_yes:
        confirm = (
            input("\nDo you want to apply these changes? (type 'yes' to confirm): ").strip().lower()
        )
        if confirm != "yes":
            console.print("[yellow]Operation cancelled by user. No files were modified.[/yellow]")
            return False

    success_ps, _, bak_ps = apply_powershell_autostart(ps_profile, py_path, cli_path)
    if success_ps:
        console.print(
            f"[green]✓[/green] PowerShell profile updated. Backup saved to: [dim]{bak_ps}[/dim]"
        )
    else:
        console.print("[red]✗[/red] Failed to update PowerShell profile.")

    console.print("\n[bold cyan]Terminal autostart enabled successfully![/bold cyan]")
    return True


def disable_autostart(console: Console, assume_yes: bool = False) -> bool:
    ps_profile = locate_active_profile()

    console.print(
        Panel(
            f"[bold cyan]Planned Removal of Terminal Autostart:[/bold cyan]\n\n"
            f"[bold]PowerShell Profile:[/bold] {ps_profile}\n"
            f"Will remove block between '# >>> jellyfish' and '# <<< jellyfish'.\n"
            f"A timestamped backup copy will be created.",
            title="Autostart Removal Preview",
            border_style=Palette.GOLD,
        )
    )

    if not assume_yes:
        confirm = (
            input("\nDo you want to proceed with removal? (type 'yes' to confirm): ")
            .strip()
            .lower()
        )
        if confirm != "yes":
            console.print("[yellow]Operation cancelled by user. No changes made.[/yellow]")
            return False

    if ps_profile.exists():
        success_ps, _, bak_ps = remove_powershell_autostart(ps_profile)
        if success_ps:
            console.print(
                f"[green]✓[/green] Removed jellyfish block from PowerShell profile. Backup: [dim]{bak_ps}[/dim]"
            )
        else:
            console.print("[dim]PowerShell profile had no active jellyfish block.[/dim]")

    console.print("\n[bold cyan]Terminal autostart disabled.[/bold cyan]")
    return True


def enable_shell_prompt_integration(shell: str, assume_yes: bool = False) -> tuple[bool, str]:
    py_path, cli_path = get_default_paths()

    if shell in ("bash", "auto"):
        success, msg, bak = enable_shell_prompt(py_path, cli_path)
        if success:
            return True, f"[green]✓[/green] Bash/Zsh prompt integration enabled. [dim]{msg}[/dim]"
        return False, f"[red]✗[/red] {msg}"

    elif shell == "zsh":
        success, msg, bak = enable_zsh_prompt(py_path, cli_path)
        if success:
            return True, f"[green]✓[/green] Zsh prompt integration enabled. [dim]{msg}[/dim]"
        return False, f"[red]✗[/red] {msg}"

    elif shell == "fish":
        success, msg, bak = enable_fish_prompt(py_path, cli_path)
        if success:
            return True, f"[green]✓[/green] Fish prompt integration enabled. [dim]{msg}[/dim]"
        return False, f"[red]✗[/red] {msg}"

    return False, f"Unknown shell: {shell}"


def disable_shell_prompt_integration(shell: str) -> tuple[bool, str]:
    if shell in ("bash", "auto"):
        success, msg, bak = disable_shell_prompt()
        if success:
            return True, f"[green]✓[/green] {msg}"
        return False, f"[red]✗[/red] {msg}"

    elif shell == "zsh":
        success, msg, bak = disable_zsh_prompt()
        if success:
            return True, f"[green]✓[/green] {msg}"
        return False, f"[red]✗[/red] {msg}"

    elif shell == "fish":
        success, msg, bak = disable_fish_prompt()
        if success:
            return True, f"[green]✓[/green] {msg}"
        return False, f"[red]✗[/red] {msg}"

    return False, f"Unknown shell: {shell}"
