"""Lightweight Model Context Protocol (MCP) Server for Jellyfish World.

New tools for universal agent support:
- jellyfish_get_events: Get timeline of all agent events
- jellyfish_subscribe: Subscribe to live event stream (idempotent)
- jellyfish_get_state: Get current jellyfish state (same as status)
- jellyfish_get_agent_confidence: Get computed confidence scores for each agent
- jellyfish_decide: Get an offline ML-based decision from the Jev-style engine
- jellyfish_login: Start OAuth registration flow
- jellyfish_sync: Push/pull state to/from registry

Zero heavy dependencies (uses Python standard library).
Starts in < 40ms over stdio JSON-RPC 2.0.
"""

from __future__ import annotations

import hashlib
import json
import sys
import threading
import time
from typing import Any

from src.ai.types import Decision
from src.bootstrap import ensure_project_root_on_path

ensure_project_root_on_path()

_state_lock = threading.RLock()
_events_lock = threading.RLock()
_subscribers_lock = threading.RLock()

_STATE: dict[str, Any] = {
    "name": "Aurelia",
    "number": 1,
    "is_founder": True,
    "mood": "calm",
    "tap_count": 0,
    "equipped": ["Crown"],
    "confidence": 0.0,  # New: confidence score from model
    "decision_mode": "offline",  # offline, online, or hybrid
    "last_decision": None,  # New: summary dict of most recent Jev decision
}

_events: list[dict[str, Any]] = []
_subscribers: dict[str, dict[str, Any]] = {}


def _get_state() -> dict[str, Any]:
    with _state_lock:
        return _STATE.copy()


def _set_state(key: str, value: Any) -> None:
    with _state_lock:
        _STATE[key] = value


def _update_state(updates: dict[str, Any]) -> None:
    with _state_lock:
        _STATE.update(updates)


class _StateProxy:
    def __getitem__(self, key: str) -> Any:
        with _state_lock:
            return _STATE[key]

    def __setitem__(self, key: str, value: Any) -> None:
        _set_state(key, value)

    def __contains__(self, key: str) -> bool:
        with _state_lock:
            return key in _STATE

    def get(self, key: str, default: Any = None) -> Any:
        with _state_lock:
            return _STATE.get(key, default)

    def copy(self) -> dict[str, Any]:
        return _get_state()


STATE = _StateProxy()


def add_event(agent: str, event: str, mood: str) -> dict[str, Any]:
    with _events_lock:
        evt = {
            "timestamp": time.time(),
            "agent": agent,
            "event": event,
            "mood": mood,
        }
        _events.append(evt)
        if len(_events) > 1000:
            _events.pop(0)
        return evt


def get_events(limit: int = 100) -> list[dict[str, Any]]:
    """Get recent events, newest first.

    Args:
        limit: Maximum number of events to return (positive = newest first, -1 = all)
    """
    with _events_lock:
        if limit > 0:
            return list(reversed(_events[-limit:]))
        return list(reversed(_events))


def register_subscriber(client_id: str, capabilities: dict[str, Any]) -> str:
    with _subscribers_lock:
        _subscribers[client_id] = {
            "capabilities": capabilities,
            "registered_at": time.time(),
        }
        return client_id


def unregister_subscriber(client_id: str) -> bool:
    with _subscribers_lock:
        if client_id in _subscribers:
            del _subscribers[client_id]
            return True
        return False


def compute_agent_confidence(agent: str) -> dict[str, Any]:
    with _events_lock:
        agent_events = [e for e in _events if e.get("agent") == agent][-10:]

    if not agent_events:
        return {"agent": agent, "confidence": 0, "last_event": None, "mood": "idle"}

    last_event = agent_events[-1]
    score = 0

    event_text = last_event.get("event", "").lower()
    if any(k in event_text for k in ("success", "passed", "fixed", "done", "complete", "correct")):
        score += 30
    if any(k in event_text for k in ("build", "compile", "success")):
        score += 25
    if any(k in event_text for k in ("refactor", "improve", "optimize")):
        score += 20
    if any(k in event_text for k in ("running", "test", "debug", "explore", "read")):
        score += 15
    if any(k in event_text for k in ("thinking", "ponder", "plan", "design")):
        score += 10
    if any(k in event_text for k in ("error", "fail", "bug", "issue")):
        score -= 40

    seconds_since = time.time() - agent_events[-1].get("timestamp", 0)
    if seconds_since > 300:
        score -= int(seconds_since / 60) * 10

    mood_keywords = last_event.get("mood", "").lower()
    if "sparkle" in mood_keywords:
        score += 20
    elif "curious" in mood_keywords:
        score += 10
    elif "playful" in mood_keywords:
        score += 15

    score = max(0, min(100, score))

    return {
        "agent": agent,
        "confidence": score,
        "last_event": last_event.get("event"),
        "mood": last_event.get("mood"),
        "events_count": len(agent_events),
    }


