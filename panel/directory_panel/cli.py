"""`directory-panel <action>`: one panel action per call, JSON in on stdin, JSON out."""

from __future__ import annotations

import signal
import sys

from directory_panel import __version__


def idle() -> int:
    """The service's own process: it only waits, the actions run beside it. Returns on
    SIGTERM or SIGINT, also as the container's first process."""
    wanted = {signal.SIGTERM, signal.SIGINT}
    signal.pthread_sigmask(signal.SIG_BLOCK, wanted)
    signal.sigwait(wanted)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args == ["--version"]:
        print(f"directory-panel {__version__}")
        return 0
    if args == ["idle"]:
        return idle()
    print("usage: directory-panel idle | --version | <action>", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
