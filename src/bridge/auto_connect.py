"""Auto-discovery and configuration injector for AI coding agents.

Supports:
- Claude Code / Claude Desktop
- Cursor / VS Code
- OpenCode / Codex
- Hermes / OpenClaw / DeepSeek (via universal runner scripts)
- Windsurf (via Windsurf IDE MCP config)
- Zed (via .zed/mcp.json)
- Continue (via .continue/config.json / Continue.yaml)
- Aider (via aider-project config files)
"""

from __future__ import annotations

import datetime
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

try:
    import yaml  # type: ignore[import-untyped]

    YAML_AVAILABLE = True
except ImportError:
    YAML_AVAILABLE = False


def get_default_paths() -> tuple[str, str]:
    py_path = sys.executable
    repo_root = Path(__file__).resolve().parent.parent.parent
    cli_path = str(repo_root / "src" / "cli" / "jelly.py")
    return py_path, cli_path


def get_agent_config_targets() -> dict[str, list[Path]]:
    home = Path.home()
    appdata = Path(os.environ.get("APPDATA", str(home / "AppData" / "Roaming")))

    return {
        "claude": [
            home / ".claude.json",
            appdata / "Claude" / "claude_desktop_config.json",
            home / ".config" / "claude" / "claude_desktop_config.json",
        ],
        "cursor": [
            home / ".cursor" / "mcp.json",
            appdata / "Cursor" / "User" / "globalStorage" / "mcp.json",
        ],
        "opencode": [
            home / ".config" / "opencode" / "mcp.json",
            home / ".opencode" / "mcp.json",
        ],
        "windsurf": [
            home / ".windsurf" / "mcp.json",
            appdata / "Windsurf" / "mcp.json",
        ],
        "zed": [
            home / ".zed" / "mcp.json",
            appdata / "Zed" / "mcp.json",
        ],
        "continue": [
            home / ".continue" / "config.json",
            home / ".continue" / "Continue.yaml",
            home / ".zed" / "extensions" / "continue" / "config.json",
        ],
        "aider": [
            home / ".aider" / "config.json",
            Path.cwd() / ".aider" / "config.json",
            Path.cwd() / "aider_config.json",
            Path.cwd() / ".aider.conf",
        ],
    }


def backup_file(path: Path) -> Path | None:
    if not path.exists():
        return None
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    bak_path = path.parent / f"{path.name}.bak.{timestamp}"
    shutil.copy2(path, bak_path)
    return bak_path


def get_mcp_server_path() -> str:
    return str(Path(__file__).resolve().parent / "mcp_server.py")


def generate_mcp_entry(python_path: str, cli_path: str) -> dict[str, Any]:
    return {
        "command": python_path,
        "args": [get_mcp_server_path()],
    }


def inject_mcp_into_json(
    file_path: Path, python_path: str, cli_path: str
) -> tuple[bool, str, Path | None]:
    bak = backup_file(file_path) if file_path.exists() else None
    data: dict[str, Any] = {}

    if file_path.exists():
        try:
            with open(file_path, encoding="utf-8") as f:
                content = f.read().strip()
                if content:
                    data = json.loads(content)
        except Exception:
            data = {}

    container_key = "mcpServers" if "mcpServers" in data or "servers" not in data else "servers"
    if container_key not in data or not isinstance(data[container_key], dict):
        data[container_key] = {}

    data[container_key]["jellyfish"] = generate_mcp_entry(python_path, cli_path)

    file_path.parent.mkdir(parents=True, exist_ok=True)
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

    return True, f"Injected into {file_path}", bak


def inject_mcp_into_yaml(
    file_path: Path, python_path: str, cli_path: str
) -> tuple[bool, str, Path | None]:
    if not YAML_AVAILABLE:
        return False, "PyYAML not installed. Run: pip install pyyaml", None

    bak = backup_file(file_path) if file_path.exists() else None
    data: dict[str, Any] = {}

    if file_path.exists():
        try:
            with open(file_path, encoding="utf-8") as f:
                content = f.read().strip()
                if content:
                    if file_path.suffix in (".yaml", ".yml"):
                        data = yaml.safe_load(content) or {}
                    else:
                        data = json.loads(content)
        except Exception:
            data = {}

    if not isinstance(data, dict):
        data = {}

    if "mcpServers" not in data or not isinstance(data.get("mcpServers"), dict):
        data["mcpServers"] = {}

    data["mcpServers"]["jellyfish"] = generate_mcp_entry(python_path, cli_path)

    file_path.parent.mkdir(parents=True, exist_ok=True)
    with open(file_path, "w", encoding="utf-8") as f:
        if file_path.suffix in (".yaml", ".yml"):
            yaml.dump(data, f, default_flow_style=False, sort_keys=False)
        else:
            json.dump(data, f, indent=2)

    return True, f"Injected into {file_path}", bak


