#!/usr/bin/env python3
"""Main CLI for Jellyfish World (`jelly`).

Commands:
- `jelly connect`: Connect jellyfish to external AI coding agents
- `jelly disconnect`: Disconnect jellyfish from external AI coding agents
- `jelly autostart`: Manage terminal startup integration
- `jelly login`: Login with Google OAuth to register with registry server
- `jelly logout`: Clear local credentials
- `jelly whoami`: Show current user info
- `jelly sync`: Push/pull state to/from registry server
- `jelly decide`: Get an offline ML-based decision from Jev engine
"""

from __future__ import annotations

import argparse
import sys

from rich.panel import Panel
from rich.table import Table

from src.cli.console_utils import get_console, strip_emoji
from src.ui.palette import get_theme


def handle_login(args: argparse.Namespace) -> int:
    """Handle login command."""
    from src.auth.flow import initiate_oauth

    console = get_console()

    print(strip_emoji("[cyan]🌊 Jellyfish Registration[/cyan]"))
    print("Opening Google OAuth for registry server...")
    print()

    try:
        result = initiate_oauth(jellyfish_name=args.name, oauth_url=args.url)

        console.print(
            Panel(
                f"[bold]Step 1: Authorization[/bold]\n"
                f"Click the link or copy into browser:\n\n"
                f"[blue underline]{result['auth_url']}[/]\n\n"
                f"After authenticating with Google, the registry will respond.\n"
                f"Then use 'jelly sync' to complete registration.",
                title="Jellyfish Login",
                border_style="cyan",
            )
        )

        return 0
    except Exception as e:
        console.print(strip_emoji(f"[red]❌ Login failed: {e}[/red]"))
        return 1


def handle_logout(args: argparse.Namespace) -> int:
    """Handle logout command."""
    from src.auth.config import clear_config
    from src.bootstrap import ensure_project_root_on_path

    ensure_project_root_on_path()

    console = get_console()

    if args.yes or console.input("Clear local credentials? [y/N] ").lower() == "y":
        clear_config()
        console.print(strip_emoji("[green]✅ Logged out successfully[/green]"))
        return 0
    return 0


def handle_whoami(args: argparse.Namespace) -> int:
    """Handle whoami command."""

    from src.auth.config import load_config

    console = get_console()

    config = load_config()

    if not config.is_authenticated:
        console.print(strip_emoji("[yellow]🤖 Not registered[/yellow]"))
        console.print("  Run 'jelly login' to register with a registry server.")
        return 0

    print()
    table = Table(title="Jellyfish Identity", show_header=False)
    table.add_row("[bold]Jellyfish Name:[/bold]", f"[cyan]{config.jellyfish_name}[/cyan]")
    table.add_row("[bold]Birth Number:[/bold]", f"[magenta]#{config.number}[/magenta]")
    table.add_row(
        "[bold]Founder:[/bold]",
        strip_emoji("[green]Yes★[/green]") if config.is_founder else "[dim]No[/dim]",
    )
    table.add_row("[bold]Registry:[/bold]", config.registry_url)
    table.add_row("[bold]Last Sync:[/bold]", config.last_sync or "[dim]never[/dim]")
    console.print(table)
    return 0


def handle_sync(args: argparse.Namespace) -> int:
    """Handle sync command."""
    import json

    from src.auth.config import load_config
    from src.auth.sync import sync_pull, sync_push

    console = get_console()
    config = load_config()

    if not config.is_authenticated:
        console.print(strip_emoji("[red]❌ Not authenticated. Run 'jelly login' first.[/red]"))
        return 1

    console.print(strip_emoji("[cyan]🔄 Syncing with registry...[/cyan]"))

    try:
        if args.direction == "push":
            from src.bridge.mcp_server import STATE

            result = sync_push(state=STATE.copy())
        else:
            result = sync_pull()

        if result.get("success"):
            console.print(strip_emoji("[green]✅ Sync completed[/green]"))
            if "state" in result:
                console.print(json.dumps(result["state"], indent=2))
        else:
            console.print(
                strip_emoji(f"[red]❌ Sync failed: {result.get('error', 'Unknown error')}[/red]")
            )
            return 1

        return 0
    except Exception as e:
        console.print(strip_emoji(f"[red]❌ Sync error: {e}[/red]"))
        return 1


