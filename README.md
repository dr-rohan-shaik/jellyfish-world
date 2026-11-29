# Jellyfish World 🪼

A calm, cosmetic-driven terminal world where each user owns exactly one AI jellyfish that floats in their terminal and answers when called.

## ⚡ Quick Install

```powershell
# From GitHub (latest main)
pip install git+https://github.com/dr-rohan-shaik/jellyfish-world.git

# Or with optional extras
pip install "jellyfish-world[byok,ws] @ git+https://github.com/dr-rohan-shaik/jellyfish-world.git"
```

Requires **Python 3.11+**.

---

## 🪼 Companion Dashboard

To launch the interactive companion dashboard:

```powershell
jellyfish
```

### Features Inside the Companion:
- **🔭 Watch Other Agents**: Type `2` to view real-time activity from **Claude Code, OpenCode, Codex, Hermes, DeepSeek, Windsurf, Zed, Continue, and Aider** reporting via MCP.
- **🎯 Work Options**: Type `3` to get calm, gentle recommendations for your current workspace.
- **✨ Feed Light**: Type `4` for your daily tap.

---

## 🤖 Universal Agent Bridge (MCP)

Jellyfish World exposes an MCP server over stdio, connecting with any coding assistant:

```powershell
# Check which agents are detected on your machine
jelly connect status

# Connect all agents with one command
jelly connect all

# Connect a specific agent
jelly connect claude
jelly connect windsurf
jelly connect zed
jelly connect continue
jelly connect aider
```

### MCP Tools Exposed
- `jellyfish_status` — Get current status, name, birth number, founder status, and mood
- `jellyfish_get_events` — Get timeline of all agent events
- `jellyfish_subscribe` — Subscribe to live event stream (idempotent)
- `jellyfish_get_state` — Get current jellyfish state
- `jellyfish_get_agent_confidence` — Get computed confidence scores for each agent

---

## 🚀 Terminal Autostart

```powershell
# Check autostart status
jelly autostart status

# Enable autostart (PowerShell)
jelly autostart on
```

---

## 📊 Persistent Prompt Bar

Show your jellyfish directly in the shell prompt (PS1/PROMPT/fish_prompt):

```powershell
# Emit shell code for your current shell (auto-detect)
jelly prompt

# Target a specific shell
jelly prompt --shell bash
jelly prompt --shell zsh
jelly prompt --shell fish
jelly prompt --shell powershell

# Compact single-line output
jelly prompt --compact
```

---

## 🌐 WebSocket Real-Time Events

Stream jellyfish events to any WebSocket client (dashboards, extensions, scripts):

```powershell
# Start the WebSocket server
jelly ws --port 8765

# Connect and subscribe (client side)
# send: {"type": "subscribe", "client_id": "my-dashboard"}
# send: {"type": "get_state"}
# send: {"type": "get_events"}
# send: {"type": "get_confidence"}
```

Requires the `ws` extra: `pip install jellyfish-world[ws]`

---

## 🧪 Test Suite

Run all automated unit tests:
```powershell
# From a local clone
git clone https://github.com/dr-rohan-shaik/jellyfish-world.git
cd jellyfish-world
pip install -e .[dev,byok,ws]
pytest tests
```

CI runs: `ruff check`, `ruff format --check`, `mypy`, `pytest --cov=src --cov-fail-under=60`
