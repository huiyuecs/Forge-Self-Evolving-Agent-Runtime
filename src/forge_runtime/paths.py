"""Runtime path helpers shared across Forge subsystems."""

from __future__ import annotations

import os
from pathlib import Path


def get_forge_home() -> Path:
    """Return Forge's user-state directory without creating it."""
    configured = os.environ.get("FORGE_HOME", "").strip()
    return Path(configured).expanduser() if configured else Path.home() / ".forge"
