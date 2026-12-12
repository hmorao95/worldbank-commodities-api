"""Tests for ``python -m worldbank_commodities`` and the console-script entry point."""

from __future__ import annotations

import os
import subprocess  # ruff: ignore[suspicious-subprocess-import] - runs python -m worldbank_commodities --help
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from worldbank_commodities import __main__ as entry
from worldbank_commodities import cli as cli_module

if TYPE_CHECKING:
    import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_main_module_runs_cli() -> None:
    """Running ``python -m worldbank_commodities`` calls the console-script entry point."""
    assert vars(entry)["cli"] is cli_module.cli


def test_cli_runs_main(monkeypatch: pytest.MonkeyPatch) -> None:
    """cli() runs main(), the Fire command line."""
    calls: list[str] = []
    monkeypatch.setattr(cli_module, "main", lambda: calls.append("main"))
    cli_module.cli()
    assert calls == ["main"]


def test_python_dash_m_help() -> None:
    """``python -m worldbank_commodities --help`` exits 0 and shows the command's help."""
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
