"""Tests for health endpoint."""
import pytest
from httpx import AsyncClient


@pytest.mark.anyio
async def test_health_check(async_client: AsyncClient):
    """Test health check endpoint."""
    response = await async_client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"


@pytest.mark.anyio
async def test_health_check_structure(async_client: AsyncClient):
    """Test health check response structure."""
    response = await async_client.get("/api/v1/health")
    data = response.json()
    assert "version" in data
    assert "timestamp" in data