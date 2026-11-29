"""CLI Manager for Universal Agent Bridge (`jelly connect` and `jelly disconnect`)."""

from __future__ import annotations

from pathlib import Path

from rich.console import Console
from rich.table import Table

from src.bridge.auto_connect import (
    connect_all_agents,
    disconnect_all_agents,
    generate_generic_runners,
    get_agent_config_targets,
    get_default_paths,
    inject_mcp_into_json,
    remove_mcp_from_json,
    scan_agent_status,
)
from src.ui.palette import Palette

SUPPORTED_AGENTS = [
    "all",
    "status",
    "claude",
    "cursor",
    "opencode",
    "windsurf",
    "zed",
    "continue",
    "aider",
]


def show_bridge_status(console: Console) -> None:
    table = Table(title="Jellyfish World — Agent Bridge (MCP) Status", border_style=Palette.CYAN)
    table.add_column("Agent / Tool", style="bold")
    table.add_column("Config Target", style="dim")
    table.add_column("Status", justify="center")

    statuses = scan_agent_status()
    for s in statuses:
        agent_name = s["agent"].capitalize()
        path_str = str(s["path"]) if s["path"] else "(Not configured yet)"
        if s["connected"]:
            status_badge = "[bold green]CONNECTED[/bold green]"
        elif s["installed"]:
            status_badge = "[yellow]DETECTED (Ready to connect)[/yellow]"
        else:
            status_badge = "[dim]NOT FOUND[/dim]"

        table.add_row(agent_name, path_str, status_badge)

    repo_root = Path(__file__).resolve().parent.parent.parent
    table.add_row(
        "OpenClaw / Hermes / DeepSeek",
        f"{repo_root / 'mcp_runner.bat'} (Universal Stdio)",
        "[bold cyan]AVAILABLE[/bold cyan]",
    )

    console.print(table)


def run_connect(console: Console, target: str = "all") -> None:
    console.print(
        f"[bold cyan]Connecting Jellyfish World to '{target}' agents via MCP...[/bold cyan]\n"
    )
    repo_root = Path(__file__).resolve().parent.parent.parent
    py_path, cli_path = get_default_paths()

    bat, sh = generate_generic_runners(repo_root, py_path, cli_path)
    console.print("[green]✓[/green] Universal runner scripts created for OpenClaw/Hermes/DeepSeek:")
    console.print(f"    - [dim]{bat}[/dim]\n    - [dim]{sh}[/dim]")

    if target.lower() == "all":
        reports = connect_all_agents(repo_root)
        for r in reports:
            agent = r["agent"].capitalize()
            if r["success"]:
                bak_info = f" (Backup: {r['backup'].name})" if r["backup"] else ""
                console.print(
                    f"[green]✓[/green] [bold]{agent}[/bold] connected at: [dim]{r['path']}[/dim]{bak_info}"
                )
            else:
                console.print(f"[yellow]![/yellow] {agent}: {r['message']}")
    elif target.lower() == "status":
        show_bridge_status(console)
        return
    else:
        if target.lower() not in [a for a in SUPPORTED_AGENTS if a != "all"]:
            console.print(
                f"[red]Unknown agent '{target}'. Available: {', '.join(SUPPORTED_AGENTS)}[/red]"
            )
            return

        targets = get_agent_config_targets()
        matched = targets.get(target.lower())
        if not matched:
            console.print(f"[red]No configuration found for agent '{target}'.[/red]")
            return

        target_path = next((p for p in matched if p.exists()), matched[0])

        from src.bridge.auto_connect import YAML_AVAILABLE, inject_mcp_into_yaml

        if target.lower() in ("continue", "aider") and target_path.suffix in (".yaml", ".yml"):
            if not YAML_AVAILABLE:
                console.print(
                    f"[yellow]![/yellow] {target}: PyYAML required for YAML configs. Install with: pip install pyyaml[/yellow]"
                )
                return
            ok, msg, bak = inject_mcp_into_yaml(target_path, py_path, cli_path)
        else:
            ok, msg, bak = inject_mcp_into_json(target_path, py_path, cli_path)

        if ok:
            console.print(
                f"[green]✓[/green] [bold]{target.capitalize()}[/bold] connected at: [dim]{target_path}[/dim]"
            )
        else:
            console.print(f"[red]✗ Failed to connect {target}: {msg}[/red]")

    console.print(
        "\n[bold green]All agents can now call your jellyfish directly via MCP tools![/bold green]"
    )
    console.print(
        "[dim]Tools exposed: jellyfish_status, jellyfish_get_events, jellyfish_subscribe, jellyfish_get_state, jellyfish_get_agent_confidence[/dim]"
    )


def run_disconnect(console: Console, target: str = "all") -> None:
    console.print(f"[yellow]Disconnecting Jellyfish World from '{target}' agents...[/yellow]\n")
    if target.lower() == "all":
        reports = disconnect_all_agents()
        for r in reports:
            agent = r["agent"].capitalize()
            if r["success"]:
                console.print(
                    f"[green]✓[/green] Disconnected from [bold]{agent}[/bold] ([dim]{r['path']}[/dim])"
                )
            else:
                console.print(f"[dim]{agent}: {r['message']}[/dim]")
    else:
        if target.lower() not in [a for a in SUPPORTED_AGENTS if a != "all"]:
            console.print(f"[red]Unknown agent '{target}'.[/red]")
            return

        targets = get_agent_config_targets()
        matched = targets.get(target.lower())
        if not matched:
            console.print(f"[red]No configuration found for agent '{target}'.[/red]")
            return

        for p in matched:
            if p.exists():
                from src.bridge.auto_connect import YAML_AVAILABLE, remove_mcp_from_yaml

                if p.suffix in (".yaml", ".yml"):
                    if not YAML_AVAILABLE:
                        console.print(f"[dim]Skipping {target} - PyYAML not available[/dim]")
                        return
                    ok, msg, _ = remove_mcp_from_yaml(p)
                else:
                    ok, msg, _ = remove_mcp_from_json(p)

                if ok:
                    console.print(
                        f"[green]✓[/green] Disconnected from [bold]{target.capitalize()}[/bold]"
                    )
                    return
        console.print(f"[dim]No active configuration found for {target}.[/dim]")