def handle_decide(args: argparse.Namespace) -> int:
    """Handle decide command - Jev-style typed decisions."""
    from rich.panel import Panel

    from src.ai.decision_engine import decide_offline
    from src.ai.types import DecisionType

    console = get_console()

    try:
        decision_type = DecisionType(args.type)
    except ValueError:
        console.print(strip_emoji(f"[red]❌ Invalid decision type: {args.type}[/red]"))
        console.print("Valid types: choice, bool, score, enum")
        return 1

    # Build options from args if provided
    options = args.options if args.options else None

    # Show context if provided
    context = args.context or "Make a decision about what to do"

    console.print(strip_emoji(f"\n[cyan]🧠 Asking: {context}[/cyan]\n"))

    try:
        result = decide_offline(
            decision_type=decision_type,
            context=context,
            options=options,
            model_backend=args.backend,
        )

        # Display result based on decision type
        conf_pct = result.confidence * 100
        border = (
            "green" if result.confidence >= 0.8 else "yellow" if result.confidence >= 0.6 else "red"
        )

        if decision_type == DecisionType.CHOICE:
            choice_val = result.choice or ""
            console.print(
                Panel(
                    f"[bold green]{choice_val}[/bold green]\n\n"
                    f"[dim]{strip_emoji(result.explanation or '')}[/dim]\n"
                    f"[dim]confidence: {conf_pct:.0f}% | backend: {result.model_backend}[/dim]",
                    title=f"Choice ({conf_pct:.0f}% confidence)",
                    border_style=border,
                )
            )
        elif decision_type == DecisionType.BOOL:
            decision_val = bool(result.decision)
            msg = "Yes" if decision_val else "No"
            console.print(
                Panel(
                    f"[bold green]{msg}[/bold green]\n\n"
                    f"[dim]{strip_emoji(result.explanation or '')}[/dim]\n"
                    f"[dim]confidence: {conf_pct:.0f}% | backend: {result.model_backend}[/dim]",
                    title=f"Decision ({conf_pct:.0f}% confidence)",
                    border_style=border,
                )
            )
        elif decision_type == DecisionType.SCORE:
            score_val = result.score or 0.0
            console.print(
                Panel(
                    f"[bold cyan]{score_val:.1%}[/bold cyan]\n\n"
                    f"[dim]{strip_emoji(result.explanation or '')}[/dim]\n"
                    f"[dim]confidence: {conf_pct:.0f}% | backend: {result.model_backend}[/dim]",
                    title=f"Score ({conf_pct:.0f}% confidence)",
                    border_style=border,
                )
            )
        else:  # enum
            value_val = result.value or ""
            console.print(
                Panel(
                    f"[bold magenta]{value_val}[/bold magenta]\n\n"
                    f"[dim]{strip_emoji(result.explanation or '')}[/dim]\n"
                    f"[dim]confidence: {conf_pct:.0f}% | backend: {result.model_backend}[/dim]",
                    title=f"Enum ({conf_pct:.0f}% confidence)",
                    border_style=border,
                )
            )

        return 0
    except Exception as e:
        console.print(strip_emoji(f"[red]❌ Decision failed: {e}[/red]"))
        return 1


