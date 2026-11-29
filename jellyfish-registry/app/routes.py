"""FastAPI route handlers for Jellyfish Registry."""
import hashlib
import json
import logging
import secrets
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status, Query
from fastapi.responses import RedirectResponse, JSONResponse
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field

from app.auth import (
    get_google_auth_url,
    exchange_code_for_tokens,
    get_google_user_info,
    get_or_create_user,
    get_user_by_id,
    update_user_jellyfish_name,
    get_user_tokens,
    create_access_token,
    create_refresh_token,
    decode_token,
    TokenData,
)
from app.crypto import decrypt_token
from app.database import get_session
from app.models import User, JellyfishState, SyncLog
from app.redis import get_redis, init_redis

logger = logging.getLogger(__name__)

router = APIRouter()


# ─── Auth Routes ─────────────────────────────────────────────────────────────

@router.get("/auth/google")
async def google_auth_start(
    redirect_uri: Optional[str] = None,
):
    """Initiate Google OAuth flow. Returns authorization URL."""
    state = secrets.token_urlsafe(32)
    backend_url = redirect_uri or f"{settings.backend_url}"
    redirect_target = f"{backend_url}/auth/callback"

    auth_url = await get_google_auth_url(state)
    # Append state to redirect_uri so we can verify on callback
    final_auth_url = f"{auth_url}&redirect_uri={redirect_target}"
    return {
        "auth_url": final_auth_url,
        "state": state,
    }


@router.get("/auth/callback")
async def google_auth_callback(
    code: str = Query(...),
    state: str = Query(...),
):
    """Handle Google OAuth callback. Exchanges code for tokens."""
    try:
        tokens = await exchange_code_for_tokens(code)
        user_info = await get_google_user_info(tokens.access_token)

        async with get_session() as session:
            user = await get_or_create_user(
                session,
                user_info,
                tokens.refresh_token or "",
                tokens.access_token,
            )

            # Create JWT tokens
            token_payload = {
                "sub": str(user.id),
                "email": user.email,
                "name": user.name,
                "jellyfish_name": user.jellyfish_name,
                "number": f"{user.id:06d}",
                "is_founder": user.is_founder,
                "founder_number": user.founder_number,
            }

            access_token = create_access_token(token_payload)
            refresh_token = create_refresh_token(token_payload)

            return {
                "access_token": access_token,
                "refresh_token": refresh_token,
                "token_type": "bearer",
                "user": {
                    "id": user.id,
                    "number": f"{user.id:06d}",
                    "name": user.name,
                    "jellyfish_name": user.jellyfish_name,
                    "email": user.email,
                    "is_founder": user.is_founder,
                    "founder_number": user.founder_number,
                    "created_at": user.created_at.isoformat(),
                },
            }
    except Exception as e:
        logger.error(f"OAuth callback failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Authentication failed: {str(e)}",
        )


@router.post("/auth/refresh")
async def refresh_access_token(
    refresh_token: str,
    session: AsyncSession = Depends(get_session),
):
    """Refresh an access token using a refresh token."""
    token_data = decode_token(refresh_token)
    if not token_data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )

    user = await get_user_by_id(session, int(token_data.sub))
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    # Verify stored refresh token matches
    stored_refresh = decrypt_token(user.refresh_token_enc)
    if stored_refresh != refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token mismatch",
        )

    token_payload = {
        "sub": str(user.id),
        "email": user.email,
        "name": user.name,
        "jellyfish_name": user.jellyfish_name,
        "number": f"{user.id:06d}",
        "is_founder": user.is_founder,
    }

    new_access = create_access_token(token_payload)
    return {"access_token": new_access, "token_type": "bearer"}


# ─── Registration Routes ─────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    access_token: str
    refresh_token: str
    jellyfish_name: Optional[str] = "Aurelia"


@router.post("/register")
async def register(
    request: RegisterRequest,
    session: AsyncSession = Depends(get_session),
):
    """Register user from Google tokens."""
    try:
        user_info = await get_google_user_info(request.access_token)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid Google token: {str(e)}",
        )

    user = await get_or_create_user(
        session,
        user_info,
        request.refresh_token or "",
        request.access_token,
    )

    # Set jellyfish name if provided
    if request.jellyfish_name and request.jellyfish_name != "Aurelia":
        user = await update_user_jellyfish_name(session, user.id, request.jellyfish_name)

    # Create JWT tokens
    token_payload = {
        "sub": str(user.id),
        "email": user.email,
        "name": user.name,
        "jellyfish_name": user.jellyfish_name,
        "number": f"{user.id:06d}",
        "is_founder": user.is_founder,
        "founder_number": user.founder_number,
    }

    access_token = create_access_token(token_payload)
    refresh_token_jwt = create_refresh_token(token_payload)

    return {
        "access_token": access_token,
        "refresh_token": refresh_token_jwt,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "number": f"{user.id:06d}",
            "name": user.name,
            "jellyfish_name": user.jellyfish_name,
            "email": user.email,
            "is_founder": user.is_founder,
            "founder_number": user.founder_number,
            "created_at": user.created_at.isoformat(),
        },
    }


