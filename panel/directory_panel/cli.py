"""`directory-panel <action>`: one panel action per call, JSON in on stdin, JSON out.

The answer is one JSON document on stdout (panel v1): `{"format": 1, "data": ...}`,
`{"format": 1, "effect": "..."}` for a preview (OPSTEND_PREVIEW=1), or
`{"format": 1, "error": "..."}` with an exit code other than 0. Nothing goes to stderr:
a secret in a result (a first password) must not end up in a log.
"""

from __future__ import annotations

import json
import os
import signal
import sys
from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

import httpx

from directory_panel import __version__
from directory_panel.actions import ACTIONS, Action, Context, Refusal, settings_from, utc_now
from directory_panel.ipa import Client, IpaError, user_from_dn
from directory_panel.schema import problems

ENV_URL = "OPSTEND_DIRECTORY_URL"
ENV_CA = "OPSTEND_DIRECTORY_CA_FILE"
ENV_TOKEN = "OPSTEND_DIRECTORY_TOKEN"  # noqa: S105 - the name of a variable
ENV_BIND_DN = "OPSTEND_DIRECTORY_BIND_DN"
ENV_PREVIEW = "OPSTEND_PREVIEW"
LIMIT = 1024 * 1024  # bytes of one answer (panel v1)


def idle() -> int:
    """The service's own process: it only waits, the actions run beside it. Returns on
    SIGTERM or SIGINT, also as the container's first process."""
    wanted = {signal.SIGTERM, signal.SIGINT}
    signal.pthread_sigmask(signal.SIG_BLOCK, wanted)
    signal.sigwait(wanted)
    return 0


def failure(message: str) -> dict[str, Any]:
    return {"format": 1, "error": message}


def context(env: Mapping[str, str], clock: Callable[[], datetime] = utc_now) -> Context:
    missing = [name for name in (ENV_URL, ENV_TOKEN, ENV_BIND_DN) if not env.get(name)]
    if missing:
        raise Refusal(
            "The Directory is not connected to this panel yet: "
            f"{', '.join(missing)} missing. OpsTend connects it (uses: directory, scope manage)."
        )
    host = urlsplit(env[ENV_URL]).hostname or ""
    return Context(
        own_user=user_from_dn(env[ENV_BIND_DN]),
        directory_host=host.lower(),
        settings=settings_from(env),
        clock=clock,
    )


def execute(
    name: str,
    stdin: str,
    env: Mapping[str, str],
    *,
    actions: Mapping[str, Action] = ACTIONS,
    transport: httpx.BaseTransport | None = None,
    clock: Callable[[], datetime] = utc_now,
) -> tuple[dict[str, Any], int]:
    """Run one action; the envelope and the exit code."""
    action = actions.get(name)
    if action is None:
        return failure(f"There is no action {name}."), 2
    try:
        data: Any = json.loads(stdin) if stdin.strip() else {}
    except ValueError:
        return failure("The input is not JSON."), 1
    if action.input is not None:
        if wrong := problems(action.input, data):
            return failure(" ".join(wrong)), 1
    elif data != {}:
        return failure("This action takes no input."), 1
    try:
        ctx = context(env, clock)
        preview = env.get(ENV_PREVIEW) == "1"
        if preview and action.effect is None:
            return {"format": 1, "effect": "Reads only; changes nothing."}, 0
        # The same refusals in the preview as when run.
        effect = action.effect(data, ctx) if action.effect is not None else ""
        if preview and action.check is None:
            return {"format": 1, "effect": effect}, 0
        with Client(
            env[ENV_URL], env.get(ENV_CA) or None, ctx.own_user, env[ENV_TOKEN], transport=transport
        ) as client:
            if action.check is not None:
                action.check(client, data, ctx)  # reads only
            if preview:
                return {"format": 1, "effect": effect}, 0
            return {"format": 1, "data": action.run(client, data, ctx)}, 0
    except (IpaError, Refusal) as exc:
        return failure(exc.message), 1
    except Exception as exc:  # the text of an unknown failure may hold anything
        return failure(f"The panel failed ({type(exc).__name__})."), 1


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args == ["--version"]:
        print(f"directory-panel {__version__}")
        return 0
    if args == ["idle"]:
        return idle()
    if len(args) != 1:
        print(json.dumps(failure("Usage: directory-panel <action> | idle | --version")))
        return 2
    envelope, code = execute(args[0], sys.stdin.read(), os.environ)
    text = json.dumps(envelope, ensure_ascii=False, separators=(",", ":"))
    if len(text.encode()) > LIMIT:
        text = json.dumps(failure("The answer is larger than 1 MiB."))
        code = 1
    print(text)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
