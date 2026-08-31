"""Forge: a self-evolving agent runtime for long-horizon engineering tasks."""

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .agent import Agent

__all__ = ["Agent"]
__version__ = "0.1.0"


def __getattr__(name: str) -> Any:
    if name == "Agent":
        from .agent import Agent

        return Agent
    raise AttributeError(name)
