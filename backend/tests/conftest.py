from pathlib import Path

import pytest

from app.sources.base import RegisterSource

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def uk_sample_bytes() -> bytes:
    return (FIXTURES / "uk_register_sample.csv").read_bytes()


@pytest.fixture
def isolated_registry():
    """Let a test define throwaway RegisterSource subclasses without leaking them."""
    saved = dict(RegisterSource._registry)
    yield
    RegisterSource._registry.clear()
    RegisterSource._registry.update(saved)
