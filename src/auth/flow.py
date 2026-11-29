"""OAuth flow and token management for Jellyfish World."""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any
from urllib.parse import urlencode, urlparse, parse_qs
import webbrowser
import threading
import socket

import httpx
from jose import jwt, JWTError

from src.auth.config import load_config, save_config, update_config, LocalConfig
from src.bootstrap import ensure_project_root_on_path

ensure_project_root_on_path()

# Default registry URL (can be overridden by JELLYFISH_REGISTRY_URL)
DEFAULT_REGISTRY_URL = "http://localhost:8000"


def get_registry_url() -> str:
    """Get the registry URL from environment or config."""
    return os.environ.get("JELLYFISH_REGISTRY_URL", load_config().registry_url) or DEFAULT_REGISTRY_URL


def initiate_oauth(jellyfish_name: str = "Aurelia", oauth_url: Optional[str] = None) -> Dict[str, Any]:
    """Initiate Google OAuth flow.
    
    Opens browser for user to authenticate with Google.
    Returns local server URL for callback handling.
    
    Args:
        jellyfish_name: User's chosen jellyfish name
        oauth_url: Optional registry URL (uses env/config if not provided)
    
    Returns:
        Dict with 'auth_url' for user to visit
    """
    registry_url = oauth_url or get_registry_url()
    
    # Generate state for CSRF protection
    import secrets
    state = secrets.token_urlsafe(32)
    
    # Build Google OAuth URL on registry
    auth_url = f"{registry_url}/api/v1/auth/google"
    
    # Open browser
    browser_url = f"{auth_url}?redirect_uri=http://localhost:8765/callback&jellyfish_name={jellyfish_name}&state={state}"
    
    try:
        webbrowser.open(browser_url)
    except Exception:
        pass  # Browser may not be available in all environments
    
    return {
        "auth_url": auth_url,
        "state": state,
        "callback_url": "http://localhost:8765/callback",
    }


def complete_registration(
    code: str,
    jellyfish_name: str = "Aurelia",
    registry_url: Optional[str] = None,
) -> LocalConfig:
    """Complete registration with OAuth callback code.
    
    Exchanges the authorization code for tokens via the registry's
    /auth/callback endpoint, which handles Google token exchange
    and user registration atomically.
    
    Args:
        code: OAuth authorization code from Google (passed to /auth/callback)
        jellyfish_name: User's chosen jellyfish name
        registry_url: Registry base URL
    
    Returns:
        Updated LocalConfig with user tokens and info
    """
    if not registry_url:
        registry_url = get_registry_url()
    
    with httpx.Client(timeout=30.0) as client:
        # Call the callback endpoint which exchanges code for tokens
        # and creates/updates the user record
        resp = client.post(
            f"{registry_url}/api/v1/auth/callback",
            json={
                "code": code,
                "jellyfish_name": jellyfish_name,
            },
        )
    
    if resp.status_code == 200:
        data = resp.json()
        user_data = data.get("user", {})
        
        config = LocalConfig(
            access_token=data.get("access_token"),
            refresh_token=data.get("refresh_token"),
            registry_url=registry_url,
            user_id=user_data.get("id"),
            jellyfish_name=user_data.get("jellyfish_name", jellyfish_name),
            number=f"{user_data.get('number', user_data.get('id', 0)):06d}",
            is_founder=user_data.get("is_founder", False),
        )
        
        # Compute token expiry from JWT
        if config.access_token:
            try:
                payload = jwt.get_unverified_claims(config.access_token)
                exp = payload.get("exp", time.time() + 1800)
                config.token_expires_at = datetime.fromtimestamp(exp, tz=timezone.utc).isoformat()
            except JWTError:
                config.token_expires_at = (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat()
        
        save_config(config)
        return config
    else:
        raise RuntimeError(f"Registration failed: {resp.text}")


def refresh_access_token(
    refresh_token: Optional[str] = None,
    registry_url: Optional[str] = None,
) -> Optional[str]:
    """Refresh the access token using refresh token.
    
    Args:
        refresh_token: JWT refresh token (uses config if not provided)
        registry_url: Registry base URL
    
    Returns:
        New access token or None if failed
    """
    if refresh_token is None:
        config = load_config()
        refresh_token = config.refresh_token
        if registry_url is None:
            registry_url = config.registry_url
    
    if registry_url is None:
        registry_url = get_registry_url()
    
    if not refresh_token:
        return None
    
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                f"{registry_url}/api/v1/auth/refresh",
                json={"refresh_token": refresh_token},
            )
            
            if resp.status_code == 200:
                data = resp.json()
                new_access_token = data.get("access_token")
                
                if new_access_token:
                    # Update config with new token
                    config = load_config()
                    config.access_token = new_access_token
                    
                    # Compute expiry
                    try:
                        payload = jwt.get_unverified_claims(new_access_token)
                        exp = payload.get("exp", time.time() + 1800)
                        config.token_expires_at = datetime.fromtimestamp(exp, tz=timezone.utc).isoformat()
                    except JWTError:
                        config.token_expires_at = (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat()
                    
                    save_config(config)
                    return new_access_token
            
            return None
    except Exception:
        return None


def is_authenticated() -> bool:
    """Check if user has valid (non-expired) tokens."""
    config = load_config()
    return config.is_authenticated


def get_jwt_info(token: str) -> Dict[str, Any]:
    """Decode and return JWT payload info."""
    try:
        payload = jwt.get_unverified_claims(token)
        return {
            "sub": payload.get("sub"),
            "email": payload.get("email"),
            "name": payload.get("name"),
            "jellyfish_name": payload.get("jellyfish_name"),
            "number": payload.get("number"),
            "is_founder": payload.get("is_founder"),
            "exp": payload.get("exp"),
        }
    except JWTError:
        return {}


def get_user_info() -> Optional[Dict[str, Any]]:
    """Get current user info from JWT token."""
    config = load_config()
    
    if not config.access_token:
        return None
    
    if not config.is_authenticated:
        # Try to refresh
        new_token = refresh_access_token()
        if not new_token:
            return None
    
    return get_jwt_info(config.access_token)


def logout() -> None:
    """Clear local config (logout user)."""
    from src.auth.config import clear_config
    clear_config()


def verify_token(token: str, registry_url: Optional[str] = None) -> Dict[str, Any]:
    """Verify JWT token validity with registry.
    
    Args:
        token: JWT access token
        registry_url: Registry base URL
    
    Returns:
        Dict with 'valid' boolean and optional 'user' info
    """
    if registry_url is None:
        registry_url = get_registry_url()
    
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(
                f"{registry_url}/api/v1/me",
                params={"token": token},
            )
            
            if resp.status_code == 200:
                return {"valid": True, "user": resp.json()}
            else:
                return {"valid": False, "error": "Token expired or invalid"}
    except Exception as e:
        return {"valid": False, "error": str(e)}