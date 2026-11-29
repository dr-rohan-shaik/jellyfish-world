#!/usr/bin/env python3
"""Main CLI for Jellyfish World (`jelly`).

Commands:
- `jelly connect`: Connect jellyfish to external AI coding agents
- `jelly disconnect`: Disconnect jellyfish from external AI coding agents
- `jelly autostart`: Manage terminal startup integration
"""

from __future__ import annotations

import argparse

from rich.console import Console

from src.ui.palette import get_theme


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
    console = Console(theme=get_theme())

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
