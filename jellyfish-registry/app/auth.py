"""Authentication: Google OAuth 2.0 + JWT tokens."""
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlencode

import httpx
from jose import jwt, JWTError
from pydantic import BaseModel

from app.config import get_settings
from app.crypto import encrypt_token, decrypt_token
from app.database import get_session
from app.models import User
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession


settings = get_settings()


class GoogleTokenResponse(BaseModel):
    access_token: str
    refresh_token: Optional[str] = None
    expires_in: int
    token_type: str
    scope: str
    id_token: Optional[str] = None


class GoogleUserInfo(BaseModel):
    sub: str
    email: str
    name: str
    picture: Optional[str] = None
    verified_email: bool = True


class TokenData(BaseModel):
    sub: str
    email: str
    name: str
    jellyfish_name: str
    number: str
    is_founder: bool
    founder_number: Optional[int] = None


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Create a JWT access token."""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    )
    to_encode.update({"exp": expire, "iat": datetime.now(timezone.utc)})
    return jwt.encode(to_encode, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def create_refresh_token(data: dict) -> str:
    """Create a JWT refresh token (longer expiry)."""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days)
    to_encode.update({"exp": expire, "iat": datetime.now(timezone.utc), "type": "refresh"})
    return jwt.encode(to_encode, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> Optional[TokenData]:
    """Decode and validate a JWT token."""
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        return TokenData(**payload)
    except JWTError:
        return None


def verify_token(token: str) -> Optional[TokenData]:
    """Verify a token and return its data if valid."""
    return decode_token(token)


async def get_google_auth_url(state: str) -> str:
    """Generate Google OAuth authorization URL."""
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": f"{settings.backend_url}/auth/callback",
        "response_type": "code",
        "scope": "openid email profile",
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}"


async def exchange_code_for_tokens(code: str) -> GoogleTokenResponse:
    """Exchange authorization code for access/refresh tokens."""
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": f"{settings.backend_url}/auth/callback",
                "grant_type": "authorization_code",
            },
        )
        resp.raise_for_status()
        return GoogleTokenResponse(**resp.json())


async def get_google_user_info(access_token: str) -> GoogleUserInfo:
    """Fetch user info from Google using access token."""
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(
            "https://www.googleapis.com/oauth2/v3/userinfo",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        resp.raise_for_status()
        return GoogleUserInfo(**resp.json())


async def get_or_create_user(
    session: AsyncSession,
    google_info: GoogleUserInfo,
    refresh_token: str,
    access_token: str,
) -> User:
    """Get existing user or create new one with sequential number."""
    # Check if user exists
    result = await session.execute(select(User).where(User.email == google_info.email))
    user = result.scalar_one_or_none()

    if user:
        # Update tokens and last_login
        user.refresh_token_enc = encrypt_token(refresh_token)
        user.access_token_enc = encrypt_token(access_token)
        user.last_login = datetime.now(timezone.utc)
        user.name = google_info.name  # Update name in case it changed
        await session.flush()
        return user

    # Create new user - get sequential number
    # The ID is auto-assigned by PostgreSQL sequence
    user = User(
        email=google_info.email,
        name=google_info.name,
        jellyfish_name="Aurelia",  # Default, can be changed via /register
        refresh_token_enc=encrypt_token(refresh_token),
        access_token_enc=encrypt_token(access_token),
    )
    session.add(user)
    await session.flush()  # Get the ID

    # Determine founder status
    user.is_founder = user.id <= settings.founder_threshold
    if user.is_founder:
        # Get founder sequence number
        result = await session.execute(text("SELECT nextval('founders_seq')"))
        user.founder_number = result.scalar()

    await session.flush()
    return user


async def get_user_by_id(session: AsyncSession, user_id: int) -> Optional[User]:
    """Get user by ID with jellyfish state."""
    result = await session.execute(
        select(User).where(User.id == user_id)
    )
    return result.scalar_one_or_none()


async def update_user_jellyfish_name(
    session: AsyncSession, user_id: int, jellyfish_name: str
) -> Optional[User]:
    """Update user's jellyfish name."""
    user = await get_user_by_id(session, user_id)
    if user:
        user.jellyfish_name = jellyfish_name
        await session.flush()
    return user


async def get_user_tokens(session: AsyncSession, user_id: int) -> tuple[str, Optional[str]]:
    """Get decrypted tokens for a user."""
    user = await get_user_by_id(session, user_id)
    if not user:
        raise ValueError("User not found")
    refresh_token = decrypt_token(user.refresh_token_enc)
    access_token = decrypt_token(user.access_token_enc) if user.access_token_enc else None
    return refresh_token, access_token


