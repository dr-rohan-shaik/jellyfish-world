# Jellyfish World 🪼

A calm, cosmetic-driven terminal world where each user owns exactly one AI jellyfish that floats in their terminal and answers when called. Includes a local Jev-style decision engine, MCP bridge for AI agents, and optional cloud registry for sync.

---

## ⚡ Install

```powershell
# From GitHub (latest main)
pip install git+https://github.com/dr-rohan-shaik/jellyfish-world.git

# With optional extras
pip install "jellyfish-world[byok,ws] @ git+https://github.com/dr-rohan-shaik/jellyfish-world.git"

# Local development
git clone https://github.com/dr-rohan-shaik/jellyfish-world.git
cd jellyfish-world
pip install -e .[dev,byok,ws]
```

Requires **Python 3.11+**.

---

## 🪼 Quick Start

```powershell
# 1. Name your jellyfish (first run only)
jellyfish
# Type a name when prompted, or it auto-assigns one

# 2. Launch the interactive companion dashboard
jellyfish
# Use keys: 1=Status, 2=Watch Agents, 3=Work Options, 4=Feed Light, q=Quit
```

---

## 🎯 Local Decision Engine (Jev-style)

Ask your jellyfish for typed, calibrated decisions — works completely offline.

```powershell
# Choice decision (pick from options)
jelly decide "Which task should I do next?" --options "Refactor auth" "Write tests" "Update docs"

# Boolean decision (yes/no)
jelly decide "Should I deploy today?"

# Score decision (0.0–1.0 confidence)
jelly decide "How confident am I this PR is ready?" --type score

# Enum decision (categorical)
jelly decide "What's the priority?" --type enum --options "Low" "Medium" "High" "Critical"

# Use specific backend
jelly decide "Should I refactor?" --backend heuristic
jelly decide "Should I refactor?" --backend onnx
```

**Output** shows decision, confidence %, explanation, and backend used.

---

## 🤖 Universal Agent Bridge (MCP)

Connect any coding agent (Claude Code, OpenCode, Codex, Windsurf, Zed, Continue, Aider, Hermes, DeepSeek) to your jellyfish via MCP over stdio.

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

### MCP Tools Exposed to Agents

| Tool | Description |
|------|-------------|
| `jellyfish_status` | Current status, name, birth number, founder status, mood |
| `jellyfish_get_events` | Timeline of all agent events |
| `jellyfish_subscribe` | Subscribe to live event stream (idempotent) |
| `jellyfish_get_state` | Current jellyfish state |
| `jellyfish_get_agent_confidence` | Computed confidence scores per agent |
| `jellyfish_decide` | **Jev-style typed decision** (choice/bool/score/enum) |
| `jellyfish_login` | Start OAuth registration with registry |
| `jellyfish_sync` | Push/pull state to/from registry |

Agents can call `jellyfish_decide` directly for local ML decisions without leaving their session.

---

## 🌐 Jellyfish Registry (Cloud Sync)

Optional FastAPI backend for persistent identity, OAuth login, and state sync across machines.

### Deploy the Registry (Docker)

```bash
cd jellyfish-registry
docker compose up -d
# API at http://localhost:8000
```

### Local Registry Development

```powershell
cd jellyfish-registry
pip install -e .
uvicorn jellyfish_registry.main:app --reload --port 8000
```

### Register & Sync

```powershell
# Start OAuth flow (opens browser)
jelly login --name "Aurelia"

# After browser auth completes, sync state
jelly sync push          # Push local state to registry
jelly sync pull          # Pull state from registry
jelly sync status        # Show sync status & last sync time
```

**Founder status**: First 100 users (user_id ≤ 100) get founder badge.

---

## 🚀 Terminal Autostart

Show jellyfish on every new shell launch.

```powershell
# Check autostart status
jelly autostart status

# Enable autostart (PowerShell)
jelly autostart on

# Disable autostart
jelly autostart off
```

Works for PowerShell, CMD, Git Bash, WSL.

---

## 📊 Persistent Prompt Bar

Embed jellyfish directly in your shell prompt (PS1/PROMPT/fish_prompt).

```powershell
# Auto-detect shell and emit code
jelly prompt

# Target a specific shell
jelly prompt --shell bash
jelly prompt --shell zsh
jelly prompt --shell fish
jelly prompt --shell powershell

# Compact single-line output
jelly prompt --compact
```

### Add to Your Shell Config

**PowerShell** (`$PROFILE`):
```powershell
function prompt { & jelly prompt --shell powershell --compact | Invoke-Expression }
```

**Bash/Zsh** (`.bashrc` / `.zshrc`):
```bash
eval "$(jelly prompt --shell bash --compact)"
```

**Fish** (`config.fish`):
```fish
function fish_prompt
    jelly prompt --shell fish --compact | source
end
```

---

## 🌊 WebSocket Real-Time Events

Stream jellyfish events to dashboards, extensions, or scripts.

```powershell
# Start the WebSocket server
jelly ws --port 8765

# Client protocol (JSON messages)
# {"type": "subscribe", "client_id": "my-dashboard"}
# {"type": "get_state"}
# {"type": "get_events", "limit": 50}
# {"type": "get_confidence"}
```

Requires `ws` extra: `pip install jellyfish-world[ws]`

---

## ⚙️ Configuration

Configuration lives at:
- Windows: `%APPDATA%\jellyfish\config.json`
- macOS/Linux: `~/.config/jellyfish/config.json`

```json
{
  "name": "Aurelia",
  "birth_number": "000042",
  "founder": true,
  "mood": "calm",
  "registry_url": "http://localhost:8000",
  "access_token": "eyJ...",
  "last_sync": "2026-11-30T12:00:00Z",
  "number": 15
}
```

### Environment Variables

```powershell
$env:JELLYFISH_REGISTRY_URL = "https://your-registry.example.com"
$env:AI_PROVIDER = "byok"           # or "smart_scripted"
$env:OPENAI_API_KEY = "sk-..."
$env:OPENAI_BASE_URL = "https://api.openai.com/v1"
$env:AI_MODEL = "gpt-4o-mini"
```

---

## 🧪 Test Suite

```powershell
# Run all tests with coverage
pytest tests --cov=src --cov-report=term-missing

# CI-equivalent checks
ruff check src tests
ruff format --check src tests
mypy src
pytest tests --cov=src --cov-fail-under=45
```

---

## 📁 Project Structure

```
jellyfish-world/
├── src/
│   ├── ai/              # Decision engine, calibration, model backends
│   ├── auth/            # OAuth, config, sync with registry
│   ├── bridge/          # MCP server (stdio JSON-RPC 2.0)
│   ├── cli/             # `jelly` command entrypoint
│   ├── companion/       # `jellyfish` dashboard, bar renderer
│   └── bootstrap.py     # Path setup
├── jellyfish-registry/  # FastAPI registry backend (subdirectory)
├── tests/               # Unit tests
├── .github/workflows/   # CI (ruff, mypy, pytest, coverage)
└── pyproject.toml       # Build config, ruff, mypy, pytest settings
```

---

## 🔗 Links

- **Repo**: https://github.com/dr-rohan-shaik/jellyfish-world
- **Registry Backend**: `./jellyfish-registry/` (subdirectory)
- **Issues**: https://github.com/dr-rohan-shaik/jellyfish-world/issues

---

*Calm computing. One jellyfish per human.*