# ─── User Routes ─────────────────────────────────────────────────────────────

class GetCurrentUserResponse(BaseModel):
    id: int
    number: str
    name: str
    jellyfish_name: str
    email: str
    is_founder: bool
    founder_number: Optional[int]
    created_at: str
    last_login: Optional[str]


@router.get("/me")
async def get_current_user(
    token: str = Query(...),
    session: AsyncSession = Depends(get_session),
):
    """Get current user info."""
    token_data = decode_token(token)
    if not token_data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
        )

    user = await get_user_by_id(session, int(token_data.sub))
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    return GetCurrentUserResponse(
        id=user.id,
        number=f"{user.id:06d}",
        name=user.name,
        jellyfish_name=user.jellyfish_name,
        email=user.email,
        is_founder=user.is_founder,
        founder_number=user.founder_number,
        created_at=user.created_at.isoformat(),
        last_login=user.last_login.isoformat() if user.last_login else None,
    )


# ─── Sync Routes ─────────────────────────────────────────────────────────────

class JellyfishStateUpdate(BaseModel):
    mood: Optional[str] = None
    tap_count: Optional[int] = None
    equipped: Optional[list[str]] = None
    decision_history: Optional[list[dict]] = None


class PushSyncRequest(BaseModel):
    state: JellyfishStateUpdate
    version: int


@router.post("/sync")
async def push_sync(
    request: PushSyncRequest,
    token: str = Query(...),
    session: AsyncSession = Depends(get_session),
):
    """Push state from client to server."""
    token_data = decode_token(token)
    if not token_data:
        raise HTTPException(status_code=401, detail="Invalid token")

    user = await get_user_by_id(session, int(token_data.sub))
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Update jellyfish state
    result = await session.execute(
        select(JellyfishState).where(JellyfishState.user_id == user.id)
    )
    jf_state = result.scalar_one_or_none()

    if jf_state:
        if request.state.mood is not None:
            jf_state.mood = request.state.mood
        if request.state.tap_count is not None:
            jf_state.tap_count = request.state.tap_count
        if request.state.equipped is not None:
            jf_state.equipped = request.state.equipped
        if request.state.decision_history is not None:
            jf_state.decision_history = request.state.decision_history
        jf_state.updated_at = datetime.now(timezone.utc)
    else:
        jf_state = JellyfishState(
            user_id=user.id,
            mood=request.state.mood or "calm",
            tap_count=request.state.tap_count or 0,
            equipped=request.state.equipped or [],
            decision_history=request.state.decision_history or [],
        )
        session.add(jf_state)

    # Log sync
    payload_hash = hashlib.sha256(
        json.dumps(request.model_dump(), sort_keys=True).encode()
    ).hexdigest()
    sync_log = SyncLog(
        user_id=user.id,
        direction="push",
        payload_hash=payload_hash,
    )
    session.add(sync_log)

    user.last_sync = datetime.now(timezone.utc)

    return {
        "success": True,
        "version": request.version + 1,
        "synced_at": user.last_sync.isoformat(),
    }


@router.get("/sync")
async def pull_sync(
    since_version: Optional[int] = Query(None),
    token: str = Query(...),
    session: AsyncSession = Depends(get_session),
):
    """Pull state from server to client."""
    token_data = decode_token(token)
    if not token_data:
        raise HTTPException(status_code=401, detail="Invalid token")

    user = await get_user_by_id(session, int(token_data.sub))
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Get jellyfish state
    result = await session.execute(
        select(JellyfishState).where(JellyfishState.user_id == user.id)
    )
    jf_state = result.scalar_one_or_none()

    return {
        "success": True,
        "version": since_version + 1 if since_version else 0,
        "state": {
            "mood": jf_state.mood if jf_state else "calm",
            "tap_count": jf_state.tap_count if jf_state else 0,
            "equipped": jf_state.equipped if jf_state else [],
            "decision_history": jf_state.decision_history if jf_state else [],
            "updated_at": jf_state.updated_at.isoformat() if jf_state else None,
        },
        "user": {
            "id": user.id,
            "number": f"{user.id:06d}",
            "name": user.name,
            "jellyfish_name": user.jellyfish_name,
            "is_founder": user.is_founder,
        },
    }


# ─── Health ──────────────────────────────────────────────────────────────────

@router.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "version": "0.1.0",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


from app.config import get_settings
settings = get_settings()