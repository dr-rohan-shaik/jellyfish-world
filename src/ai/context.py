"""Context builder for decision engine."""
from __future__ import annotations

import os
import subprocess
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Any, Dict

from src.companion.agent_watcher import get_recent_agent_events, get_agent_confidence_map
from src.bootstrap import ensure_project_root_on_path

ensure_project_root_on_path()


@dataclass
class DecisionContext:
    """Context available for decision making."""
    cwd: str
    git_branch: Optional[str] = None
    git_dirty: int = 0
    shell_history: List[str] = field(default_factory=list)
    recent_events: List[Dict[str, Any]] = field(default_factory=list)
    agent_confidences: Dict[str, float] = field(default_factory=dict)
    env_vars: Dict[str, str] = field(default_factory=dict)
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    
    def to_dict(self) -> dict:
        return {
            "cwd": self.cwd,
            "git_branch": self.git_branch,
            "git_dirty": self.git_dirty,
            "shell_history": self.shell_history,
            "recent_events": self.recent_events,
            "agent_confidences": self.agent_confidences,
            "timestamp": self.timestamp,
        }


def build_context() -> DecisionContext:
    """Build decision context from current environment."""
    import glob
    
    cwd = str(Path.cwd())
    git_branch = None
    git_dirty = 0
    
    # Git info
    try:
        result = subprocess.run(
            ["git", "branch", "--show-current"],
            capture_output=True,
            text=True,
            cwd=cwd,
        )
        if result.returncode == 0:
            git_branch = result.stdout.strip() or None
        
        result = subprocess.run(
            ["git", "status", "--porcelain"],
            capture_output=True,
            text=True,
            cwd=cwd,
        )
        if result.returncode == 0:
            git_dirty = len([l for l in result.stdout.strip().split("\n") if l])
    except Exception:
        pass
    
    # Shell history - read last 5 commands
    shell_history = []
    for hist_file in [
        Path.home() / ".bash_history",
        Path.home() / ".zsh_history",
        Path.home() / ".profile_history",
    ]:
        if hist_file.exists():
            try:
                with open(hist_file, "r", errors="ignore") as f:
                    lines = f.readlines()[-5:]
                    shell_history.extend([l.strip() for l in lines if l.strip()])
            except Exception:
                pass
    
    # Recent agent events
    recent_events = get_recent_agent_events(limit=10)
    
    # Agent confidences
    agent_confidences = {}
    for agent, data in get_agent_confidence_map().items():
        agent_confidences[agent] = data.get("confidence", 0)
    
    # Key env vars
    env_vars = {
        "USER": os.environ.get("USER", "unknown"),
        "SHELL": os.environ.get("SHELL", "unknown"),
        "TERMINAL": os.environ.get("TERMINAL", "unknown"),
    }
    
    return DecisionContext(
        cwd=cwd,
        git_branch=git_branch,
        git_dirty=git_dirty,
        shell_history=list(dict.fromkeys(shell_history)),  # Unique, preserve order
        recent_events=recent_events,
        agent_confidences=agent_confidences,
        env_vars=env_vars,
    )


def extract_relevant_context(context: DecisionContext, query: str) -> str:
    """Extract relevant context strings from full context for a decision query."""
    parts = []
    
    # Add git info if relevant
    if "git" in query.lower() or "branch" in query.lower():
        if context.git_branch:
            parts.append(f"Current branch: {context.git_branch}")
        if context.git_dirty > 0:
            parts.append(f"Uncommitted changes: {context.git_dirty}")
    
    # Add recent agent activity if relevant
    if any(k in query.lower() for k in ["agent", "copilot", "cursor", "claude", "assistant"]):
        for event in context.recent_events[:3]:
            parts.append(f"{event.get('agent', 'Agent')}: {event.get('event', '')}")
    
    # Add shell history if relevant
    if any(k in query.lower() for k in ["history", "recent", "last", "command", "typed"]):
        parts.append(f"Recent commands: {' | '.join(context.shell_history[:3])}")
    
    # Add working directory
    if "path" in query.lower() or "where" in query.lower():
        parts.append(f"Working directory: {context.cwd}")
    
    return ", ".join(parts) if parts else query


def format_context_string(context: DecisionContext, query: str) -> str:
    """Format full context string for model input."""
    relevant = extract_relevant_context(context, query)
    if relevant and relevant != query:
        return f"{query} (Context: {relevant})"
    return query