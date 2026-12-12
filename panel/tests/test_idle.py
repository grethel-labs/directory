"""The service process waits until it is told to stop."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time

import pytest

from directory_panel import __version__
from directory_panel.cli import main


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--version"]) == 0
    assert capsys.readouterr().out == f"directory-panel {__version__}\n"


def test_idle_waits_and_stops_on_sigterm() -> None:
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
    proc = subprocess.Popen([sys.executable, "-m", "directory_panel.cli", "idle"], env=env)
    time.sleep(0.5)
    assert proc.poll() is None
    proc.send_signal(signal.SIGTERM)
    assert proc.wait(timeout=5) == 0
