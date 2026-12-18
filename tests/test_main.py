"""This module tests ``python -m worldbank_commodities`` and the console-script entry point."""

from __future__ import annotations  # For postponed evaluation of annotations

import os  # For the environment the child process gets
import subprocess  # For running python -m worldbank_commodities --help  # ruff: ignore[suspicious-subprocess-import]
import sys  # For the running interpreter's path
from pathlib import Path  # For the repository root
from typing import TYPE_CHECKING  # For imports needed only by the type checker

from worldbank_commodities import __main__ as entry  # For the python -m entry module
from worldbank_commodities import cli as cli_module  # For the cli entry point

if TYPE_CHECKING:
    import pytest  # For the MonkeyPatch type hint

ROOT = Path(__file__).resolve().parents[1]


def test_main_module_runs_cli() -> None:
    """This function checks that running ``python -m worldbank_commodities`` calls the console-script entry point."""
    assert vars(entry)["cli"] is cli_module.cli


def test_cli_runs_main(monkeypatch: pytest.MonkeyPatch) -> None:
    """This function checks that cli() runs main(), the Fire command line."""
    calls: list[str] = []
    monkeypatch.setattr(cli_module, "main", lambda: calls.append("main"))
    cli_module.cli()
    assert calls == ["main"]


def test_python_dash_m_help() -> None:
    """This function checks that ``python -m worldbank_commodities --help`` exits 0 and shows the command's help."""
    result = subprocess.run(
        [sys.executable, "-m", "worldbank_commodities", "--help"],
        capture_output=True,
        text=True,
        check=False,
        env={
            "PAGER": "cat",
            "PYTHONPATH": str(ROOT / "src"),
            "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
        },
        timeout=120,
    )
    assert result.returncode == 0
    assert "--log_level" in result.stdout + result.stderr
