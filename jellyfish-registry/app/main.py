"""Main FastAPI application."""
import logging
import sys

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import engine, init_db
from app.routes import router
from app.redis import init_redis, close_redis

settings = get_settings()

logging.basicConfig(
    level=getattr(logging, settings.log_level),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Jellyfish Registry",
    description="User registration and identity service for Jellyfish World",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS - allow frontend and local dev
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.frontend_url,
        "http://localhost:3000",
        "http://localhost:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def on_startup():
    """Initialize services on startup."""
    logger.info("Starting Jellyfish Registry...")
    await init_db()
    await init_redis()
    logger.info("Services initialized successfully")


@app.on_event("shutdown")
async def on_shutdown():
    """Cleanup on shutdown."""
    logger.info("Shutting down Jellyfish Registry...")
    await engine.dispose()
    await close_redis()
    logger.info("Shutdown complete")


app.include_router(router, prefix="/api/v1")