"""This module tests :mod:`worldbank_commodities.cli`, the command-line interface."""

from __future__ import annotations  # For postponed evaluation of annotations

import logging  # For checking the configured log levels
import sys  # For patching the command-line arguments
from typing import TYPE_CHECKING  # For imports needed only by the type checker

import fire  # For running subcommands through Fire
import pandas as pd  # For the empty frames the fakes return
import pytest  # For fixtures, monkeypatching and parametrising
import requests  # For a network error the CLI must report

from helpers import (
    TIDY_PRICE_COLUMNS,  # For the expected tidy column order
    assert_formulas_are_text,  # For checking that formulas stay text
    formula_frame,  # For a frame with formula-like text
)
from worldbank_commodities import cli as cli_module  # For the CLI facade under test

if TYPE_CHECKING:
    from pathlib import Path  # For the tmp_path type hints

    from worldbank_commodities import WorldBankCommodities  # For the client type hint


@pytest.fixture
def cli(client: WorldBankCommodities) -> cli_module._Cli:
    """This function returns the Fire CLI facade, bound to the mocked client (home is faked in conftest)."""
    facade = cli_module._Cli()
    facade._wb = client  # swap the real client for the offline mock
    return facade


def test_cli_update_csv(cli: cli_module._Cli, tmp_path: Path) -> None:
    """This function checks that the update_csv subcommand writes the file and reports the count."""
    out = tmp_path / "prices.csv"
    msg = fire.Fire(cli, command=["update_csv", str(out), "--freq", "monthly"])
    assert out.exists()
    assert "5 new/revised rows" in msg


def test_cli_new_observations(cli: cli_module._Cli, tmp_path: Path) -> None:
    """This function checks that the new_observations subcommand prints the missing rows."""
    have = tmp_path / "have.csv"
    cli._wb.get_prices("monthly").iloc[:1].to_csv(have, index=False)
    out = fire.Fire(cli, command=["new_observations", str(have), "--freq", "monthly"])
    assert "Crude oil, Brent" in out or "Natural gas, Europe" in out


def test_cli_list_commodities(cli: cli_module._Cli) -> None:
    """This function checks that the list_commodities subcommand prints the catalog."""
    out = fire.Fire(cli, command=["list_commodities", "--freq", "monthly"])
    assert "Crude oil, Brent" in out


