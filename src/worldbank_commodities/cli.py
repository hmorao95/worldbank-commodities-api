"""
This module provides the command-line interface: the ``worldbank-commodities`` console script.

A small :class:`_Cli` facade over
:class:`~worldbank_commodities.client.WorldBankCommodities` that
`python-fire <https://github.com/google/python-fire>`_ turns into subcommands.
:func:`cli` is the console-script entry point (and ``python -m
worldbank_commodities``); it runs :func:`main`.

Command line:
    worldbank-commodities list-commodities
    worldbank-commodities to-csv prices.csv --freq monthly
    worldbank-commodities update-csv prices.csv --freq monthly
"""

from __future__ import annotations  # For postponed evaluation of annotations

import inspect  # For finding the CLI's boolean and name parameters
import logging  # For configuring the CLI log handlers
import sys  # For writing clean CLI error messages to stderr
from pathlib import Path  # For the output and log file paths

import pandas as pd  # For the frames the commands print and write
import requests  # For the network errors reported as clean messages

from worldbank_commodities.client import (
    WorldBankCommodities,  # For the client the commands call
    _log,  # For the package logger the CLI configures
    _write_excel,  # For Excel output with formula-like text kept as text
)

__all__ = ["cli", "main"]

# Levels accepted by the CLI's ``--log-level`` flag.
_LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")


# Marks the handlers the CLI installs, so reconfiguring replaces them instead of
# stacking duplicates.
_CLI_HANDLER_FLAG = "_worldbank_commodities_cli_handler"


# ---------------------------------------------------------------------- #
# CLI
# ---------------------------------------------------------------------- #
class _PlainFormatter(logging.Formatter):
    """
    This class is a file formatter that always renders tracebacks without color.

    ``logging`` caches a record's formatted traceback in ``exc_text`` for the
    next handler. The colored console formatter (on Python 3.13+) renders it
    with ANSI color codes, which would then leak into the log file; this
    formatter ignores the cache and formats the traceback itself.
    """

    def format(self, record: logging.LogRecord) -> str:
        """
        This method formats a record, re-rendering any traceback as plain text.

        Args:
            record (logging.LogRecord): The record to format.

        Returns:
            str: The formatted line(s).
        """
        cached, record.exc_text = record.exc_text, None
        try:
            return super().format(record)
        finally:
            record.exc_text = cached


