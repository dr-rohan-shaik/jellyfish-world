"""Sync operations with registry server."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List

import httpx

from src.auth.config import load_config, update_config, save_config, LocalConfig


def sync_push(
    state: Optional[Dict[str, Any]] = None,
    version: Optional[int] = None,
    registry_url: Optional[str] = None,
) -> Dict[str, Any]:
    """Push local jellyfish state to the registry.
    
    Args:
        state: State dict (reads from STATE proxy if not provided)
        version: Current version number
        registry_url: Registry base URL
    
    Returns:
        Dict with 'success' and new 'version'
    """
    config = load_config()
    
    if not config.is_authenticated:
        return {"success": False, "error": "Not authenticated"}
    
    if registry_url is None:
        registry_url = config.registry_url
    
    if state is None:
        # Import lazily to avoid circular imports
        from src.bridge.mcp_server import STATE
        state = STATE.copy()
    
    token = config.access_token
    payload = {
        "state": {
            "mood": state.get("mood", "calm"),
            "tap_count": state.get("tap_count", 0),
            "equipped": state.get("equipped", []),
            "decision_history": [],  # Don't sync decision history
        },
        "version": version or 0,
    }
    
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                f"{registry_url}/api/v1/sync",
                json=payload,
                headers={"Authorization": f"Bearer {token}"},
                params={"token": token},  # Required by endpoint
            )
            
            if resp.status_code == 200:
                data = resp.json()
                # Update last_sync locally
                config = load_config()
                config.last_sync = datetime.now(timezone.utc).isoformat()
                save_config(config)
                return data
            elif resp.status_code == 401:
                # Token expired, try refresh
                new_token = None
                # ... refresh logic would go here
                return {"success": False, "error": "Token expired"}
            else:
                return {"success": False, "error": resp.text}
    except Exception as e:
        return {"success": False, "error": str(e)}


def sync_pull(
    since_version: Optional[int] = None,
    registry_url: Optional[str] = None,
) -> Dict[str, Any]:
    """Pull state from the registry.
    
    Args:
        since_version: Version to sync from (optional)
        registry_url: Registry base URL
    
    Returns:
        Dict with 'success', 'state', and 'user' info
    """
    config = load_config()
    
    if not config.is_authenticated:
        return {"success": False, "error": "Not authenticated"}
    
    if registry_url is None:
        registry_url = config.registry_url
    
    token = config.access_token
    
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(
                f"{registry_url}/api/v1/sync",
                params={
                    "since_version": since_version,
                    "token": token,
                },
            )
            
            if resp.status_code == 200:
                data = resp.json()
                # Update last_sync locally
                config = load_config()
                config.last_sync = datetime.now(timezone.utc).isoformat()
                save_config(config)
                return data
            elif resp.status_code == 401:
                return {"success": False, "error": "Token expired"}
            else:
                return {"success": False, "error": resp.text}
    except Exception as e:
        return {"success": False, "error": str(e)}


def sync_status(registry_url: Optional[str] = None) -> Dict[str, Any]:
    """Get sync status and recent sync history.
    
    Args:
        registry_url: Registry base URL
    
    Returns:
        Dict with sync status info
    """
    config = load_config()
    
    result = {
        "authenticated": config.is_authenticated,
        "jellyfish_name": config.jellyfish_name,
        "number": config.number,
        "is_founder": config.is_founder,
        "last_sync": config.last_sync,
        "registry_url": config.registry_url,
    }
    
    # Try to get user info from registry
    if config.is_authenticated and registry_url is None:
        registry_url = config.registry_url
    
    if config.is_authenticated and registry_url:
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.get(
                    f"{registry_url}/api/v1/me",
                    params={"token": config.access_token},
                )
                if resp.status_code == 200:
                    result["user_info"] = resp.json()
        except Exception:
            result["sync_failed"] = True
    
    return result


class AutoSync:
    """Background sync manager for periodic updates."""
    
    def __init__(self, interval_seconds: int = 300):
        self.interval = interval_seconds
        self._thread: Optional[threading.Thread] = None
        self._running = False
    
    def start(self) -> None:
        """Start background sync thread."""
        if self._running:
            return
        
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
    
    def stop(self) -> None:
        """Stop background sync thread."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=2.0)
    
    def _run_loop(self) -> None:
        """Background sync loop."""
        import time
        
        while self._running:
            try:
                if load_config().is_authenticated:
                    sync_pull()
            except Exception:
                pass
            
            for _ in range(self.interval):
                if not self._running:
                    break
                time.sleep(1)


# Import threading for AutoSync
import threading