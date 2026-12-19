"""Exercise the ASGI application directly, without a listener."""
import httpx
import pytest


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def asgi_client():
    def create(app, **kwargs):
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://test.invalid", trust_env=False, **kwargs)
    return create
