"""The panel's actions: each one reads or changes the Directory through JSON-RPC."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from directory_panel.ipa import Client


class Refusal(Exception):  # noqa: N818 - a refusal for a person, not a fault
    """The panel refuses the request; the message says why."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class Context:
    own_user: str  # the FreeIPA user this panel signs in as


@dataclass(frozen=True)
class Action:
    id: str
    read: bool
    run: Callable[[Client, dict[str, Any], Context], Any]
    # Changing actions: the one sentence for the job's preview (OPSTEND_PREVIEW=1). It
    # checks the input like `run` would, without asking the Directory.
    effect: Callable[[dict[str, Any], Context], str] | None = None
    input: dict[str, Any] | None = None
    role: str | None = None  # operator | admin, for changing actions
    secret: tuple[str, ...] = ()


ACTIONS: dict[str, Action] = {}