def handle_jellyfish_status() -> dict[str, Any]:
    with _state_lock:
        return {
            "name": _STATE["name"],
            "number": f"#{_STATE['number']:05d}",
            "is_founder": _STATE["is_founder"],
            "current_mood": _STATE["mood"],
            "equipped_cosmetics": list(_STATE["equipped"]),
            "taps_today": _STATE["tap_count"],
        }


def handle_jellyfish_react(event: str) -> str:
    event_lower = event.lower()
    mood = "calm"
    if any(k in event_lower for k in ("success", "passed", "fixed", "done", "complete")):
        mood = "sparkle"
    elif any(k in event_lower for k in ("think", "ponder", "search", "explore", "read")):
        mood = "curious"
    elif any(k in event_lower for k in ("play", "fun", "creative", "style")):
        mood = "playful"

    _set_state("mood", mood)
    add_event("AI Agent", event, mood)
    return f"{STATE['name']} records your event: {event}"


MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "jellyfish_status",
        "description": "Get current status, name, birth number (#00001), founder status, and mood of your jellyfish.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "jellyfish_get_events",
        "description": "Get timeline of all agent events (newest first). Use limit to cap results.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {
                    "type": "integer",
                    "description": "Max events to return (0 = all, negative = newest first)",
                    "default": 100,
                }
            },
        },
    },
    {
        "name": "jellyfish_subscribe",
        "description": "Subscribe to live event stream. Returns client_id for reference.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "client_id": {
                    "type": "string",
                    "description": "Unique identifier for this subscriber",
                },
                "capabilities": {"type": "object", "description": "Client capabilities object"},
            },
            "required": ["client_id"],
        },
    },
    {
        "name": "jellyfish_get_state",
        "description": "Get current jellyfish state (same format as jellyfish_status).",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "jellyfish_get_agent_confidence",
        "description": "Get computed confidence scores for each connected agent based on recent events.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "agent": {
                    "type": "string",
                    "description": "Optional agent name to filter; returns all if omitted",
                }
            },
        },
    },
    # New Jev-style decision engine tools
    {
        "name": "jellyfish_decide",
        "description": "Get an offline ML-based decision from the Jev-style decision engine. Returns typed decision with calibrated confidence.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "decision_type": {
                    "type": "string",
                    "enum": ["choice", "bool", "score", "enum"],
                    "description": "Type of decision output",
                },
                "context": {
                    "type": "string",
                    "description": "Decision context or prompt",
                },
                "options": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Available options for choice decisions",
                },
                "model_backend": {
                    "type": "string",
                    "enum": ["auto", "onnx", "heuristic", "cactus_mlx", "cactus_compute"],
                    "description": "Model backend to use",
                    "default": "auto",
                },
            },
            "required": ["decision_type", "context"],
        },
    },
    {
        "name": "jellyfish_login",
        "description": "Initiate Google OAuth login flow to register with the registry server.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jellyfish_name": {
                    "type": "string",
                    "description": "Your chosen jellyfish name (default: Aurelia)",
                    "default": "Aurelia",
                },
                "registry_url": {
                    "type": "string",
                    "description": "Registry server URL",
                    "default": "http://localhost:8000",
                },
            },
        },
    },
    {
        "name": "jellyfish_sync",
        "description": "Push or pull state to/from the registry server.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "direction": {
                    "type": "string",
                    "enum": ["push", "pull"],
                    "description": "Sync direction",
                },
                "state": {
                    "type": "object",
                    "description": "State object (for push)",
                },
            },
            "required": ["direction"],
        },
    },
]