def test_cli_reports_errors_cleanly(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """This function checks that an expected error exits 1 with a concise message, not a traceback."""
    # An unknown frequency raises ValueError before any network access.
    monkeypatch.setattr(
        sys, "argv", ["worldbank-commodities", "get-prices", "--freq", "weekly"]
    )
    with pytest.raises(SystemExit) as excinfo:
        cli_module.main()
    assert excinfo.value.code == 1
    assert "Error: Unknown freq" in capsys.readouterr().err


def test_cli_bare_year_bounds_filter_by_year(cli: cli_module._Cli) -> None:
    """This function checks that ``--start 1961 --end 1961`` keeps 1961 only (Fire passes ints)."""
    out = fire.Fire(
        cli,
        command=["get_prices", "--freq", "annual", "--start", "1961", "--end", "1961"],
    )
    assert "1961" in out
    assert "1960" not in out
    assert "1962" not in out


def test_cli_bare_year_end_covers_whole_year(cli: cli_module._Cli) -> None:
    """This function checks that ``--end 1960`` (an int from Fire) keeps every month of 1960."""
    out = fire.Fire(
        cli, command=["get_prices", "--freq", "monthly", "--end", "1960", "--tidy"]
    )
    for month in ("1960-01-01", "1960-02-01", "1960-03-01"):
        assert month in out


@pytest.mark.parametrize(
    "command",
    [
        ["get_prices"],
        ["get_prices", "--out", "prices.csv"],
        ["get_indices"],
        ["to_csv", "prices.csv"],
        ["to_excel", "prices.xlsx"],
        ["to_parquet", "prices.parquet"],
        ["to_json", "prices.json"],
        ["update_csv", "prices.csv"],
        ["new_observations", "have.csv"],
    ],
)
def test_cli_date_bounds_reach_library_as_text(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, command: list[str]
) -> None:
    """This function checks that every date-bounded command hands bare years on as strings."""
    seen: dict[str, object] = {}

    class _Recorder:
        """This class is a fake client recording the date bounds it is called with."""

        @staticmethod
        def _record(*args: object, **kwargs: object) -> pd.DataFrame:
            """This method stores ``start``/``end`` and returns an empty frame."""
            seen.update(start=kwargs["start"], end=kwargs["end"])
            return pd.DataFrame()

        get_prices = get_indices = update_csv = new_observations = _record
        to_csv = to_excel = to_parquet = to_json = _record

    # Bare output names resolve into outputs/ under the working directory.
    monkeypatch.chdir(tmp_path)
    # Patch the class so the CLI never builds a real client.
    monkeypatch.setattr(cli_module, "WorldBankCommodities", _Recorder)
    fire.Fire(cli_module._Cli, command=[*command, "--start", "1961", "--end", "196112"])
    assert seen == {"start": "1961", "end": "196112"}


def test_cli_get_prices_prints(cli: cli_module._Cli) -> None:
    """This function checks that get_prices prints a table containing the requested series."""
    out = fire.Fire(
        cli,
        command=[
            "get_prices",
            "--freq",
            "monthly",
            "--commodities",
            '["Crude oil, Brent"]',
        ],
    )
    assert "Crude oil, Brent" in out


def test_cli_get_prices_out_writes(cli: cli_module._Cli, tmp_path: Path) -> None:
    """This function checks that get_prices --out writes a wide CSV and reports the row count."""
    out = tmp_path / "cli.csv"
    msg = fire.Fire(
        cli,
        command=["get_prices", "--freq", "monthly", "--wide", "--out", str(out)],
    )
    assert out.exists()
    assert "Wrote" in msg
    assert "Crude oil, Brent" in pd.read_csv(out).columns


def test_cli_get_prices_out_xlsx_writes_excel(
    cli: cli_module._Cli, tmp_path: Path
) -> None:
    """This function checks that get_prices --out with an .xlsx name writes a real Excel workbook."""
    out = tmp_path / "cli.xlsx"
    fire.Fire(
        cli,
        command=["get_prices", "--freq", "monthly", "--wide", "--out", str(out)],
    )
    assert out.exists()
    # read_excel only succeeds on a genuine workbook, not CSV bytes.
    assert "Crude oil, Brent" in pd.read_excel(out).columns


def test_cli_to_excel(cli: cli_module._Cli, tmp_path: Path) -> None:
    """This function checks that the to_excel subcommand writes an .xlsx workbook."""
    out = tmp_path / "cli.xlsx"
    msg = fire.Fire(cli, command=["to_excel", str(out), "--freq", "monthly", "--wide"])
    assert out.exists()
    assert "Wrote" in msg
    assert "Crude oil, Brent" in pd.read_excel(out).columns


@pytest.mark.parametrize("wide", [False, True])
@pytest.mark.parametrize(
    ("command", "method", "sheet"),
    [
        (["to_excel", "{out}"], "get_prices", "prices"),
        (["get_prices", "--out", "{out}"], "get_prices", "prices"),
        (["get_indices", "--out", "{out}"], "get_indices", "indices"),
    ],
)
def test_cli_excel_keeps_formulas_as_text(
    cli: cli_module._Cli,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    command: list[str],
    method: str,
    sheet: str,
    wide: bool,
) -> None:
    """This function checks that every CLI Excel export stores text starting with ``=`` as text."""
    monkeypatch.setattr(cli._wb, method, lambda **_: formula_frame(wide))
    out = tmp_path / "cli.xlsx"
    args = [arg.format(out=out) for arg in command]
    fire.Fire(cli, command=[*args, f"--wide={wide}"])
    assert_formulas_are_text(out, sheet, wide)


def test_cli_get_prices_out_parquet(cli: cli_module._Cli, tmp_path: Path) -> None:
    """This function checks that get_prices --out with a .parquet name writes a Parquet file."""
    out = tmp_path / "cli.parquet"
    fire.Fire(cli, command=["get_prices", "--freq", "monthly", "--out", str(out)])
    assert out.exists()
    assert "commodity" in pd.read_parquet(out).columns


def test_cli_get_prices_out_json(cli: cli_module._Cli, tmp_path: Path) -> None:
    """This function checks that get_prices --out with a .json name writes JSON records."""
    out = tmp_path / "cli.json"
    fire.Fire(cli, command=["get_prices", "--freq", "monthly", "--out", str(out)])
    assert out.exists()
    assert "commodity" in pd.read_json(out).columns


def test_cli_out_defaults_to_outputs_folder(
    cli: cli_module._Cli, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """This function checks that a bare output filename is written into the outputs/ folder."""
    monkeypatch.chdir(tmp_path)
    msg = fire.Fire(cli, command=["to_csv", "prices.csv", "--freq", "monthly"])
    assert (tmp_path / "outputs" / "prices.csv").exists()
    assert "outputs" in msg


def test_cli_out_explicit_path_is_untouched(
    cli: cli_module._Cli, tmp_path: Path
) -> None:
    """This function checks that a path with a directory is written as given (no outputs/ folder)."""
    out = tmp_path / "explicit.csv"
    fire.Fire(cli, command=["to_csv", str(out), "--freq", "monthly"])
    assert out.exists()
    assert not (tmp_path / "outputs").exists()


def test_cli_get_indices(cli: cli_module._Cli) -> None:
    """This function checks that the get_indices subcommand prints the index table."""
    out = fire.Fire(cli, command=["get_indices", "--freq", "monthly"])
    assert "Energy" in out


def test_cli_get_indices_out_csv(cli: cli_module._Cli, tmp_path: Path) -> None:
    """This function checks that get_indices --out writes the indices to the chosen format."""
    out = tmp_path / "idx.csv"
    fire.Fire(cli, command=["get_indices", "--freq", "monthly", "--out", str(out)])
    assert out.exists()
    assert "index" in pd.read_csv(out).columns


def test_cli_describe(cli: cli_module._Cli) -> None:
    """This function checks that the describe subcommand prints the definitions."""
    out = fire.Fire(cli, command=["describe", "--freq", "monthly"])
    assert "Crude oil" in out


def test_cli_get_prices_change(cli: cli_module._Cli) -> None:
    """This function checks that get_prices --change mom prints percentage changes."""
    out = fire.Fire(
        cli,
        command=[
            "get_prices",
            "--freq",
            "monthly",
            "--commodities",
            "Crude oil, Brent",
            "--change",
            "mom",
        ],
    )
    assert "%" in out


def test_configure_logging_rejects_unknown_level() -> None:
    """This function checks that a misspelled level is a clear error, not a silent default."""
    with pytest.raises(ValueError, match="log_level must be one of"):
        cli_module._configure_logging("loud")


def test_configure_logging_does_not_stack_handlers() -> None:
    """This function checks that reconfiguring replaces the CLI handlers instead of adding more."""
    cli_module._configure_logging("INFO")
    cli_module._configure_logging("DEBUG")
    log = logging.getLogger("worldbank_commodities")
    ours = [h for h in log.handlers if getattr(h, cli_module._CLI_HANDLER_FLAG, False)]
    assert len(ours) == 1
    assert log.level == logging.DEBUG


def test_configure_logging_console_goes_to_stderr(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """This function checks that console log lines go to stderr so stdout stays pipeable."""
    cli_module._configure_logging("INFO")
    logging.getLogger("worldbank_commodities").info("hello from the log")
    captured = capsys.readouterr()
    assert "hello from the log" in captured.err
    assert "hello from the log" not in captured.out


def _raise_runtime_error(msg: str) -> None:
    """This function raises a ``RuntimeError`` (gives the log a real traceback)."""
    raise RuntimeError(msg)


def test_log_file_tracebacks_have_no_color(tmp_path: Path) -> None:
    """This function checks that a traceback colored on the console is written to the file as plain text."""
    log_file = tmp_path / "color.log"
    cli_module._configure_logging("DEBUG", str(log_file))
    log = logging.getLogger("worldbank_commodities")
    for handler in log.handlers:
        if hasattr(handler.formatter, "force_color"):
            handler.formatter.force_color = True  # type: ignore[union-attr]
    with pytest.raises(RuntimeError) as info:
        _raise_runtime_error("kaboom")
    log.debug("Command failed", exc_info=(info.type, info.value, info.tb))
    text = log_file.read_text(encoding="utf-8")
    assert "RuntimeError: kaboom" in text
    assert "\x1b[" not in text


def test_configure_logging_file_gets_debug(tmp_path: Path) -> None:
    """This function checks that the log file records DEBUG lines even when the console is quieter."""
    log_file = tmp_path / "run.log"
    cli_module._configure_logging("WARNING", str(log_file))
    logging.getLogger("worldbank_commodities").debug("detail for the file")
    text = log_file.read_text(encoding="utf-8")
    assert "worldbank_commodities - DEBUG - detail for the file" in text


@pytest.mark.parametrize(
    "command",
    [
        ["--log-level", "info", "list_commodities"],
        ["list_commodities", "--log-level", "info"],
    ],
)
def test_cli_log_level_flag(
    command: list[str],
    client: WorldBankCommodities,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """This function checks that --log-level works before or after the subcommand."""
    monkeypatch.setattr(cli_module, "WorldBankCommodities", lambda: client)
    out = fire.Fire(cli_module._Cli, command=command)
    assert "Crude oil, Brent" in out
    assert logging.getLogger("worldbank_commodities").level == logging.INFO
    # Log lines never land on stdout.
    assert "INFO" not in capsys.readouterr().out


def test_cli_bare_log_file_goes_to_outputs(
    client: WorldBankCommodities, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """This function checks that a bare --log-file name is written under outputs/."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli_module, "WorldBankCommodities", lambda: client)
    fire.Fire(cli_module._Cli, command=["list_commodities", "--log-file", "run.log"])
    text = (tmp_path / "outputs" / "run.log").read_text(encoding="utf-8")
    assert "worldbank_commodities - INFO - Parsed" in text


def test_main_writes_traceback_to_log_file(
    client: WorldBankCommodities, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """This function checks that on an expected error the log file keeps the full traceback."""
    log_file = tmp_path / "wb.log"
    monkeypatch.setattr(cli_module, "WorldBankCommodities", lambda: client)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "worldbank-commodities",
            "--log-file",
            str(log_file),
            "get-prices",
            "--freq",
            "weekly",
        ],
    )
    with pytest.raises(SystemExit):
        cli_module.main()
    text = log_file.read_text(encoding="utf-8")
    assert "Command failed" in text
    assert "Traceback" in text


def test_cli_get_prices_tidy(cli: cli_module._Cli, tmp_path: Path) -> None:
    """This function checks that ``get-prices --tidy`` prints and writes the tidy shape."""
    text = fire.Fire(cli, command=["get_prices", "--freq", "monthly", "--tidy"])
    assert text.splitlines()[0].split() == TIDY_PRICE_COLUMNS
    out = tmp_path / "t.parquet"
    fire.Fire(cli, command=["get-prices", "--out", str(out), "--tidy"])
    assert list(pd.read_parquet(out).columns) == TIDY_PRICE_COLUMNS


def test_cli_to_parquet_and_indices_tidy(cli: cli_module._Cli, tmp_path: Path) -> None:
    """This function checks that ``to-parquet --tidy`` and ``get-indices --tidy`` use the tidy shape."""
    out = tmp_path / "t.parquet"
    fire.Fire(cli, command=["to-parquet", str(out), "--tidy"])
    assert list(pd.read_parquet(out).columns) == TIDY_PRICE_COLUMNS
    text = fire.Fire(cli, command=["get-indices", "--tidy"])
    assert text.splitlines()[0].split() == ["date", "index", "value", "unit"]


def test_cli_update_csv_tidy(cli: cli_module._Cli, tmp_path: Path) -> None:
    """This function checks that ``update-csv --tidy`` keeps a tidy CSV; reruns add nothing."""
    out = tmp_path / "t.csv"
    command = ["update-csv", str(out), "--tidy"]
    assert "5 new/revised rows" in fire.Fire(cli, command=command)
    assert list(pd.read_csv(out).columns) == TIDY_PRICE_COLUMNS
    assert "0 new/revised rows" in fire.Fire(cli, command=command)
    shown = fire.Fire(cli, command=["new-observations", str(out), "--tidy"])
    assert "Empty DataFrame" in shown


def test_bool_flags_cover_every_boolean_parameter() -> None:
    """This function checks that every boolean CLI parameter is pinned by ``main``."""
    assert cli_module._bool_flags() == ["include_revisions", "tidy", "wide"]


def test_bind_bool_flags_leaves_explicit_values_and_fire_flags_alone() -> None:
    """This function checks that only bare boolean flags before ``--`` are rewritten."""
    argv = ["get-prices", "--wide", "--tidy=False", "--include-revisions", "--"]
    assert cli_module._bind_bool_flags([*argv, "--wide"]) == [
        "get-prices",
        "--wide=True",
        "--tidy=False",
        "--include_revisions=True",
        "--",
        "--wide",
    ]


def test_main_bare_wide_does_not_swallow_freq(
    client: WorldBankCommodities,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """This function checks that ``get-prices --wide annual`` returns annual data, one column per series."""
    monkeypatch.setattr(cli_module, "WorldBankCommodities", lambda: client)
    argv = ["worldbank-commodities", "get-prices", "--wide", "annual"]
    monkeypatch.setattr(sys, "argv", argv)
    cli_module.main()
    out = capsys.readouterr().out
    assert "Crude oil, Brent" in out.splitlines()[0]  # wide: a column per series
    assert "1961-01-01" in out
    assert "1960-02-01" not in out  # not the monthly workbook


def test_main_bare_wide_does_not_swallow_the_path(
    client: WorldBankCommodities, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """This function checks that ``to-csv --wide a.csv`` writes ``a.csv`` in the wide shape."""
    monkeypatch.setattr(cli_module, "WorldBankCommodities", lambda: client)
    out = tmp_path / "a.csv"
    monkeypatch.setattr(sys, "argv", ["wbc", "to-csv", "--wide", str(out)])
    cli_module.main()
    assert "Crude oil, Brent" in pd.read_csv(out).columns


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Coffee, Arabica", "Coffee, Arabica"),
        ("Gold", "Gold"),
        ("['Coffee, Arabica', 'Tin']", ["Coffee, Arabica", "Tin"]),
        ("[Gold, Tin]", ["Gold", "Tin"]),
    ],
)
def test_names_arg_keeps_a_comma_name_whole(text: str, expected: object) -> None:
    """This function checks that a name with a comma stays one name; a bracketed list is still a list."""
    assert cli_module._names_arg(text) == expected


@pytest.mark.parametrize(
    ("command", "arg"),
    [
        (["get-prices", "--commodities", "Coffee, Arabica"], "commodities"),
        (["get-prices", "monthly", "Coffee, Arabica"], "commodities"),
        (["to-csv", "a.csv", "--commodities", "Coffee, Arabica"], "commodities"),
        (["update-csv", "a.csv", "--commodities", "Coffee, Arabica"], "commodities"),
        (["get-indices", "--indices", "Coffee, Arabica"], "indices"),
    ],
)
def test_main_keeps_comma_names_whole(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    command: list[str],
    arg: str,
) -> None:
    """This function checks that ``--commodities "Coffee, Arabica"`` reaches the library as one name."""
    seen: dict[str, object] = {}

    class _Recorder:
        """This class is a fake client recording the name filter it is called with."""

        @staticmethod
        def _record(*args: object, **kwargs: object) -> pd.DataFrame:
            """This method stores the name filter and returns an empty frame."""
            seen[arg] = kwargs[arg]
            return pd.DataFrame()

        get_prices = get_indices = update_csv = new_observations = _record
        to_csv = to_excel = to_parquet = to_json = _record

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli_module, "WorldBankCommodities", _Recorder)
    monkeypatch.setattr(sys, "argv", ["worldbank-commodities", *command])
    cli_module.main()
    assert seen == {arg: "Coffee, Arabica"}


def test_every_name_parameter_gets_the_parse_function() -> None:
    """This function checks that every command taking ``commodities``/``indices`` keeps names whole."""
    cli_module._keep_names_as_text()
    for name in ("get_prices", "to_csv", "update_csv", "new_observations"):
        named = fire.decorators.GetParseFns(getattr(cli_module._Cli, name))["named"]
        assert named == {"commodities": cli_module._names_arg}
    named = fire.decorators.GetParseFns(cli_module._Cli.get_indices)["named"]
    assert named == {"indices": cli_module._names_arg}
    assert not fire.decorators.GetParseFns(cli_module._Cli.list_commodities)["named"]


def test_main_reports_io_network_and_type_errors_cleanly(
    client: WorldBankCommodities,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """This function checks that a missing output dir, network failure or bad argument type exits 1 cleanly."""
    monkeypatch.setattr(cli_module, "WorldBankCommodities", lambda: client)
    missing = tmp_path / "no-such-dir" / "a.csv"
    monkeypatch.setattr(sys, "argv", ["wbc", "to-csv", str(missing)])
    with pytest.raises(SystemExit) as excinfo:
        cli_module.main()
    assert excinfo.value.code == 1
    assert "Error:" in capsys.readouterr().err
    for error in (requests.ConnectionError("offline"), TypeError("bad type")):

        def _fail(*_args: object, _error: Exception = error, **_kw: object) -> None:
            """This function raises the error under test."""
            raise _error

        monkeypatch.setattr(client, "get_prices", _fail)
        monkeypatch.setattr(sys, "argv", ["wbc", "get-prices"])
        with pytest.raises(SystemExit) as excinfo:
            cli_module.main()
        assert excinfo.value.code == 1
        assert f"Error: {error}" in capsys.readouterr().err
