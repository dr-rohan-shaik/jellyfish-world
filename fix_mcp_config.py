"""One-shot fix for the jellyfish MCP server path in ~/.claude.json."""
import json
from pathlib import Path

config_path = Path.home() / ".claude.json"
with open(config_path, encoding="utf-8") as f:
    config = json.load(f)

config.setdefault("mcpServers", {})["jellyfish"] = {
    "command": r"C:\Users\hp\AppData\Local\Programs\Python\Python312\python.exe",
    "args": [r"C:\Users\hp\jellyfish-world\src\bridge\mcp_server.py"],
}

with open(config_path, "w", encoding="utf-8") as f:
    json.dump(config, f, indent=2)

print("Updated mcpServers.jellyfish:")
print(json.dumps(config["mcpServers"]["jellyfish"], indent=2))