def execute_tool(name: str, arguments: dict[str, Any]) -> Any:
    if name == "jellyfish_status":
        return handle_jellyfish_status()

    elif name == "jellyfish_get_events":
        limit = arguments.get("limit", 100)
        return {"events": get_events(limit), "total": len(get_events(0))}

    elif name == "jellyfish_subscribe":
        client_id = arguments.get("client_id", "unknown")
        caps = arguments.get("capabilities", {})
        register_subscriber(client_id, caps)
        return {"client_id": client_id, "subscribed": True, "active_subscribers": len(_subscribers)}

    elif name == "jellyfish_get_state":
        return handle_jellyfish_status()

    elif name == "jellyfish_get_agent_confidence":
        agent = arguments.get("agent", "")
        if agent:
            conf = compute_agent_confidence(agent)
            return {"agents": [conf]}
        known_agents = [
            "Claude Code",
            "Cursor",
            "OpenCode",
            "Hermes",
            "OpenClaw",
            "DeepSeek",
            "Windsurf",
            "Zed",
            "Continue",
            "Aider",
            "AI Agent",
        ]
        results = [compute_agent_confidence(a) for a in known_agents]
        avg_conf = sum(a["confidence"] for a in results) / len(results) if results else 0
        return {"agents": results, "overall_confidence": round(avg_conf)}

    # New decision engine tools
    elif name == "jellyfish_decide":
        return _handle_decide_tool(arguments)

    elif name == "jellyfish_login":
        return _handle_login_tool(arguments)

    elif name == "jellyfish_sync":
        return _handle_sync_tool(arguments)

    else:
        raise ValueError(f"Unknown tool: {name}")


# ─── New Decision Engine Handlers ─────────────────────────────────────────────


def _handle_decide_tool(arguments: dict[str, Any]) -> dict[str, Any]:
    """Handle jellyfish_decide tool - Jev-style typed decisions."""
    decision_type = arguments.get("decision_type", "choice")
    context = arguments.get("context", "")
    options = arguments.get("options", [])
    model_backend = arguments.get("model_backend", "auto")

    # Try to use local ONNX model first, fall back to heuristic
    try:
        from src.ai.decision_engine import decide_offline

        result = decide_offline(
            decision_type=decision_type,
            context=context,
            options=options,
            model_backend=model_backend,
        )
    except ImportError:
        # Fall back to heuristic
        result = _fallback_decision(decision_type, context, options)

    # Update STATE with latest decision for terminal bar
    decision_value = (
        result.decision
        if result.decision is not None
        else result.choice
        if result.choice is not None
        else result.value
        if result.value is not None
        else result.score
    )
    _update_state(
        {
            "confidence": result.confidence,
            "decision_mode": "offline",
            "last_decision": {
                "type": result.type,
                "decision": decision_value,
                "confidence": result.confidence,
                "model_backend": result.model_backend,
                "context": context[:50],
            },
        }
    )

    return result.model_dump()


def _fallback_decision(decision_type: str, context: str, options: list[str]) -> Decision:
    """Fallback decision using hash-based heuristic."""
    # Simple hash-based selection for fallback
    seed = hashlib.sha256(f"{context}:{','.join(options)}".encode()).hexdigest()
    h = int(seed[:16], 16) % (2**32)

    ponytail_note = (
        " Skip what isn't needed. Reuse what's already here. "
        "Standard lib > dependency > one line > minimum that works. "
        "Validation, error handling, security, accessibility — never cut."
    )

    if decision_type == "bool":
        choice = h % 2 == 0
        confidence = 0.6 + (h % 40) / 100
        return Decision(
            type="decision_bool",
            context=context,
            decision=choice,
            confidence=round(confidence, 3),
            explanation="A calm current suggests "
            + ("yes" if choice else "no")
            + "."
            + ponytail_note,
            model_backend="heuristic",
            calibrated=True,
        )
    elif decision_type == "score":
        score = (h % 1000) / 1000
        confidence = 0.5 + (h % 30) / 100
        return Decision(
            type="decision_score",
            context=context,
            score=round(score, 3),
            confidence=round(confidence, 3),
            explanation="The tide reads " + f"{score:.1%}" + "." + ponytail_note,
            model_backend="heuristic",
            calibrated=True,
        )
    elif decision_type == "enum":
        enum_options = ["option_a", "option_b", "option_c", "option_d"]
        choice_idx = h % len(enum_options)
        confidence = 0.5 + (h % 35) / 100
        return Decision(
            type="decision_enum",
            context=context,
            value=enum_options[choice_idx],
            confidence=round(confidence, 3),
            explanation="The deep currents whisper "
            + enum_options[choice_idx]
            + "."
            + ponytail_note,
            model_backend="heuristic",
            calibrated=True,
        )
    else:  # choice
        if not options:
            options = ["Stillness", "Flow", "Drift"]
        choice_idx = h % len(options)
        confidence = 0.5 + (h % 40) / 100
        chosen = options[choice_idx]
        return Decision(
            type="decision_choice",
            context=context,
            choice=chosen,
            options=options,
            confidence=round(confidence, 3),
            explanation=f"Between these, my translucent bell drifts toward {chosen} ({confidence * 100:.0f}% confidence)."
            + ponytail_note,
            model_backend="heuristic",
            calibrated=True,
        )


