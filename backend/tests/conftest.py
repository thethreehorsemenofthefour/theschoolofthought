"""Legacy unit tests do not submit transactions; audit tests opt in explicitly."""

import os

import pytest

os.environ.setdefault("MIROFISH_AUDIT_ENABLED", "false")

pytest_plugins = ("audit_fixtures",)


@pytest.fixture(autouse=True)
def _default_backends(monkeypatch):
    """A developer's .env (local Graphiti, non-strict audit) must not change test expectations."""
    monkeypatch.setenv("GRAPH_BACKEND", "zep")
    monkeypatch.setenv("MIROFISH_AUDIT_STRICT", "true")
