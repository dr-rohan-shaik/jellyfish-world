"""Unit tests for MCP Server (jellyfish_status + new tools after cleanup)."""
import json

from src.bridge.mcp_server import (
    STATE,
    process_mcp_message,
    get_events,
    compute_agent_confidence,
    add_event,
)


def test_mcp_initialize():
    msg = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2024-11-05",
            "clientInfo": {"name": "claude-code", "version": "1.0"},
        },
    }
    resp = process_mcp_message(msg)
    assert resp is not None
    assert resp["jsonrpc"] == "2.0"
    assert resp["id"] == 1
    assert resp["result"]["serverInfo"]["name"] == "jellyfish-world"
    assert "tools" in resp["result"]["capabilities"]


def test_mcp_tools_list():
    msg = {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}
    resp = process_mcp_message(msg)
    assert resp is not None
    tools = resp["result"]["tools"]
    tool_names = [t["name"] for t in tools]
    assert "jellyfish_status" in tool_names
    assert "jellyfish_get_events" in tool_names
    assert "jellyfish_subscribe" in tool_names
    assert "jellyfish_get_state" in tool_names
    assert "jellyfish_get_agent_confidence" in tool_names


def test_mcp_tool_jellyfish_status():
    call_msg = {
        "jsonrpc": "2.0",
        "id": 3,
        "method": "tools/call",
        "params": {"name": "jellyfish_status", "arguments": {}},
    }
    resp = process_mcp_message(call_msg)
    assert resp is not None
    data = json.loads(resp["result"]["content"][0]["text"])
    assert data["name"] == "Aurelia"
    assert data["number"] == "#00001"
    assert data["is_founder"] is True
    assert "current_mood" in data


def test_mcp_tool_get_events():
    add_event("Test Agent", "Test event", "calm")
    call_msg = {
        "jsonrpc": "2.0",
        "id": 4,
        "method": "tools/call",
        "params": {"name": "jellyfish_get_events", "arguments": {"limit": 10}},
    }
    resp = process_mcp_message(call_msg)
    assert resp is not None
    data = json.loads(resp["result"]["content"][0]["text"])
    assert "events" in data
    assert isinstance(data["events"], list)


def test_mcp_tool_subscribe():
    call_msg = {
        "jsonrpc": "2.0",
        "id": 5,
        "method": "tools/call",
        "params": {
            "name": "jellyfish_subscribe",
            "arguments": {
                "client_id": "test-client-1",
                "capabilities": {"events": True},
            },
        },
    }
    resp = process_mcp_message(call_msg)
    assert resp is not None
    data = json.loads(resp["result"]["content"][0]["text"])
    assert data["client_id"] == "test-client-1"
    assert data["subscribed"] is True


def test_mcp_tool_get_state():
    call_msg = {
        "jsonrpc": "2.0",
        "id": 6,
        "method": "tools/call",
        "params": {"name": "jellyfish_get_state", "arguments": {}},
    }
    resp = process_mcp_message(call_msg)
    assert resp is not None
    data = json.loads(resp["result"]["content"][0]["text"])
    assert data["name"] == "Aurelia"
    assert data["number"] == "#00001"


def test_mcp_tool_get_agent_confidence():
    call_msg = {
        "jsonrpc": "2.0",
        "id": 7,
        "method": "tools/call",
        "params": {"name": "jellyfish_get_agent_confidence", "arguments": {}},
    }
    resp = process_mcp_message(call_msg)
    assert resp is not None
    data = json.loads(resp["result"]["content"][0]["text"])
    assert "agents" in data
    assert "overall_confidence" in data
    assert len(data["agents"]) > 0


def test_computed_confidence():
    add_event("Test Agent", "All tests passed successfully!", "sparkle")
    conf = compute_agent_confidence("Test Agent")
    assert conf["agent"] == "Test Agent"
    assert 0 <= conf["confidence"] <= 100
    assert conf["last_event"] is not None