def remove_mcp_from_json(file_path: Path) -> tuple[bool, str, Path | None]:
    if not file_path.exists():
        return False, "Config file does not exist", None

    bak = backup_file(file_path)
    try:
        with open(file_path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return False, "Failed to parse JSON file", None

    removed = False
    for key in ("mcpServers", "servers"):
        if key in data and isinstance(data[key], dict) and "jellyfish" in data[key]:
            del data[key]["jellyfish"]
            removed = True

    if not removed:
        return False, "No jellyfish entry found in config", None

    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

    return True, f"Removed jellyfish entry from {file_path}", bak


def remove_mcp_from_yaml(file_path: Path) -> tuple[bool, str, Path | None]:
    if not YAML_AVAILABLE:
        return False, "PyYAML not installed. Run: pip install pyyaml", None

    if not file_path.exists():
        return False, "Config file does not exist", None

    bak = backup_file(file_path)
    try:
        with open(file_path, encoding="utf-8") as f:
            data = yaml.safe_load(f.read()) or {}
    except Exception:
        return False, "Failed to parse YAML file", None

    removed = False
    if isinstance(data, dict):
        for key in ("mcpServers", "servers"):
            if key in data and isinstance(data[key], dict) and "jellyfish" in data[key]:
                del data[key]["jellyfish"]
                removed = True

    if not removed:
        return False, "No jellyfish entry found in config", None

    with open(file_path, "w", encoding="utf-8") as f:
        yaml.dump(data, f, default_flow_style=False, sort_keys=False)

    return True, f"Removed jellyfish entry from {file_path}", bak


def generate_generic_runners(repo_root: Path, python_path: str, cli_path: str) -> tuple[Path, Path]:
    bat_path = repo_root / "mcp_runner.bat"
    sh_path = repo_root / "mcp_runner.sh"

    mcp_server_path = get_mcp_server_path()

    bat_content = f'@echo off\n"{python_path}" "{mcp_server_path}"\n'
    sh_content = f'#!/usr/bin/env bash\nexec "{python_path}" "{mcp_server_path}"\n'

    bat_path.write_text(bat_content, encoding="utf-8")
    sh_path.write_text(sh_content, encoding="utf-8")
    try:
        sh_path.chmod(0o755)
    except Exception:
        pass

    return bat_path, sh_path


def scan_agent_status() -> list[dict[str, Any]]:
    results = []

    for agent, paths in get_agent_config_targets().items():
        found_path = None
        has_jelly = False

        for p in paths:
            if p.exists():
                found_path = p
                try:
                    with open(p, encoding="utf-8") as f:
                        content = f.read().strip()
                        if not content:
                            continue
                        if p.suffix in (".yaml", ".yml") and YAML_AVAILABLE:
                            data = yaml.safe_load(content) or {}
                        else:
                            data = json.loads(content)
                        servers = data.get("mcpServers") or data.get("servers") or {}
                        if "jellyfish" in servers:
                            has_jelly = True
                except Exception:
                    pass
                break

        results.append(
            {
                "agent": agent,
                "installed": found_path is not None,
                "path": str(found_path) if found_path else None,
                "connected": has_jelly,
            }
        )
    return results


def connect_all_agents(repo_root: Path | None = None) -> list[dict[str, Any]]:
    py_path, cli_path = get_default_paths()
    if repo_root is None:
        repo_root = Path(__file__).resolve().parent.parent.parent

    generate_generic_runners(repo_root, py_path, cli_path)

    targets = get_agent_config_targets()
    reports = []

    for agent, paths in targets.items():
        target_path = next((p for p in paths if p.exists()), paths[0])

        if agent in ("continue", "aider") and target_path.suffix in (".yaml", ".yml"):
            ok, msg, bak = inject_mcp_into_yaml(target_path, py_path, cli_path)
        else:
            ok, msg, bak = inject_mcp_into_json(target_path, py_path, cli_path)

        reports.append(
            {
                "agent": agent,
                "success": ok,
                "path": target_path,
                "backup": bak,
                "message": msg,
            }
        )

    return reports


def disconnect_all_agents() -> list[dict[str, Any]]:
    targets = get_agent_config_targets()
    reports = []

    for agent, paths in targets.items():
        for p in paths:
            if p.exists():
                if p.suffix in (".yaml", ".yml"):
                    ok, msg, bak = remove_mcp_from_yaml(p)
                else:
                    ok, msg, bak = remove_mcp_from_json(p)
                reports.append(
                    {
                        "agent": agent,
                        "success": ok,
                        "path": p,
                        "backup": bak,
                        "message": msg,
                    }
                )

    return reports
