"""Gemeinsame Test-Hilfen."""

import json
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations):
    """Eigene Integration laden."""


@pytest.fixture
def load():
    """Gespeicherte Antwort laden."""
    base = Path(__file__).parent / "fixtures"
    return lambda name: json.loads((base / f"{name}.json").read_text())