def main():
    parser = argparse.ArgumentParser(
        prog="jelly",
        description="Jellyfish World — Terminal Companion & Agent Bridge",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # connect command
    connect_p = subparsers.add_parser(
        "connect", help="Connect jellyfish to external AI coding agents"
    )
    connect_p.add_argument(
        "target",
        nargs="?",
        default="all",
        choices=[
            "all",
            "status",
            "claude",
            "cursor",
            "opencode",
            "windsurf",
            "zed",
            "continue",
            "aider",
        ],
        help="Agent to connect",
    )

    # disconnect command
    disconnect_p = subparsers.add_parser(
        "disconnect", help="Disconnect jellyfish from external AI coding agents"
    )
    disconnect_p.add_argument(
        "target",
        nargs="?",
        default="all",
        choices=["all", "claude", "cursor", "opencode", "windsurf", "zed", "continue", "aider"],
        help="Agent to disconnect",
    )

    # autostart command
    autostart_p = subparsers.add_parser("autostart", help="Manage terminal startup integration")
    autostart_p.add_argument("action", choices=["on", "off", "status"], help="Action to perform")
    autostart_p.add_argument("--yes", "-y", action="store_true", help="Skip confirmation prompts")

    # login command (new)
    login_p = subparsers.add_parser(
        "login", help="Login with Google OAuth to register with registry server"
    )
    login_p.add_argument(
        "--name", "-n", default="Aurelia", help="Your chosen jellyfish name (default: Aurelia)"
    )
    login_p.add_argument("--url", "-u", default="http://localhost:8000", help="Registry server URL")

    # logout command (new)
    logout_p = subparsers.add_parser("logout", help="Clear local credentials")
    logout_p.add_argument("--yes", "-y", action="store_true", help="Skip confirmation prompts")

    # whoami command (new)
    subparsers.add_parser("whoami", help="Show current user info")

    # sync command (new)
    sync_p = subparsers.add_parser("sync", help="Push/pull state to/from registry server")
    sync_p.add_argument(
        "direction", nargs="?", default="pull", choices=["push", "pull"], help="Sync direction"
    )
    sync_p.add_argument("--yes", "-y", action="store_true", help="Auto-confirm")

    # decide command (new)
    decide_p = subparsers.add_parser(
        "decide", help="Get an offline ML-based decision from Jev engine"
    )
    decide_p.add_argument(
        "type",
        nargs="?",
        default="choice",
        choices=["choice", "bool", "score", "enum"],
        help="Decision type (default: choice)",
    )
    decide_p.add_argument("--context", "-c", help="Decision context/query")
    decide_p.add_argument("--options", "-o", nargs="+", help="Available options (for choice type)")
    decide_p.add_argument(
        "--backend",
        "-b",
        default="auto",
        choices=["auto", "onnx", "heuristic", "cactus_mlx", "cactus_compute"],
        help="Model backend to use (default: auto)",
    )

    # prompt command - persistent terminal status bar
    prompt_p = subparsers.add_parser("prompt", help="Emit prompt bar shell code for PS1/PROMPT")
    prompt_p.add_argument("--compact", action="store_true", help="Compact single-line output")
    prompt_p.add_argument(
        "--position",
        choices=["top", "bottom"],
        default="bottom",
        help="Bar position (default: bottom)",
    )
    prompt_p.add_argument(
        "--sections", type=str, help="Comma-separated sections: identity,git,agents"
    )
    prompt_p.add_argument(
        "--quiet", action="store_true", help="Suppress all output, just exit codes"
    )
    prompt_p.add_argument("--interval", type=float, default=1.0, help="Update interval in seconds")
    prompt_p.add_argument(
        "--shell",
        choices=["auto", "powershell", "bash", "zsh", "fish"],
        default="auto",
        help="Target shell for emitted code (default: auto)",
    )

    # ws command - start WebSocket server
    ws_p = subparsers.add_parser("ws", help="Start WebSocket server for real-time events")
    ws_p.add_argument(
        "--host", type=str, default="127.0.0.1", help="Server host (default: 127.0.0.1)"
    )
    ws_p.add_argument("--port", type=int, default=8765, help="Server port (default: 8765)")

    # bar command - legacy name for prompt
    bar_p = subparsers.add_parser("bar", help="Legacy: same as 'prompt'")
    bar_p.add_argument(
        "--position",
        choices=["top", "bottom"],
        default="bottom",
        help="Bar position (default: bottom)",
    )
    bar_p.add_argument(
        "--interval", type=float, default=1.0, help="Update interval in seconds (default: 1.0)"
    )
    bar_p.add_argument("--compact", action="store_true", help="Compact single-line mode")
    bar_p.add_argument(
        "--sections", type=str, help="Comma-separated sections: identity,git,agents,tests"
    )

    args = parser.parse_args()
    console = get_console(theme=get_theme())

    if args.command == "connect":
        from src.bridge.manager import run_connect, show_bridge_status

        if args.target == "status":
            show_bridge_status(console)
        else:
            run_connect(console, target=args.target)

    elif args.command == "disconnect":
        from src.bridge.manager import run_disconnect

        run_disconnect(console, target=args.target)

    elif args.command == "autostart":
        from src.autostart.manager import disable_autostart, enable_autostart, show_status

        if args.action == "status":
            show_status(console)
        elif args.action == "on":
            enable_autostart(console, assume_yes=args.yes)
        elif args.action == "off":
            disable_autostart(console, assume_yes=args.yes)

    # New identity commands
    elif args.command == "login":
        sys.exit(handle_login(args))

    elif args.command == "logout":
        sys.exit(handle_logout(args))

    elif args.command == "whoami":
        sys.exit(handle_whoami(args))

    elif args.command == "sync":
        sys.exit(handle_sync(args))

    elif args.command == "decide":
        sys.exit(handle_decide(args))

    elif args.command == "prompt":
        from src.ui.bar import emit_prompt_code

        sections = None
        if args.sections:
            sections = [s.strip() for s in args.sections.split(",")]
        emit_prompt_code(
            compact=args.compact,
            position=args.position,
            sections=sections,
            quiet=args.quiet,
            interval=args.interval,
            shell=args.shell,
        )

    elif args.command == "ws":
        import asyncio

        from src.bridge.ws_server import run_websocket_server

        asyncio.run(run_websocket_server(host=args.host, port=args.port))

    elif args.command == "bar":
        from src.ui.bar import run_bar

        sections = None
        if args.sections:
            sections = [s.strip() for s in args.sections.split(",")]
        run_bar(
            position=args.position,
            interval=args.interval,
            compact=args.compact,
            sections=sections,
        )

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