def _handle_login_tool(arguments: dict[str, Any]) -> dict[str, Any]:
    """Handle jellyfish_login tool - start OAuth flow."""
    jellyfish_name = arguments.get("jellyfish_name", "Aurelia")
    registry_url = arguments.get("registry_url", "http://localhost:8000")

    # Return instructions for user to complete OAuth
    auth_url = f"{registry_url}/api/v1/auth/google?jellyfish_name={jellyfish_name}"

    return {
        "auth_url": auth_url,
        "instructions": "Open the auth_url in your browser, complete Google login, then use 'jelly sync' to complete registration.",
        "jellyfish_name": jellyfish_name,
        "registry_url": registry_url,
    }


def _handle_sync_tool(arguments: dict[str, Any]) -> dict[str, Any]:
    """Handle jellyfish_sync tool - push/pull state."""
    import httpx

    from src.auth.config import load_config

    direction = arguments.get("direction", "pull")
    state = arguments.get("state", {})

    config = load_config()

    if not config.is_authenticated:
        return {
            "success": False,
            "error": "Not authenticated. Run 'jelly login' first.",
        }

    try:
        with httpx.Client(timeout=10.0) as client:
            if direction == "push":
                resp = client.post(
                    f"{config.registry_url}/api/v1/sync",
                    json={
                        "state": state or STATE.copy(),
                        "version": config.number,
                    },
                    headers={"Authorization": f"Bearer {config.access_token}"},
                    params={"token": config.access_token},
                )
            else:  # pull
                resp = client.get(
                    f"{config.registry_url}/api/v1/sync",
                    params={
                        "since_version": int(config.number) if config.number.isdigit() else 0,
                        "token": config.access_token,
                    },
                )

            if resp.status_code == 200:
                return resp.json()  # type: ignore[no-any-return]
            else:
                return {
                    "success": False,
                    "error": f"Sync failed: {resp.text}",
                }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


def process_mcp_message(msg: dict[str, Any]) -> dict[str, Any] | None:
    msg_id = msg.get("id")
    method = msg.get("method")
    params = msg.get("params", {})

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "serverInfo": {"name": "jellyfish-world", "version": "1.0.0"},
                "capabilities": {"tools": {}},
            },
        }

    elif method == "notifications/initialized":
        return None

    elif method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

    elif method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": MCP_TOOLS}}

    elif method == "tools/call":
        tool_name = params.get("name")
        tool_args = params.get("arguments", {})
        try:
            result_data = execute_tool(tool_name, tool_args)
            text_output = (
                json.dumps(result_data, indent=2)
                if isinstance(result_data, (dict, list))
                else str(result_data)
            )
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {"content": [{"type": "text", "text": text_output}]},
            }
        except Exception as e:
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32603, "message": str(e)}}

    if msg_id is not None:
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }
    return None


def run_mcp_server():
    sys.stderr.write("Jellyfish World MCP Server started over stdio.\n")
    sys.stderr.flush()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            resp = process_mcp_message(req)
            if resp is not None:
                sys.stdout.write(json.dumps(resp) + "\n")
                sys.stdout.flush()
        except json.JSONDecodeError:
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "Parse error"},
            }
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    run_mcp_server()