def _configure_logging(level: str = "WARNING", log_file: str | None = None) -> None:
    """
    This function attaches the CLI's console (and optional file) handlers to the package logger.

    Only the command line calls this; the library itself never configures
    logging. The console handler writes colored records to stderr, so stdout
    keeps only the command's output and can still be piped. The file handler,
    when requested, appends every record down to DEBUG with full timestamps,
    whatever the console level. Calling it again replaces the handlers it added
    earlier rather than stacking duplicates.

    Args:
        level (str): Console threshold, one of ``DEBUG``, ``INFO``, ``WARNING``
            or ``ERROR`` (case-insensitive).
        log_file (str | None): Path of a log file to append to, or ``None`` for
            console logging only.

    Raises:
        ValueError: If ``level`` is not one of the accepted names.
    """
    # Imported lazily, like fire: only the CLI needs colored output.
    import colorlog  # For the colored console log lines

    name = level.upper()
    if name not in _LOG_LEVELS:
        msg = f"log_level must be one of {', '.join(_LOG_LEVELS)}, got {level!r}."
        raise ValueError(msg)
    console_level = getattr(logging, name)

    # Drop the handlers a previous call installed, keep anything else.
    for handler in list(_log.handlers):
        if getattr(handler, _CLI_HANDLER_FLAG, False):
            _log.removeHandler(handler)
            handler.close()

    console = colorlog.StreamHandler(sys.stderr)
    console.setLevel(console_level)
    console.setFormatter(
        colorlog.ColoredFormatter(
            "%(log_color)s%(asctime)s - %(levelname)s%(reset)s %(message)s",
            datefmt="%H:%M:%S",
            log_colors={
                "DEBUG": "cyan",
                "INFO": "green",
                "WARNING": "yellow",
                "ERROR": "red",
                "CRITICAL": "red,bg_white",
            },
        )
    )
    handlers: list[logging.Handler] = [console]

    if log_file:
        file_handler = logging.FileHandler(log_file, mode="a", encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(
            _PlainFormatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
        )
        handlers.append(file_handler)

    for handler in handlers:
        setattr(handler, _CLI_HANDLER_FLAG, True)
        _log.addHandler(handler)
    # The logger must pass the most verbose level any handler wants.
    _log.setLevel(logging.DEBUG if log_file else console_level)


def _as_text(value: object) -> str | None:
    """
    This function returns a CLI date bound as text, leaving ``None`` alone.

    Python Fire converts number-like values, so ``--start 1990`` arrives as the
    int ``1990`` while ``--start 1990-01`` stays a string. The library parses
    the bounds with ``pandas.to_datetime``, which reads a bare int as
    nanoseconds since 1970 (and so filters out nothing); passing the text on
    keeps a bare year meaning that year.

    Args:
        value (object): The raw value Fire parsed for a ``start``/``end`` flag.

    Returns:
        str | None: ``None`` if no value was given, otherwise ``str(value)``.
    """
    return None if value is None else str(value)


class _Cli:
    """
    This class is the command-line facade over :class:`WorldBankCommodities`.

    `python-fire <https://github.com/google/python-fire>`_ turns each method here
    into a subcommand and each parameter into a flag, so the CLI mirrors the
    library without any hand-written argument parsing. The methods deliberately
    return display-ready text (a formatted table or a status line) rather than
    raw DataFrames, because Fire would otherwise introspect a returned DataFrame
    and print its attributes instead of the data.

    The constructor's parameters become global flags, accepted with any
    command: ``--log-level`` and ``--log-file``.
    """

    def __init__(self, log_level: str = "WARNING", log_file: str | None = None) -> None:
        """
        This method sets up CLI logging and a default :class:`WorldBankCommodities`.

        Tests replace the ``_wb`` attribute with a network-mocked client.

        Args:
            log_level (str): Console log threshold: ``DEBUG``, ``INFO``,
                ``WARNING`` (default, quiet) or ``ERROR``. Log lines go to
                stderr, so command output on stdout stays clean.
            log_file (str | None): Append a full DEBUG log with timestamps to
                this file. A bare filename is written into ``outputs/``.
        """
        _configure_logging(log_level, self._resolve_out(log_file) if log_file else None)
        self._wb = WorldBankCommodities()

    def list_commodities(self, freq: str = "monthly") -> str:
        """
        This method lists the available commodities and their units as a printable table.

        Args:
            freq (str): Which workbook to describe.

        Returns:
            str: The catalog rendered as text.
        """
        return self._wb.list_commodities(freq).to_string(index=False)

    def list_indices(self, freq: str = "monthly") -> str:
        """
        This method lists the available aggregate price indices as a printable table.

        Args:
            freq (str): Which workbook to describe.

        Returns:
            str: The index names rendered as text.
        """
        return self._wb.list_indices(freq).to_string(index=False)

    def describe(self, freq: str = "monthly") -> str:
        """
        This method prints the World Bank series definitions from the Description sheet.

        Args:
            freq (str): Which workbook to read.

        Returns:
            str: The definitions rendered as text.
        """
        return self._wb.describe(freq).to_string(index=False)

    @staticmethod
    def _resolve_out(path: str) -> str:
        """
        This method routes a bare filename into the ``outputs/`` folder.

        A path with no directory part (e.g. ``prices.csv``) is written under
        ``outputs/`` (created if needed); a path that already has a directory,
        relative or absolute, is returned unchanged.

        Args:
            path (str): The user-supplied destination path.

        Returns:
            str: The resolved path to write to.
        """
        candidate = Path(path)
        if candidate.parent == Path():
            outputs = Path("outputs")
            outputs.mkdir(exist_ok=True)
            return str(outputs / candidate.name)
        return path

    @staticmethod
    def _write(frame: pd.DataFrame, out: str, wide: bool, sheet: str) -> None:
        """
        This method writes a frame to ``out``, choosing the format from its extension.

        Args:
            frame (pd.DataFrame): The data to write.
            out (str): Destination path; the extension selects the format.
            wide (bool): Whether the frame carries a meaningful (date) index.
            sheet (str): Worksheet name for the Excel format.
        """
        low = out.lower()
        if low.endswith((".xlsx", ".xls")):
            excel = frame.copy()
            # Drop the time component so Excel shows plain calendar dates.
            if wide:
                dates = pd.DatetimeIndex(excel.index).date
                excel.index = pd.Index(dates, name=excel.index.name)
            elif "date" in excel.columns:
                excel["date"] = excel["date"].dt.date
            _write_excel(excel, out, index=wide, sheet_name=sheet)
        elif low.endswith(".parquet"):
            frame.to_parquet(out, index=wide)
        elif low.endswith(".json"):
            records = frame.reset_index() if wide else frame
            records.to_json(out, orient="records", date_format="iso", indent=2)
        else:
            frame.to_csv(out, index=wide)
        _log.info("Wrote %d rows to %s", len(frame), out)

    def get_indices(
        self,
        freq: str = "monthly",
        indices: list[str] | None = None,
        start: str | None = None,
        end: str | None = None,
        wide: bool = False,
        change: str | None = None,
        out: str | None = None,
        *,
        tidy: bool = False,
    ) -> str:
        """
        This method fetches aggregate price indices and either prints or writes them.

        Args:
            freq (str): Data frequency.
            indices (list[str] | None): Index name filter.
            start (str | None): Inclusive lower date bound.
            end (str | None): Inclusive upper date bound.
            wide (bool): One column per index when set.
            change (str | None): ``mom`` or ``yoy`` for percentage changes.
            out (str | None): If given, write here (format chosen by extension).
            tidy (bool): Use the tidy shape (``date``, series name,
                ``value``, ``unit``) instead of the default one.

        Returns:
            str: The rendered table, or a status line when ``out`` is used.
        """
        frame = self._wb.get_indices(
            freq=freq,
            indices=indices,
            start=_as_text(start),
            end=_as_text(end),
            wide=wide,
            change=change,
            tidy=tidy,
        )
        if out is None:
            return frame.to_string(index=wide)
        out = self._resolve_out(out)
        self._write(frame, out, wide, "indices")
        return f"Wrote {out}"

    def get_prices(
        self,
        freq: str = "monthly",
        commodities: list[str] | None = None,
        start: str | None = None,
        end: str | None = None,
        wide: bool = False,
        change: str | None = None,
        out: str | None = None,
        *,
        tidy: bool = False,
    ) -> str:
        """
        This method fetches prices and either prints them or writes them to ``out``.

        Args:
            freq (str): Data frequency.
            commodities (list[str] | None): Commodity filter (a JSON-style list
                on the command line).
            start (str | None): Inclusive lower date bound.
            end (str | None): Inclusive upper date bound.
            wide (bool): Return one column per commodity when set.
            change (str | None): ``mom`` or ``yoy`` for percentage changes.
            out (str | None): If given, write to this path instead of printing.
                The extension selects the format: ``.xlsx``/``.xls`` Excel,
                ``.parquet`` Parquet, ``.json`` JSON, anything else CSV.
            tidy (bool): Use the tidy shape (``date``, series name,
                ``value``, ``unit``) instead of the default one.

        Returns:
            str: The rendered table, or a status line when ``out`` is used.
        """
        if out is not None:
            out = self._resolve_out(out)
            # Route by extension so ``--out data.xlsx`` writes a real workbook
            # (etc.) instead of CSV content under the wrong name.
            low = out.lower()
            if low.endswith((".xlsx", ".xls")):
                writer = self._wb.to_excel
            elif low.endswith(".parquet"):
                writer = self._wb.to_parquet
            elif low.endswith(".json"):
                writer = self._wb.to_json
            else:
                writer = self._wb.to_csv
            writer(
                out,
                freq=freq,
                commodities=commodities,
                start=_as_text(start),
                end=_as_text(end),
                wide=wide,
                change=change,
                tidy=tidy,
            )
            return f"Wrote {out}"
        frame = self._wb.get_prices(
            freq=freq,
            commodities=commodities,
            start=_as_text(start),
            end=_as_text(end),
            wide=wide,
            change=change,
            tidy=tidy,
        )
        return frame.to_string(index=wide)

    def to_csv(
        self,
        path: str,
        freq: str = "monthly",
        commodities: list[str] | None = None,
        start: str | None = None,
        end: str | None = None,
        wide: bool = False,
        change: str | None = None,
        *,
        tidy: bool = False,
    ) -> str:
        """
        This method writes prices to a CSV file and reports where they went.

        Args:
            path (str): Destination CSV path.
            freq (str): Data frequency.
            commodities (list[str] | None): Commodity filter.
            start (str | None): Inclusive lower date bound.
            end (str | None): Inclusive upper date bound.
            wide (bool): Return one column per commodity when set.
            change (str | None): ``mom`` or ``yoy`` for percentage changes.
            tidy (bool): Use the tidy shape (``date``, series name,
                ``value``, ``unit``) instead of the default one.

        Returns:
            str: A status line naming the file written.
        """
        path = self._resolve_out(path)
        self._wb.to_csv(
            path,
            freq=freq,
            commodities=commodities,
            start=_as_text(start),
            end=_as_text(end),
            wide=wide,
            change=change,
            tidy=tidy,
        )
        return f"Wrote {path}"

    def to_excel(
        self,
        path: str,
        freq: str = "monthly",
        commodities: list[str] | None = None,
        start: str | None = None,
        end: str | None = None,
        wide: bool = False,
        change: str | None = None,
        *,
        tidy: bool = False,
    ) -> str:
        """
        This method writes prices to an Excel (.xlsx) workbook and reports where they went.

        Args:
            path (str): Destination ``.xlsx`` path.
            freq (str): Data frequency.
            commodities (list[str] | None): Commodity filter.
            start (str | None): Inclusive lower date bound.
            end (str | None): Inclusive upper date bound.
            wide (bool): Return one column per commodity when set.
            change (str | None): ``mom`` or ``yoy`` for percentage changes.
            tidy (bool): Use the tidy shape (``date``, series name,
                ``value``, ``unit``) instead of the default one.

        Returns:
            str: A status line naming the file written.
        """
        path = self._resolve_out(path)
        self._wb.to_excel(
            path,
            freq=freq,
            commodities=commodities,
            start=_as_text(start),
            end=_as_text(end),
            wide=wide,
            change=change,
            tidy=tidy,
        )
        return f"Wrote {path}"

    def to_parquet(
        self,
        path: str,
        freq: str = "monthly",
        commodities: list[str] | None = None,
        start: str | None = None,
        end: str | None = None,
        wide: bool = False,
        change: str | None = None,
        *,
        tidy: bool = False,
    ) -> str:
        """
        This method writes prices to a Parquet file and reports where they went.

        Args:
            path (str): Destination ``.parquet`` path.
            freq (str): Data frequency.
            commodities (list[str] | None): Commodity filter.
            start (str | None): Inclusive lower date bound.
            end (str | None): Inclusive upper date bound.
            wide (bool): Return one column per commodity when set.
            change (str | None): ``mom`` or ``yoy`` for percentage changes.
            tidy (bool): Use the tidy shape (``date``, series name,
                ``value``, ``unit``) instead of the default one.

        Returns:
            str: A status line naming the file written.
        """
        path = self._resolve_out(path)
        self._wb.to_parquet(
            path,
            freq=freq,
            commodities=commodities,
            start=_as_text(start),
            end=_as_text(end),
            wide=wide,
            change=change,
            tidy=tidy,
        )
        return f"Wrote {path}"

    def to_json(
        self,
        path: str,
        freq: str = "monthly",
        commodities: list[str] | None = None,
        start: str | None = None,
        end: str | None = None,
        wide: bool = False,
        change: str | None = None,
        *,
        tidy: bool = False,
    ) -> str:
        """
        This method writes prices to a JSON file and reports where they went.

        Args:
            path (str): Destination ``.json`` path.
            freq (str): Data frequency.
            commodities (list[str] | None): Commodity filter.
            start (str | None): Inclusive lower date bound.
            end (str | None): Inclusive upper date bound.
            wide (bool): Return one column per commodity when set.
            change (str | None): ``mom`` or ``yoy`` for percentage changes.
            tidy (bool): Use the tidy shape (``date``, series name,
                ``value``, ``unit``) instead of the default one.

        Returns:
            str: A status line naming the file written.
        """
        path = self._resolve_out(path)
        self._wb.to_json(
            path,
            freq=freq,
            commodities=commodities,
            start=_as_text(start),
            end=_as_text(end),
            wide=wide,
            change=change,
            tidy=tidy,
        )
        return f"Wrote {path}"

    def update_csv(
        self,
        path: str,
        freq: str = "monthly",
        commodities: list[str] | None = None,
        start: str | None = None,
        end: str | None = None,
        *,
        tidy: bool = False,
    ) -> str:
        """
        This method incrementally updates a long-format CSV and reports the row count.

        Args:
            path (str): Long-format CSV to create or update.
            freq (str): Data frequency.
            commodities (list[str] | None): Commodity filter.
            start (str | None): Inclusive lower date bound.
            end (str | None): Inclusive upper date bound.
            tidy (bool): Use the tidy shape (``date``, series name,
                ``value``, ``unit``) instead of the default one.

        Returns:
            str: A status line with the number of rows added or revised.
        """
        path = self._resolve_out(path)
        changed = self._wb.update_csv(
            path,
            freq=freq,
            commodities=commodities,
            start=_as_text(start),
            end=_as_text(end),
            tidy=tidy,
        )
        return f"Wrote {len(changed):,} new/revised rows -> {path}"

    def new_observations(
        self,
        existing: str,
        freq: str = "monthly",
        commodities: list[str] | None = None,
        start: str | None = None,
        end: str | None = None,
        include_revisions: bool = True,
        *,
        tidy: bool = False,
    ) -> str:
        """
        This method prints the rows missing from an existing long-format CSV.

        Args:
            existing (str): Path to the long CSV already held.
            freq (str): Data frequency.
            commodities (list[str] | None): Commodity filter.
            start (str | None): Inclusive lower date bound.
            end (str | None): Inclusive upper date bound.
            include_revisions (bool): Also surface revised values.
            tidy (bool): Use the tidy shape (``date``, series name,
                ``value``, ``unit``) instead of the default one.

        Returns:
            str: The missing rows rendered as text.
        """
        missing = self._wb.new_observations(
            existing,
            freq=freq,
            commodities=commodities,
            start=_as_text(start),
            end=_as_text(end),
            include_revisions=include_revisions,
            tidy=tidy,
        )
        return missing.to_string(index=False)


#: CLI parameters that carry series names, which may contain commas.
_NAME_ARGS = ("commodities", "indices")


def _names_arg(text: str) -> object:
    """
    This function parses a ``--commodities``/``--indices`` value, keeping a single name intact.

    Fire reads ``Coffee, Arabica`` as the tuple ``("Coffee", "Arabica")``, so a
    name with a comma would be split into two terms that match nothing. The
    documented forms are kept: a single name is plain text (commas and all),
    and several names are a bracketed list such as ``['Coffee, Arabica', 'Tin']``,
    which Fire parses as before. A comma outside brackets is therefore part of
    the name, not a separator.

    Args:
        text (str): The argument's raw command-line text.

    Returns:
        object: The parsed list for a bracketed list, otherwise ``text``.
    """
    from fire import parser  # For Fire's own parsing of every other value

    if text.lstrip().startswith("["):
        return parser.DefaultParseValue(text)
    return text


def _keep_names_as_text() -> None:
    """
    This function makes the CLI keep series names that contain a comma in one piece.

    Registers :func:`_names_arg` with python-fire for every :class:`_Cli`
    command that takes a parameter in :data:`_NAME_ARGS`. Fire stores the
    setting on the method itself, so calling this again is harmless. :func:`main`
    calls it; tests that drive Fire directly call it too.
    """
    from fire import decorators  # For attaching the name parse functions to commands

    for name, command in inspect.getmembers(_Cli, inspect.isfunction):
        if name.startswith("_"):
            continue
        params = inspect.signature(command).parameters
        if chosen := {arg: _names_arg for arg in _NAME_ARGS if arg in params}:
            decorators.SetParseFns(**chosen)(command)


def _bool_flags() -> list[str]:
    """
    This function returns the name of every boolean parameter of the CLI.

    Collected from the signatures of :class:`_Cli`'s constructor and commands,
    so a new boolean flag is covered without being listed by hand.

    Returns:
        list[str]: The parameter names, such as ``"wide"`` and ``"tidy"``.
    """
    flags = {
        param.name
        for name, method in inspect.getmembers(_Cli, inspect.isfunction)
        if name == "__init__" or not name.startswith("_")
        for param in inspect.signature(method).parameters.values()
        if isinstance(param.default, bool)
    }
    return sorted(flags)


def _bind_bool_flags(argv: list[str]) -> list[str]:
    """
    This function pins each bare boolean flag to ``True`` wherever it appears.

    Fire lets a bare ``--flag`` take the next word as its value, so
    ``get-prices --wide annual`` read ``annual`` as the value of ``--wide``
    and returned monthly data, and ``to-csv --wide a.csv`` swallowed the path.
    Each bare boolean flag (``--wide``, ``--tidy``, ``--include-revisions``, in
    either spelling) becomes ``--wide=True``; ``--wide=False`` and
    ``--nowide`` are left alone, as are arguments after a standalone ``--``
    (Fire's own flags such as ``--help``).

    Args:
        argv (list[str]): The command-line arguments, without the program name.

    Returns:
        list[str]: A new argument list with the boolean flags bound explicitly.
    """
    spellings: dict[str, str] = {}
    for flag in _bool_flags():
        bound = f"--{flag}=True"
        spellings[f"--{flag}"] = bound
        spellings[f"--{flag.replace('_', '-')}"] = bound
    out: list[str] = []
    for i, arg in enumerate(argv):
        if arg == "--":
            return out + argv[i:]
        out.append(spellings.get(arg, arg))
    return out


def main() -> None:
    """
    This function runs the Fire-generated command-line interface.

    Every method of :class:`_Cli` becomes a subcommand and its parameters become
    flags, generated automatically by Fire — there is no hand-written argument
    parsing. For example::

        worldbank-commodities list-commodities --freq monthly
        worldbank-commodities get-prices --freq monthly --wide
        worldbank-commodities to-csv prices.csv --freq monthly
        worldbank-commodities update-csv prices.csv --freq monthly
        worldbank-commodities new-observations prices.csv --freq monthly

    Raises:
        SystemExit: With code 1 after printing a concise message for an expected
            error (unknown commodity or frequency, an argument of the wrong type,
            changed page layout, malformed CSV, a network failure, a missing
            output directory); Fire also raises ``SystemExit`` for CLI usage
            errors.
    """
    # Imported lazily so importing the library does not pull in Fire until the
    # CLI is actually invoked.
    import fire  # For building the command line from the facade

    _keep_names_as_text()
    try:
        fire.Fire(
            _Cli,
            name="worldbank-commodities",
            command=_bind_bool_flags(sys.argv[1:]),
        )
    except (
        ValueError,
        TypeError,
        RuntimeError,
        requests.RequestException,
        OSError,
    ) as exc:
        # Turn expected, user-facing errors (an unknown commodity or frequency,
        # an argument of the wrong type, a changed page layout, a malformed CSV,
        # a network failure, a missing output directory) into a concise message
        # rather than dumping a full Python traceback on the user. The traceback
        # still goes to the log (shown with --log-level DEBUG, always in
        # --log-file).
        _log.debug("Command failed", exc_info=True)
        print(f"Error: {exc}", file=sys.stderr)  # ruff: ignore[print]
        raise SystemExit(1) from exc


def cli() -> None:
    """
    This function runs the ``worldbank-commodities`` console script (and ``python -m worldbank_commodities``).

    The console-script wrapper passes the entry point's return value to
    ``sys.exit``; this returns ``None``, so a successful command exits 0
    after Fire has printed its output.
    """
    main()
