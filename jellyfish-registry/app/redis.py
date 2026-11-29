"""Redis connection management."""
import redis.asyncio as redis
from contextlib import asynccontextmanager
from typing import Optional

from app.config import get_settings


settings = get_settings()
_redis: Optional[redis.Redis] = None


async def get_redis() -> redis.Redis:
    """Get Redis connection."""
    global _redis
    if _redis is None:
        _redis = redis.from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True,
        )
    return _redis


async def init_redis():
    """Initialize Redis connection."""
    global _redis
    _redis = redis.from_url(
        settings.redis_url,
        encoding="utf-8",
        decode_responses=True,
    )
    return _redis


async def close_redis():
    """Close Redis connection."""
    global _redis
    if _redis:
        await _redis.close()
        _redis = None


@asynccontextmanager
async def get_redis_connection():
    """Get a Redis connection as context manager."""
    r = await get_redis()
    yield r