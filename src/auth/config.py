"""Local configuration management for Jellyfish World."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional, Any
import platform

# Try to get platform-specific config directory
def _get_config_dir() -> Path:
    """Get the platform-specific config directory."""
    system = platform.system()
    home = Path.home()
    
    if system == "Windows":
        # %APPDATA%\jellyfish-world
        base = os.environ.get("APPDATA", home / "AppData" / "Roaming")
        return Path(base) / "jellyfish-world"
    else:
        # ~/.config/jellyfish-world
        return home / ".config" / "jellyfish-world"


@dataclass
class LocalConfig:
    """Local configuration stored on disk.
    
    Attributes:
        access_token: JWT access token (encrypted in storage)
        refresh_token: JWT refresh token (encrypted in storage)
        registry_url: URL of the registry server
        user_id: Cached user ID from registry
        jellyfish_name: User's chosen jellyfish name
        number: User's sequential number (e.g., "000001")
        is_founder: Whether user is in founder threshold
        last_sync: ISO timestamp of last successful sync
        token_expires_at: ISO timestamp when access token expires
    """
    access_token: Optional[str] = None
    refresh_token: Optional[str] = None
    registry_url: str = "http://localhost:8000"
    user_id: Optional[int] = None
    jellyfish_name: str = "Aurelia"
    number: str = "000000"
    is_founder: bool = False
    last_sync: Optional[str] = None
    token_expires_at: Optional[str] = None
    
    # Internal fields not persisted
    _access_token_raw: Optional[str] = field(default=None, repr=False, compare=False)
    _refresh_token_raw: Optional[str] = field(default=None, repr=False, compare=False)
    
    @property
    def is_authenticated(self) -> bool:
        """Check if user has valid (non-expired) tokens."""
        if not self.access_token or not self.refresh_token:
            return False
        if self.token_expires_at:
            from datetime import datetime, timezone
            try:
                expires = datetime.fromisoformat(self.token_expires_at)
                return expires > datetime.now(timezone.utc)
            except (ValueError, TypeError):
                pass
        return True
    
    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "registry_url": self.registry_url,
            "user_id": self.user_id,
            "jellyfish_name": self.jellyfish_name,
            "number": self.number,
            "is_founder": self.is_founder,
            "last_sync": self.last_sync,
            "token_expires_at": self.token_expires_at,
        }
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "LocalConfig":
        """Create from dictionary."""
        return cls(
            access_token=data.get("access_token"),
            refresh_token=data.get("refresh_token"),
            registry_url=data.get("registry_url", "http://localhost:8000"),
            user_id=data.get("user_id"),
            jellyfish_name=data.get("jellyfish_name", "Aurelia"),
            number=data.get("number", "000000"),
            is_founder=data.get("is_founder", False),
            last_sync=data.get("last_sync"),
            token_expires_at=data.get("token_expires_at"),
        )


# Config file path
_CONFIG_DIR: Optional[Path] = None


def get_config_dir() -> Path:
    """Get the config directory path."""
    global _CONFIG_DIR
    if _CONFIG_DIR is None:
        _CONFIG_DIR = _get_config_dir()
        _CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    return _CONFIG_DIR


def get_config_path() -> Path:
    """Get the full path to the config file."""
    return get_config_dir() / "config.json"


def load_config() -> LocalConfig:
    """Load config from disk. Returns default config if not found."""
    config_path = get_config_path()
    
    if not config_path.exists():
        return LocalConfig()
    
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return LocalConfig.from_dict(data)
    except (json.JSONDecodeError, KeyError, TypeError):
        return LocalConfig()


def save_config(config: LocalConfig) -> None:
    """Save config to disk."""
    config_path = get_config_path()
    config_dir = get_config_dir()
    
    config_dir.mkdir(parents=True, exist_ok=True)
    
    # Write atomically using temp file
    temp_path = config_path.with_suffix(".tmp")
    try:
        with open(temp_path, "w", encoding="utf-8") as f:
            json.dump(config.to_dict(), f, indent=2)
        temp_path.replace(config_path)
    finally:
        if temp_path.exists():
            temp_path.unlink()


def get_config() -> LocalConfig:
    """Get current config (cached instance)."""
    return load_config()


def clear_config() -> None:
    """Clear local config (logout)."""
    config_path = get_config_path()
    if config_path.exists():
        config_path.unlink()


def update_config(**kwargs: Any) -> LocalConfig:
    """Update specific config fields and save."""
    config = load_config()
    
    for key, value in kwargs.items():
        if hasattr(config, key):
            setattr(config, key, value)
    
    save_config(config)
    return config


# Convenience functions
def get_token() -> Optional[str]:
    """Get current access token if valid."""
    config = load_config()
    if config.is_authenticated:
        return config.access_token
    return None

def set_registry_url(url: str) -> None:
    """Set the registry URL."""
    update_config(registry_url=url)