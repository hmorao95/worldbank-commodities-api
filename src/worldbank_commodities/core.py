"""
Client and helpers for extracting World Bank "Pink Sheet" commodity prices.

This module wraps the World Bank Commodity Markets ("Pink Sheet") datasets, which
are published as Excel workbooks rather than a queryable API. The World Bank
distributes monthly and annual price series for crude oil, natural gas, coal,
metals, precious metals, fertilizers and a broad range of agricultural products,
but the download URLs embed a hash that changes every month, and the worksheets
carry several title rows plus a two-row (name and unit) header. This module
hides all of that behind a small, typed client.

Concretely, :class:`WorldBankCommodities`:

  * scrapes the official Commodity Markets page for the *current* workbook URLs
    (using ``requests``) instead of relying on hardcoded links that expire,
  * downloads the workbooks and parses their awkward multi-row headers into tidy
    ``pandas`` DataFrames, in either long or wide shape,
  * caches the raw workbook on disk (and parsed frames in memory) so repeat calls
    are cheap,
  * exposes commodity metadata, name/date filtering, CSV export, and incremental
    "only fetch what changed" helpers.

The module also defines a small :class:`_Cli` facade that `python-fire
<https://github.com/google/python-fire>`_ turns into a command-line interface.

Data source (public, no API key required):
    https://www.worldbank.org/en/research/commodity-markets

Example:
    >>> from worldbank_commodities import WorldBankCommodities
    >>> wb = WorldBankCommodities()
    >>> wb.list_commodities()  # names + units
    >>> wb.get_prices(freq="monthly")  # tidy long DataFrame
    >>> wb.get_prices(  # wide, filtered
    ...     freq="monthly",
    ...     commodities=["Crude oil, Brent", "Natural gas, Europe"],
    ...     start="2000-01",
    ...     wide=True,
    ... )
    >>> wb.to_csv("commodities_monthly.csv", freq="monthly")

Command line:
    worldbank-commodities list-commodities
    worldbank-commodities to-csv prices.csv --freq monthly
    worldbank-commodities update-csv prices.csv --freq monthly
"""

from __future__ import (  # Enables modern (PEP 604 / postponed) annotations.
    annotations,
)

import enum  # Defines the DEFAULT_CACHE_DIR sentinel.
import inspect  # Finds the CLI's boolean and name parameters.
import io  # Wraps the downloaded workbook bytes as a file object for pandas.
import logging  # Reports downloads, cache hits and parsing progress.
import random  # Jitters the retry backoff so clients do not retry in lockstep.
import re  # Extracts workbook links and matches the "(unit)" header cells.
import sys  # Writes clean CLI error messages to stderr.
import threading  # Lets threads share one request budget per host.
import time  # Cache freshness (mtime), request timing and retry waits.
from dataclasses import dataclass  # Builds the immutable Commodity value type.
from pathlib import Path  # Cross-platform filesystem paths for the cache/CSVs.
from typing import TYPE_CHECKING, Any, ClassVar, Literal, overload  # Typing.
from urllib.parse import urlsplit  # Finds the host a request goes to.

import pandas as pd  # The core tabular data type used throughout the module.
import requests  # HTTP client for scraping the page and downloading workbooks.

if TYPE_CHECKING:
    # Imported only for type checking to keep the runtime import graph small;
    # ``Iterable`` is used purely in annotations.
    from collections.abc import Iterable

    # polars is an optional extra, imported lazily at runtime (``_as_polars``).
    import polars as pl

# Only the public surface is exported; helpers and the CLI facade stay private.
__all__ = [
    "DEFAULT_CACHE_DIR",
    "RATE_LIMIT",
    "Commodity",
    "RateLimit",
    "RateLimitError",
    "WorldBankCommodities",
]


class _DefaultCacheDir(enum.Enum):
    """
    Type of :data:`DEFAULT_CACHE_DIR`, the default ``cache_dir`` argument.

    A one-member enum rather than a ``Path``, so the home directory is looked up
    when a client is built rather than when the module is imported.
    """

    DEFAULT = "default"

    def __repr__(self) -> str:
        """
        Show the public name in signatures and ``help()``.

        Returns:
            str: ``"DEFAULT_CACHE_DIR"``.
        """
        return "DEFAULT_CACHE_DIR"


DEFAULT_CACHE_DIR = _DefaultCacheDir.DEFAULT
"""
Default ``cache_dir``: cache in ``~/.cache/worldbank_commodities``.

The home directory is resolved when the client is constructed, not at import.
Pass ``cache_dir=None`` (or ``""``) instead to turn the on-disk cache off.
"""

# Official Commodity Markets landing page. We scrape it for the current workbook
# links rather than hardcoding URLs, because the World Bank rotates the hash in
# each URL every month, which would otherwise break the client on every update.
_LANDING_PAGE = "https://www.worldbank.org/en/research/commodity-markets"

# Matches the absolute ".xlsx" links to the Pink Sheet workbooks on that page.
# The character class stops the match at the first quote, angle bracket or space
# so surrounding HTML is not captured.
_XLSX_RE = re.compile(r"https://thedocs\.worldbank\.org[^\"'<> ]+\.xlsx")

# Some World Bank endpoints reject requests that lack a browser-like User-Agent,
# so we always send one to avoid being served an error page instead of the file.
_USER_AGENT = (
    "Mozilla/5.0 (compatible; worldbank-commodities-wrapper/1.0; "
    "+https://www.worldbank.org/en/research/commodity-markets)"
)

# Retry policy. Rate limiting (429) and server-side hiccups (5xx gateway and
# availability errors) are retried; every other 4xx means the request itself is
# wrong and fails at once.
_MAX_RETRIES = 4  # retries after the first attempt, so five attempts in all
_RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
# Statuses whose numeric ``Retry-After`` header sets the wait.
_RETRY_AFTER_STATUSES = frozenset({429, 503})
_RETRY_BACKOFF = 1.0  # first wait in seconds; doubled for each further retry
_RETRY_MAX_WAIT = 30.0  # cap on any single backoff wait
# Longest server ``Retry-After`` that is waited out in full. A longer one is not
# retried early: the answer is returned (and raised by ``raise_for_status``).
_RETRY_MAX_RETRY_AFTER = 120.0
# Transport failures worth another try (a refused or dropped connection, a
# timeout, a truncated body); anything else, such as a malformed URL, is not.
_RETRY_ERRORS = (
    requests.ConnectionError,
    requests.Timeout,
    requests.exceptions.ChunkedEncodingError,
)


class RateLimitError(ValueError):
    """A caller asked for a faster request rate than :data:`RATE_LIMIT` allows."""


@dataclass(frozen=True)
class RateLimit:
    """
    A request limit and where it is stated.

    The client spaces its requests to each host by at least :attr:`interval`
    seconds. It is a small local copy of the ``RateLimit`` of the author's
    ``wrapkit`` package: this package is published on PyPI and so cannot depend
    on ``wrapkit``, which is only installable from git.

    Attributes:
        requests_per_second (float): Fastest rate allowed.
        source (str): Where the limit is stated, or why it was chosen.
    """

    requests_per_second: float
    source: str = ""

    def __post_init__(self) -> None:
        """
        Reject a rate that is not positive.

        Raises:
            ValueError: If ``requests_per_second`` is zero, negative or NaN.
        """
        if not self.requests_per_second > 0:
            msg = (
                "RateLimit.requests_per_second must be positive, "
                f"got {self.requests_per_second!r}."
            )
            raise ValueError(msg)

    @property
    def interval(self) -> float:
        """
        Minimum seconds between two requests to the same host.

        Returns:
            float: ``1 / requests_per_second``.
        """
        return 1.0 / self.requests_per_second

    def describe(self) -> str:
        """
        Return the limit in words, for error messages.

        Returns:
            str: For example ``"1 request every 1 s (no published limit; ...)"``.
        """
        text = f"1 request every {self.interval:g} s"
        return f"{text} ({self.source})" if self.source else text


#: The request limit this client keeps to, per host (``www.worldbank.org`` for
#: the landing page, ``thedocs.worldbank.org`` for the workbooks). The World
#: Bank publishes no number; its terms forbid use that "exceeds reasonable
#: request volume", so the client allows at most one request per second.
RATE_LIMIT = RateLimit(
    requests_per_second=1.0,
    source=(
        "no published limit; the World Bank terms "
        "(https://www.worldbank.org/ext/en/legal/terms-conditions, read "
        "2026-12-05) forbid exceeding a reasonable request volume; client default"
    ),
)


class _HostState:
    """When the last request to one host was sent, shared by every client."""

    def __init__(self) -> None:
        """Start with no request recorded."""
        self.last: float | None = None
        self.lock = threading.Lock()


# One state per host, so every client in this process (and every thread)
# draws on the same budget for that host.
_HOSTS: dict[str, _HostState] = {}
_HOSTS_LOCK = threading.Lock()


def _throttle_sleep(seconds: float) -> None:
    """
    Sleep for the throttle (a seam: tests record throttle waits separately).

    Args:
        seconds (float): How long to sleep.
    """
    time.sleep(seconds)


class _Throttle:
    """
    Keep requests to each host at least ``interval`` seconds apart.

    :data:`RATE_LIMIT` is a hard ceiling: a caller's rate may only be slower,
    and ``None`` or ``0`` means the limit's own rate, so the throttle cannot be
    turned off. Requests to the same host share one history in this process,
    across clients and threads. Separate processes are not coordinated.
    """

    def __init__(self, requests_per_second: float | None, limit: RateLimit) -> None:
        """
        Set the spacing.

        Args:
            requests_per_second (float | None): The caller's rate; ``None`` or
                ``0`` for the limit's rate.
            limit (RateLimit): The limit, never exceeded.

        Raises:
            RateLimitError: If ``requests_per_second`` is faster than ``limit``
                allows, or negative.
        """
        if requests_per_second is not None and requests_per_second < 0:
            msg = f"requests_per_second must be 0 or more, not {requests_per_second}"
            raise RateLimitError(msg)
        asked = 1.0 / requests_per_second if requests_per_second else 0.0
        if asked and asked < limit.interval - 1e-9:
            msg = (
                f"requests_per_second={requests_per_second} exceeds the "
                f"provider's limit: {limit.describe()}."
            )
            raise RateLimitError(msg)
        self.limit = limit
        self.interval = max(asked, limit.interval)

    def wait(self, url: str) -> None:
        """
        Sleep just enough to keep the spacing to ``url``'s host, then record it.

        Args:
            url (str): The URL about to be requested.
        """
        host = urlsplit(url).netloc.lower()
        with _HOSTS_LOCK:
            state = _HOSTS.setdefault(host, _HostState())
        with state.lock:
            if state.last is not None:
                wait = self.interval - (time.monotonic() - state.last)
                if wait > 0:
                    _log.debug("Throttling %s: sleeping %.3fs", host, wait)
                    _throttle_sleep(wait)
            state.last = time.monotonic()


# Tokens the World Bank uses in the sheets to mean "not available"; each must be
# converted to NaN. The ellipsis shows up both as the proper Unicode character
# and as a mojibake replacement byte, depending on the workbook's encoding, so
# both are listed here.
# Coarse end bounds read as whole periods by _period_end: "2005", "2005-06",
# "2005-Q2" (also "2005Q2").
_PERIOD_RE = re.compile(
    r"(?P<year>\d{4})(?:-(?P<month>0[1-9]|1[0-2])|-?[Qq](?P<quarter>[1-4]))?"
)

_NA_TOKENS = {"", "..", "...", "…", "�", "n/a", "na", "-"}

# The package logger. As a library it only emits records; the NullHandler keeps
# them silent until an application (or the CLI, see ``_configure_logging``)
# attaches a handler, e.g. ``logging.getLogger("worldbank_commodities").setLevel("DEBUG")``.
_log = logging.getLogger("worldbank_commodities")
_log.addHandler(logging.NullHandler())

# Levels accepted by the CLI's ``--log-level`` flag.
_LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")

# Marks the handlers the CLI installs, so reconfiguring replaces them instead of
# stacking duplicates.
_CLI_HANDLER_FLAG = "_worldbank_commodities_cli_handler"


def _jitter() -> float:
    """
    Return a random factor that spreads retry waits by plus or minus 20%.

    Clients that failed together would otherwise retry together; the jitter
    breaks that up. Tests patch this to 1.0 to get exact waits.

    Returns:
        float: A factor between 0.8 and 1.2.
    """
    return random.uniform(0.8, 1.2)  # ruff: ignore[suspicious-non-cryptographic-random-usage] - jitter, not crypto


def _retry_wait(attempt: int, status: int | None, retry_after: str | None) -> float:
    """
    Return how long to wait before retrying after failed attempt ``attempt``.

    A numeric ``Retry-After`` header on a 429 or 503 answer wins (HTTP-date
    values are not parsed and fall back to the backoff). Otherwise the wait is
    exponential: about 1s, 2s, 4s, 8s for attempts 1 to 4, jittered, capped at
    ``_RETRY_MAX_WAIT`` seconds. A ``Retry-After`` is honoured in full up to
    ``_RETRY_MAX_RETRY_AFTER`` seconds (a longer one is never retried, see
    :func:`_retry_after_too_long`).

    Args:
        attempt (int): The attempt that just failed, starting at 1.
        status (int | None): Its HTTP status, or ``None`` for a transport error.
        retry_after (str | None): Its ``Retry-After`` header, if any.

    Returns:
        float: Seconds to wait.
    """
    if status in _RETRY_AFTER_STATUSES and retry_after:
        try:
            seconds = float(retry_after.strip())
        except ValueError:
            seconds = -1.0
        if seconds >= 0:  # also False for NaN
            return min(seconds, _RETRY_MAX_RETRY_AFTER)
    return min(_RETRY_BACKOFF * 2.0 ** (attempt - 1) * _jitter(), _RETRY_MAX_WAIT)


def _retry_after_too_long(status: int, retry_after: str | None) -> bool:
    """
    Tell whether the server asks for a longer wait than the client honours.

    Args:
        status (int): The HTTP status.
        retry_after (str | None): Its ``Retry-After`` header, if any.

    Returns:
        bool: ``True`` for a numeric ``Retry-After`` on a 429 or 503 above
        ``_RETRY_MAX_RETRY_AFTER`` seconds.
    """
    if status not in _RETRY_AFTER_STATUSES or not retry_after:
        return False
    try:
        return float(retry_after.strip()) > _RETRY_MAX_RETRY_AFTER
    except ValueError:
        return False


def _period_end(value: object) -> pd.Timestamp:
    """
    Return the last day of the period an inclusive ``end`` bound names.

    A bound is a period: ``"2005"`` runs through 2005-12-31, ``"2005-06"``
    through 2005-06-30 and ``"2005-Q2"`` (or ``"2005Q2"``) through 2005-06-30.
    Anything else (a day such as ``"2005-06-15"``, or another format pandas
    understands) is parsed by :func:`pandas.to_datetime` and kept as is. A start
    bound needs no helper: pandas already reads ``"2005"`` as its first day.

    Args:
        value (object): The bound; a bare int such as ``2005`` (as python-fire
            passes it) is read as text, i.e. as that year.

    Returns:
        pd.Timestamp: Midnight of the period's last day.
    """
    text = str(value).strip()
    match = _PERIOD_RE.fullmatch(text)
    if match is None:
        return pd.Timestamp(pd.to_datetime(text))
    if match["quarter"]:
        freq = "Q"
    elif match["month"]:
        freq = "M"
    else:
        freq = "Y"
    period = pd.Period(text.upper().replace("-Q", "Q"), freq=freq)
    return period.end_time.normalize()


@dataclass(frozen=True)
class Commodity:
    """
    Immutable metadata describing a single commodity price series.

    Each column in a Pink Sheet worksheet corresponds to one commodity, labelled
    by a human-readable name and quoted in a specific unit. This small value type
    pairs those two pieces of information so callers can present or look up series
    without re-parsing the workbook. It is declared with ``@dataclass(frozen=True)``
    to make instances hashable and safe to reuse.

    Attributes:
        name (str): Human-readable series name, e.g. ``"Crude oil, Brent"``.
        unit (str): Unit of quotation with the surrounding parentheses stripped,
            e.g. ``"$/bbl"``.
    """

    name: str
    unit: str

    def __str__(self) -> str:  # pragma: no cover - cosmetic
        """
        Return a compact ``"name (unit)"`` representation of the series.

        Returns:
            str: The commodity name followed by its unit in parentheses.
        """
        return f"{self.name} ({self.unit})"


class WorldBankCommodities:
    """
    Client for downloading and parsing World Bank Pink Sheet price data.

    This class is the main entry point of the package. A single instance can
    discover the current workbook URLs, download and cache the workbooks, parse
    them into tidy DataFrames, and serve incremental "only what changed" updates.
    Network access, on-disk caching and in-memory memoisation are all handled
    internally, so most callers only ever touch :meth:`list_commodities`,
    :meth:`get_prices`, :meth:`to_csv`, :meth:`update_csv` and
    :meth:`new_observations`.

    Args:
        cache_dir (str | Path | None): Directory used to cache the downloaded
            Excel workbooks. Defaults to :data:`DEFAULT_CACHE_DIR`, i.e.
            ``~/.cache/worldbank_commodities`` (resolved when the client is
            built). ``None`` (or ``""``) disables on-disk caching entirely.
        cache_ttl_hours (float): How long a cached workbook is considered fresh.
            The Pink Sheet updates monthly, so the 24-hour default rarely serves
            stale data while still avoiding needless downloads.
        timeout (float): Per-request timeout in seconds for both the page scrape
            and the workbook download.
        session (requests.Session | None): Optional pre-configured session, for
            example one already set up to route through a corporate proxy. When
            omitted a fresh session is created.
        max_retries (int): How often a transient failure (HTTP 429, 500, 502,
            503, 504, a connection error or a timeout) is retried, for both the
            page scrape and the workbook download, with exponential backoff
            (about 1s, 2s, 4s, 8s, jittered, capped at 30s; a numeric
            ``Retry-After`` on 429/503 is waited out in full up to 120s, and a
            longer one is not retried). Other 4xx answers are never
            retried. ``0`` disables retries. The retries are done by this
            client, so they also apply to a supplied ``session``; pass 0 if that
            session already retries on its own.
        requests_per_second (float | None): Request rate per host, every
            attempt included. ``None`` (or ``0``) means the fastest rate
            :data:`RATE_LIMIT` allows, one request per second; a slower rate
            is allowed, a faster one raises :class:`RateLimitError`. Clients
            in one process share the budget for each host.
    """

    # The monthly and annual workbooks name their price worksheets differently,
    # so map each supported frequency to the exact sheet holding its price table.
    # Both annual variants (nominal and real) live in the same annual workbook.
    _SHEETS: ClassVar[dict[str, str]] = {
        "monthly": "Monthly Prices",
        "annual": "Annual Prices (Nominal)",
        "annual_real": "Annual Prices (Real)",
    }

    # The corresponding aggregate price-index sheets (base 2010 = 100). These
    # live in the same workbooks as the prices, under a different sheet name.
    _INDEX_SHEETS: ClassVar[dict[str, str]] = {
        "monthly": "Monthly Indices",
        "annual": "Annual Indices (Nominal)",
        "annual_real": "Annual Indices (Real)",
    }

    # The single worksheet holding the free-text series descriptions.
    _DESCRIPTION_SHEET: ClassVar[str] = "Description"

    # The pair of columns that uniquely identifies a single observation. Used by
    # the incremental helpers to decide which rows are new, revised or duplicated.
    _KEY_COLUMNS: ClassVar[list[str]] = ["commodity", "date"]

    def __init__(
        self,
        cache_dir: str | Path | _DefaultCacheDir | None = DEFAULT_CACHE_DIR,
        cache_ttl_hours: float = 24.0,
        timeout: float = 60.0,
        session: requests.Session | None = None,
        max_retries: int = _MAX_RETRIES,
        requests_per_second: float | None = None,
    ) -> None:
        """
        Initialise the client and prepare the cache directory and session.

        See the class docstring for a description of each argument. The
        constructor performs no network access; it only sets up the cache
        location, the HTTP session (adding a browser-like User-Agent) and the
        in-memory caches.

        Args:
            cache_dir (str | Path | None): Where to cache workbooks; omit it
                (or pass :data:`DEFAULT_CACHE_DIR`) for the default, ``None``
                to disable disk caching.
            cache_ttl_hours (float): Freshness window for cached workbooks.
            timeout (float): Per-request timeout in seconds.
            session (requests.Session | None): Optional pre-built HTTP session.
                A User-Agent you set on it is kept; the ``requests`` default
                is replaced with the browser-like one.
            max_retries (int): Retries of a transient failure; 0 disables them.
            requests_per_second (float | None): Request rate per host; ``None``
                for the fastest rate :data:`RATE_LIMIT` allows.

        Raises:
            ValueError: If ``max_retries`` is negative.
            RateLimitError: If ``requests_per_second`` is faster than
                :data:`RATE_LIMIT` allows.
        """
        if max_retries < 0:
            msg = f"max_retries must be 0 or more, not {max_retries}"
            raise ValueError(msg)
        self.max_retries = max_retries
        # Every request (each retry included) waits on this throttle first.
        self._throttle = _Throttle(requests_per_second, RATE_LIMIT)
        # A literal ``None`` means "use the default per-user cache directory";
        # any other falsy value (e.g. "") disables caching below.
        # None (or any falsy value) disables the cache; the sentinel default is
        # resolved here, not at import, so a patched ``Path.home`` is honoured.
        if isinstance(cache_dir, _DefaultCacheDir):
            cache_dir = Path.home() / ".cache" / "worldbank_commodities"
        self.cache_dir = Path(cache_dir) if cache_dir else None
        # Create the directory up front so later writes never race on it.
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)

        # Store the TTL in seconds because that is what ``time.time()`` returns.
        self.cache_ttl_seconds = cache_ttl_hours * 3600.0
        self.timeout = timeout
        self.session = session or requests.Session()
        # A new Session already names itself "python-requests/x.y.z", so only
        # a missing header or that default is replaced; any other User-Agent
        # is the caller's own and is kept.
        current = self.session.headers.get("User-Agent")
        if current is None or current == requests.utils.default_user_agent():
            self.session.headers["User-Agent"] = _USER_AGENT

        # In-memory memoisation so repeated calls within one process are free:
        # discovered URLs, parsed long frames, and per-frequency commodity lists.
        self._url_cache: dict[str, str] = {}
        self._frame_cache: dict[str, pd.DataFrame] = {}
        self._meta_cache: dict[str, list[Commodity]] = {}

    # ------------------------------------------------------------------ #
    # HTTP
    # ------------------------------------------------------------------ #
    def _get(self, url: str) -> requests.Response:
        """
        GET ``url``, retrying transient failures, and return the last response.

        HTTP 429/500/502/503/504 and connection errors or timeouts are retried
        up to :attr:`max_retries` times (see :func:`_retry_wait` for the waits),
        each retry logged at WARNING. Every attempt first waits on the client's
        throttle, so the spacing to the host is kept on retries too. Once the
        retries are used up, or the server asks for a ``Retry-After`` longer
        than 120 seconds, the last response is returned, for the caller's
        ``raise_for_status``, or the last transport error is raised as is.

        Args:
            url (str): The absolute request URL.

        Returns:
            requests.Response: The final response, whatever its status.

        Raises:
            requests.RequestException: On a transport error that is not
                retried, or that persists through every retry.
        """
        attempts = self.max_retries + 1
        attempt = 1
        while True:
            self._throttle.wait(url)
            _log.debug("GET %s", url)
            started = time.monotonic()
            try:
                resp = self.session.get(url, timeout=self.timeout)
            except requests.RequestException as exc:
                if attempt >= attempts or not isinstance(exc, _RETRY_ERRORS):
                    raise
                reason = type(exc).__name__
                wait = _retry_wait(attempt, None, None)
            else:
                _log.debug(
                    "HTTP %s for %s in %.2fs",
                    resp.status_code,
                    url,
                    time.monotonic() - started,
                )
                if attempt >= attempts or resp.status_code not in _RETRY_STATUSES:
                    return resp
                retry_after = resp.headers.get("Retry-After")
                if _retry_after_too_long(resp.status_code, retry_after):
                    _log.warning(
                        "GET %s: server asks to retry after %ss, longer than "
                        "%.0fs; not retrying",
                        url,
                        retry_after,
                        _RETRY_MAX_RETRY_AFTER,
                    )
                    return resp
                reason = f"HTTP {resp.status_code}"
                wait = _retry_wait(attempt, resp.status_code, retry_after)
            attempt += 1
            _log.warning(
                "Retrying GET %s in %.1fs (attempt %d/%d): %s",
                url,
                wait,
                attempt,
                attempts,
                reason,
            )
            time.sleep(wait)

    # ------------------------------------------------------------------ #
    # URL discovery
    # ------------------------------------------------------------------ #
    def discover_urls(self, force: bool = False) -> dict[str, str]:
        """
        Find the current monthly and annual workbook download URLs.

        The URLs change every month, so instead of hardcoding them this method
        fetches the Commodity Markets landing page and extracts the ``.xlsx``
        links from its HTML. Results are memoised for the lifetime of the client
        so subsequent calls do not re-fetch the page.

        Args:
            force (bool): Re-scrape the page even if URLs were already discovered
                during this session.

        Returns:
            dict[str, str]: A mapping such as ``{"monthly": <url>, "annual":
            <url>}``. Either key may be absent if the page only exposes one of
            the two workbooks.

        Raises:
            RuntimeError: If no Pink Sheet ``.xlsx`` links are found at all, which
                usually means the page layout has changed.
        """
        # Serve the memoised result unless the caller explicitly forces a fetch.
        if self._url_cache and not force:
            return self._url_cache

        resp = self._get(_LANDING_PAGE)
        resp.raise_for_status()

        # Sort the matches for determinism: if the page ever lists more than one
        # candidate per frequency we must pick the same one on every run. Links
        # mentioning "historical" (the full back-series workbook) are preferred
        # by sorting them first.
        found = sorted(
            set(_XLSX_RE.findall(resp.text)),
            key=lambda u: (0 if "historical" in u.lower() else 1, u),
        )

        # Bucket each discovered link by frequency using its filename. Thanks to
        # the deterministic ordering above, ``setdefault`` keeps the first (i.e.
        # preferred) match for each frequency.
        urls: dict[str, str] = {}
        for url in found:
            low = url.lower()
            if "monthly" in low:
                urls.setdefault("monthly", url)
            elif "annual" in low:
                urls.setdefault("annual", url)
        if not urls:
            msg = (
                "Could not find any Pink Sheet .xlsx links on "
                f"{_LANDING_PAGE}. The page layout may have changed."
            )
            raise RuntimeError(msg)
        _log.debug("Discovered workbook URLs: %s", urls)
        self._url_cache = urls
        return urls

    def _resolve_url(self, freq: str) -> str:
        """
        Return the workbook download URL backing a given frequency.

        Both annual variants (nominal and real) are stored in the same annual
        workbook, so this collapses any ``"annual*"`` frequency onto the single
        annual URL and everything else onto the monthly URL.

        Args:
            freq (str): One of the keys in :attr:`_SHEETS`.

        Returns:
            str: The download URL for the monthly or annual workbook.

        Raises:
            RuntimeError: If the required workbook URL was not discovered.
        """
        urls = self.discover_urls()
        # Collapse "annual" and "annual_real" onto the shared annual workbook.
        key = "annual" if freq.startswith("annual") else "monthly"
        if key not in urls:
            msg = f"No {key!r} workbook URL discovered ({urls})."
            raise RuntimeError(msg)
        return urls[key]

    # ------------------------------------------------------------------ #
    # Download + cache
    # ------------------------------------------------------------------ #
    def _download_workbook(self, freq: str) -> bytes:
        """
        Return the raw workbook bytes for a frequency, using the disk cache.

        A fresh copy (younger than the configured TTL) on disk is reused; a cache
        miss or an expired file triggers a download that is then persisted for
        next time. Caching is skipped entirely when the client was built without
        a cache directory.

        Args:
            freq (str): One of the keys in :attr:`_SHEETS`.

        Returns:
            bytes: The ``.xlsx`` workbook file contents.
        """
        # Monthly and both annual variants share one workbook file each, so the
        # cache is keyed by "monthly" / "annual" rather than by ``freq``.
        key = "annual" if freq.startswith("annual") else "monthly"
        cache_file = self.cache_dir / f"CMO-{key}.xlsx" if self.cache_dir else None

        # Reuse the cached copy while it is still within its freshness window.
        if cache_file and cache_file.exists():
            age = time.time() - cache_file.stat().st_mtime
            if age < self.cache_ttl_seconds:
                _log.debug("Cache hit: %s (age %.0fs)", cache_file.name, age)
                return cache_file.read_bytes()
            _log.debug("Cache expired: %s (age %.0fs)", cache_file.name, age)

        # Cache miss or stale file: download a fresh copy and persist it so the
        # next call (in this or a later process) can reuse it.
        # Only a successful answer gets past ``raise_for_status``, so a failed
        # download is never cached.
        url = self._resolve_url(freq)
        resp = self._get(url)
        resp.raise_for_status()
        content = resp.content
        _log.info("Downloaded the %s workbook (%d bytes)", key, len(content))
        if cache_file:
            cache_file.write_bytes(content)
        return content

    # ------------------------------------------------------------------ #
    # Parsing
    # ------------------------------------------------------------------ #
    @staticmethod
    def _find_header_rows(raw: pd.DataFrame) -> tuple[int, int, int]:
        """
        Locate the header rows within a raw, positionally-indexed worksheet.

        The workbooks begin with a variable number of title and description rows,
        so the header is not at a fixed position. The reliable anchor is the
        *units* row, whose cells look like ``($/bbl)`` or ``($/mt)``. The
        commodity names sit on the row directly above it, and the data starts on
        the row directly below.

        Args:
            raw (pd.DataFrame): The worksheet read with ``header=None`` so every
                cell is addressed positionally.

        Returns:
            tuple[int, int, int]: A ``(names_row, units_row, first_data_row)``
            triple of zero-based row indices.

        Raises:
            RuntimeError: If no plausible units row can be located.
        """
        # A cell counts as a "unit" when it is entirely wrapped in parentheses.
        unit_re = re.compile(r"^\s*\(.*\)\s*$")
        best_row, best_score = None, 0
        # Only the first handful of rows can be headers, so scan those and choose
        # the row containing the most parenthesised cells as the units row. The
        # first column is skipped because it holds the period label, not a unit.
        for i in range(min(15, len(raw))):
            cells = [str(c) for c in raw.iloc[i, 1:] if pd.notna(c)]
            if not cells:
                continue
            score = sum(bool(unit_re.match(c)) for c in cells)
            if score > best_score:
                best_score, best_row = score, i
        if best_row is None:
            msg = "Could not locate the units header row."
            raise RuntimeError(msg)
        # Names are one row above the units, data one row below.
        return best_row - 1, best_row, best_row + 1

    @staticmethod
    def _parse_period(series: pd.Series, freq: str) -> pd.Series:
        """
        Convert the first-column period labels into period-start Timestamps.

        The label format depends on the frequency: monthly sheets use
        ``"1960M01"`` while annual sheets use a bare four-digit year. Both are
        normalised here to a Timestamp at the start of the period. Labels that do
        not parse (blank or footnote rows) become ``NaT`` so callers can drop
        them.

        Args:
            series (pd.Series): The raw first column of the data block.
            freq (str): ``"monthly"`` selects the ``YYYYMmm`` parser; any other
                value is treated as annual and parses a four-digit year.

        Returns:
            pd.Series: Period-start Timestamps, with unparseable labels as
            ``NaT``.
        """
        # Normalise to trimmed strings before applying a format-specific parser.
        s = series.astype(str).str.strip()
        if freq == "monthly":
            # Monthly labels look like "1960M01"; rewrite the "M" to a dash so
            # the value matches the "%Y-%m" format ("1960-01").
            dt = pd.to_datetime(
                s.str.replace(r"M", "-", regex=True), format="%Y-%m", errors="coerce"
            )
        else:
            # Annual labels are a bare year such as "1960"; pull out the four
            # digits (ignoring any stray footnote characters) and parse the year.
            dt = pd.to_datetime(
                s.str.extract(r"(\d{4})")[0], format="%Y", errors="coerce"
            )
        return dt

    def _load(
        self, freq: str, kind: str = "prices"
    ) -> tuple[pd.DataFrame, list[Commodity]]:
        """
        Download, parse and memoise a price or index table for a frequency.

        This is the workhorse that ties the download, header detection and
        reshaping steps together, then caches the result in memory so subsequent
        calls for the same frequency and kind are instant.

        Args:
            freq (str): One of the keys in :attr:`_SHEETS`.
            kind (str): ``"prices"`` reads the price sheet; ``"indices"`` reads
                the aggregate price-index sheet.

        Returns:
            tuple[pd.DataFrame, list[Commodity]]: The parsed long DataFrame
            (columns ``[date, commodity, price, unit]``, plus ``mdates`` for the
            monthly frequency) and the list of series metadata.

        Raises:
            ValueError: If ``freq`` is not a supported frequency.
        """
        # Fast path: this (kind, freq) has already been parsed in this process.
        cache_key = f"{kind}:{freq}"
        if cache_key in self._frame_cache:
            _log.debug("Reusing parsed %s %s from memory", freq, kind)
            return self._frame_cache[cache_key], self._meta_cache[cache_key]

        sheets = self._INDEX_SHEETS if kind == "indices" else self._SHEETS
        sheet = sheets.get(freq)
        if sheet is None:
            msg = f"Unknown freq {freq!r}. Choose from {sorted(sheets)}."
            raise ValueError(msg)

        # Read the entire sheet positionally (no header) because the header
        # layout varies and is resolved below.
        content = self._download_workbook(freq)
        raw = pd.read_excel(io.BytesIO(content), sheet_name=sheet, header=None)

        # Index sheets use a hierarchical (staircase) header without a units row;
        # price sheets use a two-row (name, unit) header.
        if kind == "indices":
            series, value_cols, data_row = self._index_header(raw)
        else:
            names_row, units_row, data_row = self._find_header_rows(raw)
            series, value_cols = self._column_metadata(
                raw.iloc[names_row], raw.iloc[units_row]
            )

        # Slice off the data block and turn its first column into real dates.
        data = raw.iloc[data_row:]
        period = self._parse_period(data.iloc[:, 0], freq)
        long = self._assemble_long(data, period, series, value_cols, freq)

        _log.info(
            "Parsed %d rows of %d series from sheet %r", len(long), len(series), sheet
        )

        # Memoise both the frame and the metadata for subsequent calls.
        self._frame_cache[cache_key] = long
        self._meta_cache[cache_key] = series
        return long, series

    @staticmethod
    def _index_header(raw: pd.DataFrame) -> tuple[list[Commodity], list[int], int]:
        """
        Parse the hierarchical header of an aggregate price-index sheet.

        Index sheets have no units row; instead the index names sit in a
        "staircase" spread over several header rows (e.g. ``Total Index`` /
        ``Energy`` / ``Non-energy`` / ``Agriculture`` / ...). The data begins at
        the first row whose first cell is a period label. For each value column
        the name is the deepest (last) non-blank cell in the header block.

        Args:
            raw (pd.DataFrame): The worksheet read with ``header=None``.

        Returns:
            tuple[list[Commodity], list[int], int]: The index metadata (unit
            ``"2010=100"``), the value-column positions, and the first data row.

        Raises:
            RuntimeError: If no data row (a period label) can be located.
        """
        period_re = re.compile(r"^\s*\d{4}(M\d{2})?\s*$")
        data_row = None
        for i in range(min(30, len(raw))):
            if period_re.match(str(raw.iloc[i, 0])):
                data_row = i
                break
        if data_row is None:
            msg = "Could not locate the index data (no period label found)."
            raise RuntimeError(msg)

        header = raw.iloc[:data_row]
        series: list[Commodity] = []
        value_cols: list[int] = []
        for col in range(1, raw.shape[1]):
            # The index name is the deepest non-blank cell in the header column.
            names = [
                str(v).strip()
                for v in header.iloc[:, col]
                if pd.notna(v) and str(v).strip()
            ]
            if not names:
                continue
            series.append(Commodity(name=names[-1], unit="2010=100"))
            value_cols.append(col)
        return series, value_cols, data_row

    @staticmethod
    def _column_metadata(
        names: pd.Series, units: pd.Series
    ) -> tuple[list[Commodity], list[int]]:
        """
        Extract commodity metadata and the positions of the value columns.

        Walks the aligned name and unit header rows and records, for every column
        that actually carries a commodity name, a :class:`Commodity` and its
        integer position. Columns with no name (blank spacers) are skipped.

        Args:
            names (pd.Series): The commodity-name header row. Column 0 holds the
                period label rather than a commodity, so it is ignored.
            units (pd.Series): The units header row aligned with ``names``.

        Returns:
            tuple[list[Commodity], list[int]]: The commodity metadata and the
            matching integer column positions (``value_cols``).
        """
        commodities: list[Commodity] = []
        value_cols: list[int] = []
        # Column 0 holds the period label, so start scanning from column 1.
        for col in range(1, len(names)):
            name = names.iloc[col]
            # Skip spacer columns that carry no commodity name.
            if pd.isna(name):
                continue
            # Strip the surrounding parentheses from the unit; a missing unit
            # becomes an empty string rather than the literal "nan".
            unit = units.iloc[col]
            unit_str = "" if pd.isna(unit) else str(unit).strip().strip("()")
            commodities.append(Commodity(name=str(name).strip(), unit=unit_str))
            value_cols.append(col)
        return commodities, value_cols

    @staticmethod
    def _assemble_long(
        data: pd.DataFrame,
        period: pd.Series,
        commodities: list[Commodity],
        value_cols: list[int],
        freq: str,
    ) -> pd.DataFrame:
        """
        Build the tidy long DataFrame from the parsed data block.

        Selects the value columns, coerces their contents to numeric (mapping the
        World Bank's "not available" tokens to NaN), attaches the parsed dates,
        then melts the wide block into one row per observation and joins each
        commodity's unit back on. For the monthly frequency it also adds a
        Stata-style ``mdates`` id; that column is a monthly concept, so it is
        omitted for the annual datasets.

        Args:
            data (pd.DataFrame): The raw rows below the header, addressed
                positionally.
            period (pd.Series): Parsed period-start dates aligned row-for-row
                with ``data``.
            commodities (list[Commodity]): Metadata for each captured column, in
                column order.
            value_cols (list[int]): Positions of the value columns within
                ``data``.
            freq (str): The frequency being parsed; ``"monthly"`` adds the
                ``mdates`` column.

        Returns:
            pd.DataFrame: A long DataFrame with columns
            ``[date, commodity, price, unit]``, plus ``mdates`` (after ``date``)
            for the monthly frequency.
        """
        # Keep only the captured value columns and coerce them to numbers.
        values = data.iloc[:, value_cols].copy()
        values.columns = [c.name for c in commodities]
        values = values.apply(_to_numeric)

        # Attach the parsed dates as the index, then drop rows whose period label
        # failed to parse (blank or footnote rows at the bottom of the sheet).
        wide = values.set_axis(period, axis=0)
        wide.index.name = "date"
        wide = wide[wide.index.notna()]

        # Melt the wide block into tidy long form (one row per observation),
        # discard missing prices, and sort for a stable, predictable order.
        long = (
            wide.reset_index()
            .melt(id_vars="date", var_name="commodity", value_name="price")
            .dropna(subset=["price"])
            .sort_values(["commodity", "date"])
            .reset_index(drop=True)
        )
        # Join each commodity's unit onto its rows via a name->unit lookup.
        units_map = {c.name: c.unit for c in commodities}
        long["unit"] = long["commodity"].map(units_map)

        if freq != "monthly":
            # ``mdates`` is a monthly id; on annual data every value would be
            # "<year>m1", which is misleading, so leave it out entirely.
            return long[["date", "commodity", "price", "unit"]]

        # Add a Stata-style monthly id, e.g. "1960m1" (lowercase m, no padding),
        # derived from the date, for merging with Stata monthly series.
        long["mdates"] = (
            long["date"].dt.year.astype(str) + "m" + long["date"].dt.month.astype(str)
        )
        # Present a stable column order with the date fields first.
        return long[["date", "mdates", "commodity", "price", "unit"]]

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def list_commodities(self, freq: str = "monthly") -> pd.DataFrame:
        """
        List the commodities available for a frequency, with their units.

        Useful for discovering the exact commodity names accepted by the
        ``commodities`` filter of :meth:`get_prices`.

        Args:
            freq (str): Which workbook to describe (``"monthly"``, ``"annual"``
                or ``"annual_real"``).

        Returns:
            pd.DataFrame: A DataFrame with ``commodity`` and ``unit`` columns.
        """
        _, meta = self._load(freq)
        return pd.DataFrame([{"commodity": c.name, "unit": c.unit} for c in meta])

    def list_indices(self, freq: str = "monthly") -> pd.DataFrame:
        """
        List the available aggregate price indices for a frequency.

        Args:
            freq (str): Which workbook to describe.

        Returns:
            pd.DataFrame: A DataFrame with an ``index`` column (all share the
            unit ``2010=100``).
        """
        _, meta = self._load(freq, "indices")
        return pd.DataFrame([{"index": c.name} for c in meta])

    def describe(self, freq: str = "monthly") -> pd.DataFrame:
        """
        Return the World Bank series definitions from the Description sheet.

        The workbook's Description sheet is free-text prose grouped by category
        (Energy, Agriculture, ...), one definition per commodity. This parses it
        into a tidy table. The ``commodity`` column is a best-effort label taken
        from the start of each definition, so treat it as a hint rather than a
        key that necessarily matches :meth:`list_commodities`.

        Args:
            freq (str): Which workbook to read (the Description sheet is shared).

        Returns:
            pd.DataFrame: Columns ``[group, commodity, description]``.
        """
        content = self._download_workbook(freq)
        raw = pd.read_excel(
            io.BytesIO(content), sheet_name=self._DESCRIPTION_SHEET, header=None
        )
        # Title/section rows in column 0 that are not commodity categories.
        skip = {
            "*",
            "world bank commodity price data (the pink sheet)",
            "series description",
        }
        rows: list[dict[str, str | None]] = []
        group: str | None = None
        for i in range(len(raw)):
            label = "" if pd.isna(raw.iloc[i, 0]) else str(raw.iloc[i, 0]).strip()
            text = "" if pd.isna(raw.iloc[i, 1]) else str(raw.iloc[i, 1]).strip()
            if not text:
                # A lone category name in column 0 starts a new group.
                if label and label.lower() not in skip:
                    group = label
                continue
            # A description line: the commodity is the text before the first comma.
            commodity = text.split(",")[0].strip()
            rows.append({"group": group, "commodity": commodity, "description": text})
        return pd.DataFrame(rows, columns=["group", "commodity", "description"])

    @overload
    def get_prices(
        self,
        freq: str = ...,
        commodities: str | Iterable[str] | None = ...,
        start: str | None = ...,
        end: str | None = ...,
        wide: bool = ...,
        change: str | None = ...,
        *,
        tidy: bool = ...,
        as_polars: Literal[False] = ...,
    ) -> pd.DataFrame: ...

    @overload
    def get_prices(
        self,
        freq: str = ...,
        commodities: str | Iterable[str] | None = ...,
        start: str | None = ...,
        end: str | None = ...,
        wide: bool = ...,
        change: str | None = ...,
        *,
        tidy: bool = ...,
        as_polars: Literal[True],
    ) -> pl.DataFrame: ...

    @overload
    def get_prices(
        self,
        freq: str = ...,
        commodities: str | Iterable[str] | None = ...,
        start: str | None = ...,
        end: str | None = ...,
        wide: bool = ...,
        change: str | None = ...,
        *,
        tidy: bool = ...,
        as_polars: bool,
    ) -> pd.DataFrame | pl.DataFrame: ...

    def get_prices(
        self,
        freq: str = "monthly",
        commodities: str | Iterable[str] | None = None,
        start: str | None = None,
        end: str | None = None,
        wide: bool = False,
        change: str | None = None,
        *,
        tidy: bool = False,
        as_polars: bool = False,
    ) -> pd.DataFrame | pl.DataFrame:
        """
        Fetch commodity prices, optionally filtered by name and date range.

        Returns the full history for the chosen frequency by default, narrowed by
        any commodity and date filters supplied. The result is tidy (one row per
        observation) unless ``wide`` is requested, in which case it is pivoted to
        one column per commodity.

        Args:
            freq (str): ``"monthly"``, ``"annual"`` (nominal) or
                ``"annual_real"`` (inflation-adjusted).
            commodities (str | Iterable[str] | None): Commodity name(s) to keep
                (see :meth:`list_commodities`). A single name may be passed as a
                plain string. Matching is case-insensitive. A full series name
                keeps just that series (``"Tin"`` is not also Platinum); any
                other term matches as a substring, so ``"crude oil"`` returns
                all four crude-oil series. ``None`` returns every commodity.
            start (str | None): Inclusive lower date bound in any format pandas
                understands (e.g. ``"2000"``, ``"2000-01"``, ``"2000-01-01"``).
            end (str | None): Inclusive upper date bound, same accepted formats
                as ``start``; a year, quarter or month covers the whole period
                (``"2000"`` runs through December 2000).
            wide (bool): If ``True``, return a wide table indexed by date with
                one column per commodity (plus a leading ``mdates`` column for
                the monthly frequency). Otherwise return a tidy long table with
                columns ``[date, commodity, price, unit]`` (plus ``mdates`` for
                the monthly frequency).
            change (str | None): Return percentage changes instead of levels.
                ``"mom"`` is the period-over-period change; ``"yoy"`` is the
                year-over-year change (12 months for monthly, 1 year for annual).
                A period whose prior period is missing gets no change.
                ``None`` (default) returns price levels.
            tidy (bool): Return a standard long shape instead: exactly
                ``date``, ``commodity`` (the workbook's series name, which is
                its only identifier), ``value`` (float64) and ``unit`` (from the
                workbook's units row, ``"%"`` with ``change``; ``<NA>`` when
                blank), sorted by commodity then date. ``mdates`` is dropped.
                Cannot be combined with ``wide``.
            as_polars (bool): Return a ``polars.DataFrame`` (works with
                ``tidy``; a wide frame's date index becomes a ``date`` column).
                Needs the optional ``polars`` extra.

        Returns:
            pd.DataFrame | pl.DataFrame: The requested prices (or percentage
            changes) in long, wide or tidy shape; polars with ``as_polars``.

        Raises:
            ValueError: If ``commodities`` matches no series, ``change`` is
                not one of ``None``, ``"mom"`` or ``"yoy"``, or both ``wide``
                and ``tidy`` are set.
        """
        if wide and tidy:
            msg = "wide=True and tidy=True are mutually exclusive; pick one shape."
            raise ValueError(msg)
        out = self._query("prices", freq, commodities, start, end, wide, change)
        if tidy:
            out = _to_tidy(out, dim="commodity")
        return _as_polars(out) if as_polars else out

    @overload
    def get_indices(
        self,
        freq: str = ...,
        indices: str | Iterable[str] | None = ...,
        start: str | None = ...,
        end: str | None = ...,
        wide: bool = ...,
        change: str | None = ...,
        *,
        tidy: bool = ...,
        as_polars: Literal[False] = ...,
    ) -> pd.DataFrame: ...

    @overload
    def get_indices(
        self,
        freq: str = ...,
        indices: str | Iterable[str] | None = ...,
        start: str | None = ...,
        end: str | None = ...,
        wide: bool = ...,
        change: str | None = ...,
        *,
        tidy: bool = ...,
        as_polars: Literal[True],
    ) -> pl.DataFrame: ...

    @overload
    def get_indices(
        self,
        freq: str = ...,
        indices: str | Iterable[str] | None = ...,
        start: str | None = ...,
        end: str | None = ...,
        wide: bool = ...,
        change: str | None = ...,
        *,
        tidy: bool = ...,
        as_polars: bool,
    ) -> pd.DataFrame | pl.DataFrame: ...

    def get_indices(
        self,
        freq: str = "monthly",
        indices: str | Iterable[str] | None = None,
        start: str | None = None,
        end: str | None = None,
        wide: bool = False,
        change: str | None = None,
        *,
        tidy: bool = False,
        as_polars: bool = False,
    ) -> pd.DataFrame | pl.DataFrame:
        """
        Fetch the World Bank aggregate price indices (base 2010 = 100).

        These are the composite indices published alongside the prices: a Total
        Index and its Energy / Non-energy / Agriculture / Metals / Fertilizers /
        Precious Metals breakdown. The arguments mirror :meth:`get_prices`.

        Args:
            freq (str): ``"monthly"``, ``"annual"`` (nominal) or
                ``"annual_real"`` (real).
            indices (str | Iterable[str] | None): Index name(s) to keep, matched
                case-insensitively. A full index name keeps just that index
                (``"Energy"`` is not also ``"Non-energy"``); any other term
                matches as a substring (e.g. ``"metal"``). ``None`` returns
                every index.
            start (str | None): Inclusive lower date bound.
            end (str | None): Inclusive upper date bound.
            wide (bool): One column per index when set, otherwise long.
            change (str | None): ``"mom"`` or ``"yoy"`` for percentage changes.
            tidy (bool): Return the standard long shape: exactly ``date``,
                ``index`` (the index name), ``value`` (float64) and ``unit``
                (``"2010=100"``, or ``"%"`` with ``change``), sorted by index
                then date. Cannot be combined with ``wide``.
            as_polars (bool): Return a ``polars.DataFrame`` (works with
                ``tidy``).

        Returns:
            pd.DataFrame | pl.DataFrame: The indices in long form with columns
            ``[date, index, value, unit]`` (plus ``mdates`` for monthly), wide
            (one column per index) or tidy; polars with ``as_polars``.

        Raises:
            ValueError: If ``indices`` matches nothing, ``change`` is invalid,
                or both ``wide`` and ``tidy`` are set.
        """
        if wide and tidy:
            msg = "wide=True and tidy=True are mutually exclusive; pick one shape."
            raise ValueError(msg)
        out = self._query("indices", freq, indices, start, end, wide, change)
        if not wide:
            # Long output: rename the generic price columns to index terminology.
            out = out.rename(columns={"commodity": "index", "price": "value"})
            if tidy:
                out = _to_tidy(out, dim="index")
        return _as_polars(out) if as_polars else out

    def _query(
        self,
        kind: str,
        freq: str,
        commodities: str | Iterable[str] | None,
        start: str | None,
        end: str | None,
        wide: bool,
        change: str | None,
    ) -> pd.DataFrame:
        """
        Shared query engine behind :meth:`get_prices` and :meth:`get_indices`.

        Loads the long table for ``kind`` (``"prices"`` or ``"indices"``),
        applies the optional name filter, the percentage-change transform and the
        date bounds, then returns it long or pivoted wide. See :meth:`get_prices`
        for the argument meanings.

        Args:
            kind (str): ``"prices"`` or ``"indices"``.
            freq (str): Data frequency.
            commodities (str | Iterable[str] | None): Name filter.
            start (str | None): Inclusive lower date bound.
            end (str | None): Inclusive upper date bound.
            wide (bool): Pivot to one column per series when set.
            change (str | None): ``"mom"``/``"yoy"`` percentage-change transform.

        Returns:
            pd.DataFrame: The shaped result.

        Raises:
            ValueError: If the filter matches nothing or ``change`` is invalid.
        """
        long, _ = self._load(freq, kind)
        out = long

        # Optional case-insensitive filter on the commodity name.
        if commodities is not None:
            # Accept a single commodity name given as a plain string, not only an
            # iterable of names. Without this a bare ``"crude oil"`` would be
            # iterated character-by-character and match essentially everything.
            if isinstance(commodities, str):
                commodities = [commodities]
            out = out[_name_mask(out["commodity"], commodities)]
            # An empty result almost always means a typo, so fail loudly with a
            # pointer to the discovery helper rather than returning nothing.
            if out.empty:
                msg = (
                    f"No commodities matched {list(commodities)!r}. "
                    "Use list_commodities() to see valid names."
                )
                raise ValueError(msg)

        # Optionally convert levels to percentage changes. This runs on the full
        # (unbounded) history per commodity so the first in-range value still has
        # a valid change, then the date bounds below trim the result.
        if change is not None:
            allowed = {"mom", "yoy"}
            if change not in allowed:
                msg = (
                    f"Unknown change {change!r}. Choose from {sorted(allowed)} or None."
                )
                raise ValueError(msg)
            # Compare with the calendar period one step back: a month for monthly
            # "mom", a year otherwise (yoy, and every annual change). Matching on
            # the date, not the row position, matters because missing prices are
            # dropped: across a gap the previous row is not the previous period.
            step = (
                pd.DateOffset(months=1)
                if change == "mom" and freq == "monthly"
                else pd.DateOffset(years=1)
            )
            prior = out[["commodity", "date", "price"]].rename(
                columns={"price": "_prior"}
            )
            prior["date"] += step
            out = out.sort_values(["commodity", "date"]).merge(
                prior, on=["commodity", "date"], how="left"
            )
            out["price"] = (out["price"] / out["_prior"] - 1) * 100
            out = out.drop(columns="_prior")
            # The leading period(s) of each series, and any period whose prior
            # is missing, have nothing to compare to.
            out = out.dropna(subset=["price"])
            out["unit"] = "%"

        # Apply the inclusive date bounds; either side may be omitted.
        if start is not None:
            # str(): a bare int such as 1961 would otherwise be read as
            # nanoseconds since the epoch and filter nothing out.
            out = out[out["date"] >= pd.to_datetime(str(start))]
        if end is not None:
            # A year, quarter or month end covers the whole period.
            out = out[out["date"] <= _period_end(end)]

        out = out.reset_index(drop=True)
        if not wide:
            return out

        # Pivot to one column per commodity, ordered chronologically. ``pivot``
        # (not ``pivot_table``) is deliberate: a duplicate (date, commodity) pair
        # then raises loudly instead of being silently averaged away.
        pivoted = out.pivot(  # ruff: ignore[pandas-use-of-dot-pivot-or-unstack]
            index="date", columns="commodity", values="price"
        ).sort_index()
        # Carry the Stata monthly id into the wide layout too, as the first
        # column. Only the long monthly output has ``mdates``, so mirror that
        # here and leave annual wide output without it.
        if "mdates" in out.columns:
            idx = pd.DatetimeIndex(pivoted.index)
            mdates = [f"{d.year}m{d.month}" for d in idx]
            pivoted.insert(0, "mdates", mdates)
        return pivoted

    @staticmethod
    def _coerce_long(
        existing: pd.DataFrame | str | Path, value_col: str = "price"
    ) -> pd.DataFrame:
        """
        Normalise an "already extracted" source into a validated long DataFrame.

        The incremental helpers accept prior data either as an in-memory frame or
        as a path to a previously written CSV. This centralises reading, column
        validation and date parsing so both entry points behave identically and
        reject wrong-shaped (e.g. wide) inputs early.

        A CSV is read as text, so names keep their exact spelling, and its
        value column is then parsed back into numbers.

        Args:
            existing (pd.DataFrame | str | Path): An in-memory long DataFrame, or
                a path to a long-format CSV previously produced by this wrapper.
            value_col (str): The value column: ``"price"`` in the default long
                shape, ``"value"`` in the tidy shape.

        Returns:
            pd.DataFrame: A copy with a datetime ``date`` column and the required
            key/value columns present.

        Raises:
            ValueError: If the source lacks the expected long-format columns.
        """
        required = {*WorldBankCommodities._KEY_COLUMNS, value_col}
        # Accept a path (read it) or a DataFrame (copy it so callers are not
        # mutated), tracking a human-readable source label for error messages.
        if isinstance(existing, (str, Path)):
            frame = pd.read_csv(existing, dtype=str)
            if value_col in frame.columns:
                frame[value_col] = pd.to_numeric(frame[value_col], errors="coerce")
            source = str(existing)
        else:
            frame = existing.copy()
            source = "the provided DataFrame"

        # Reject wide or otherwise wrong-shaped inputs with a clear message.
        if not required.issubset(frame.columns):
            msg = (
                f"{source} is not a long-format extract (expected columns "
                f"{sorted(required)})."
            )
            raise ValueError(msg)

        # CSV round-trips store dates as strings, so parse them back.
        frame["date"] = pd.to_datetime(frame["date"])
        return frame

    @classmethod
    def _select_new(
        cls,
        fresh: pd.DataFrame,
        existing: pd.DataFrame,
        *,
        include_revisions: bool = True,
        value_col: str = "price",
    ) -> pd.DataFrame:
        """
        Return the rows of ``fresh`` that are new (or revised) versus ``existing``.

        A fresh row is selected when its ``(commodity, date)`` key is absent from
        ``existing`` — a brand-new observation, or a commodity never extracted
        before. When ``include_revisions`` is true, rows whose key already exists
        but whose value differs (a World Bank back-revision of a previously
        published value) are also selected; two missing values count as equal.
        Keys are compared as text, so dtype changes from a CSV round-trip do not
        defeat the match.

        Args:
            fresh (pd.DataFrame): A freshly fetched long DataFrame
                (``[date, commodity, ...]``).
            existing (pd.DataFrame): The previously saved long DataFrame.
            include_revisions (bool): Also select rows whose stored value has
                changed, not just entirely new keys.
            value_col (str): The value column (``"price"``, or ``"value"`` in
                the tidy shape).

        Returns:
            pd.DataFrame: The subset of ``fresh`` to add or upsert, preserving
            ``fresh``'s column order.
        """
        # With no prior history every fresh row is, by definition, new.
        if existing.empty:
            return fresh

        # Left-join each fresh row (by its text key) to its stored value; the
        # merge indicator flags keys that were never stored.
        left = _key_strings(fresh, cls._KEY_COLUMNS)
        left["_now"] = fresh[value_col]
        prior = _key_strings(existing, cls._KEY_COLUMNS)
        prior["_prev"] = existing[value_col]
        prior = prior.drop_duplicates(subset=cls._KEY_COLUMNS, keep="last")
        merged = left.merge(prior, on=cls._KEY_COLUMNS, how="left", indicator=True)
        selected = merged["_merge"] == "left_only"
        if include_revisions:
            # A row is revised when a stored value exists but differs.
            same = (merged["_now"] == merged["_prev"]) | (
                merged["_now"].isna() & merged["_prev"].isna()
            )
            selected |= (merged["_merge"] == "both") & ~same
        # Index back into ``fresh`` (via a positional mask) to keep its columns.
        return fresh[selected.to_numpy()].reset_index(drop=True)

    def new_observations(
        self,
        existing: pd.DataFrame | str | Path,
        freq: str = "monthly",
        commodities: Iterable[str] | None = None,
        start: str | None = None,
        end: str | None = None,
        *,
        include_revisions: bool = True,
        tidy: bool = False,
    ) -> pd.DataFrame:
        """
        Fetch only the observations missing from an already-extracted set.

        Given what has already been pulled (an in-memory long DataFrame or a path
        to a long CSV), this fetches the latest data and returns only the rows not
        already held: newer dates for tracked commodities and every row of
        commodities never extracted. With ``include_revisions`` (the default) it
        also returns values the World Bank has since revised.

        This is the file-free building block behind :meth:`update_csv`; reach for
        it when the delta should be returned in memory to append to a custom store
        (a database, a different file format, and so on).

        Args:
            existing (pd.DataFrame | str | Path): The prior extract, as a long
                DataFrame or a path to a long CSV.
            freq (str): ``"monthly"``, ``"annual"`` or ``"annual_real"``.
            commodities (Iterable[str] | None): Optional commodity filter (see
                :meth:`get_prices`).
            start (str | None): Optional inclusive lower date bound.
            end (str | None): Optional inclusive upper date bound.
            include_revisions (bool): Also include values the World Bank has
                revised, not just entirely new observations.
            tidy (bool): Fetch, and compare against, the tidy shape (see
                :meth:`get_prices`); ``existing`` must be tidy too.

        Returns:
            pd.DataFrame: A long DataFrame of just the missing (and optionally
            revised) rows; empty when ``existing`` is already up to date.
        """
        # Normalise and validate the prior data, fetch the latest, then diff.
        value_col = "value" if tidy else "price"
        existing_long = self._coerce_long(existing, value_col)
        fresh = self.get_prices(
            freq=freq,
            commodities=commodities,
            start=start,
            end=end,
            wide=False,
            tidy=tidy,
        )
        new = self._select_new(
            fresh,
            existing_long,
            include_revisions=include_revisions,
            value_col=value_col,
        )
        _log.info("%d new/revised rows versus the existing extract", len(new))
        return new

    def update_csv(
        self,
        path: str | Path,
        freq: str = "monthly",
        commodities: Iterable[str] | None = None,
        start: str | None = None,
        end: str | None = None,
        *,
        tidy: bool = False,
    ) -> pd.DataFrame:
        """
        Incrementally update a long-format CSV with new and revised rows.

        On the first run (the file does not yet exist) this writes the full
        extract. On later runs it reads what was already saved, fetches the latest
        data, and upserts on ``(commodity, date)`` — appending new observations
        and overwriting any values the World Bank has since revised. Re-running it
        monthly therefore keeps recently published months correct rather than
        frozen at their first, preliminary value.

        Note:
            This operates on the tidy *long* format
            (``[date, commodity, price, unit]``); it is not intended for wide
            CSVs, whose incremental merging is ambiguous.

        Args:
            path (str | Path): Long-format CSV to create or update in place.
            freq (str): ``"monthly"``, ``"annual"`` or ``"annual_real"``.
            commodities (Iterable[str] | None): Optional commodity filter (see
                :meth:`get_prices`).
            start (str | None): Optional inclusive lower date bound.
            end (str | None): Optional inclusive upper date bound.
            tidy (bool): Keep the file in the tidy shape (see
                :meth:`get_prices`); the key is still ``(commodity, date)``. Use
                the same setting on every run.

        Returns:
            pd.DataFrame: The rows that were newly added or revised; empty when
            the file was already up to date.

        Raises:
            ValueError: If the existing file is not in the expected long format.
        """
        path = Path(path)
        value_col = "value" if tidy else "price"
        fresh = self.get_prices(
            freq=freq,
            commodities=commodities,
            start=start,
            end=end,
            wide=False,
            tidy=tidy,
        )

        # First run: nothing on disk yet, so write the whole extract and return
        # it (every row is "new").
        if not path.exists():
            fresh.to_csv(path, index=False)
            _log.info("Created %s with %d rows", path, len(fresh))
            return fresh

        # Load the prior history (this also guards against a wrong-shaped file)
        # and work out which fresh rows are new or revised.
        existing = self._coerce_long(path, value_col)
        changed = self._select_new(fresh, existing, value_col=value_col)
        if changed.empty:
            # Already up to date; leave the file untouched.
            _log.info("%s is already up to date", path)
            return changed

        # Upsert: concatenate old and fresh, then keep the fresh row wherever a
        # (text) key collides, so revised values overwrite stale ones while
        # history absent from ``fresh`` is retained.
        combined = pd.concat([existing, fresh], ignore_index=True)
        keys = _key_strings(combined, self._KEY_COLUMNS)
        combined = (
            combined[~keys.duplicated(keep="last").to_numpy()]
            .sort_values(self._KEY_COLUMNS, kind="stable")
            .reset_index(drop=True)
        )
        combined.to_csv(path, index=False)
        _log.info(
            "Upserted %d new/revised rows into %s (%d rows total)",
            len(changed),
            path,
            len(combined),
        )
        return changed

    def to_csv(self, path: str | Path, **kwargs: Any) -> Path:
        """
        Fetch prices and write them to a CSV file in one step.

        A thin convenience wrapper around :meth:`get_prices` that forwards its
        keyword arguments and persists the result.

        Args:
            path (str | Path): Destination CSV path.
            **kwargs (Any): Forwarded verbatim to :meth:`get_prices`
                (``freq``, ``commodities``, ``start``, ``end``, ``wide``,
                ``tidy``).

        Returns:
            Path: The path that was written.
        """
        frame = self.get_prices(**kwargs)
        path = Path(path)
        # Only wide frames carry a meaningful (date) index worth writing out; the
        # long form uses a throwaway RangeIndex that should not be persisted.
        frame.to_csv(path, index=bool(kwargs.get("wide")))
        _log.info("Wrote %d rows to %s", len(frame), path)
        return path

    def to_excel(self, path: str | Path, **kwargs: Any) -> Path:
        """
        Fetch prices and write them to an Excel (.xlsx) workbook in one step.

        The Excel counterpart of :meth:`to_csv`: it forwards its keyword
        arguments to :meth:`get_prices` and writes the result to a single-sheet
        workbook using the bundled ``openpyxl`` engine.

        Args:
            path (str | Path): Destination ``.xlsx`` path.
            **kwargs (Any): Forwarded verbatim to :meth:`get_prices`
                (``freq``, ``commodities``, ``start``, ``end``, ``wide``,
                ``tidy``).

        Returns:
            Path: The path that was written.
        """
        frame = self.get_prices(**kwargs).copy()
        path = Path(path)
        wide = bool(kwargs.get("wide"))
        # Excel renders a datetime cell with a time component ("1960-01-01
        # 00:00:00"); convert the dates to plain ``date`` objects so Excel shows
        # just the day. (CSV already writes date-only for midnight timestamps.)
        if wide:
            dates = pd.DatetimeIndex(frame.index).date
            frame.index = pd.Index(dates, name=frame.index.name)
        else:
            frame["date"] = frame["date"].dt.date
        # Mirror to_csv: keep the date index only for the wide layout, and put the
        # data on a clearly-named sheet.
        frame.to_excel(path, index=wide, sheet_name="prices")
        _log.info("Wrote %d rows to %s", len(frame), path)
        return path

    def to_parquet(self, path: str | Path, **kwargs: Any) -> Path:
        """
        Fetch prices and write them to a Parquet file in one step.

        The Parquet counterpart of :meth:`to_csv`, using the bundled ``pyarrow``
        engine. Handy for dropping extracts straight into a data pipeline.

        Args:
            path (str | Path): Destination ``.parquet`` path.
            **kwargs (Any): Forwarded verbatim to :meth:`get_prices`
                (``freq``, ``commodities``, ``start``, ``end``, ``wide``,
                ``change``, ``tidy``).

        Returns:
            Path: The path that was written.
        """
        frame = self.get_prices(**kwargs)
        path = Path(path)
        # Wide keeps the date index; long uses a throwaway RangeIndex.
        frame.to_parquet(path, index=bool(kwargs.get("wide")))
        _log.info("Wrote %d rows to %s", len(frame), path)
        return path

    def to_json(self, path: str | Path, **kwargs: Any) -> Path:
        """
        Fetch prices and write them to a JSON file in one step.

        Writes a list of record objects (one per row). For the wide layout the
        date index is reset into a ``date`` field first so it is not lost.

        Args:
            path (str | Path): Destination ``.json`` path.
            **kwargs (Any): Forwarded verbatim to :meth:`get_prices`
                (``freq``, ``commodities``, ``start``, ``end``, ``wide``,
                ``change``, ``tidy``).

        Returns:
            Path: The path that was written.
        """
        frame = self.get_prices(**kwargs)
        path = Path(path)
        # Move the wide date index into a column so records keep the date.
        if kwargs.get("wide"):
            frame = frame.reset_index()
        frame.to_json(path, orient="records", date_format="iso", indent=2)
        _log.info("Wrote %d rows to %s", len(frame), path)
        return path


def _to_tidy(long: pd.DataFrame, *, dim: str) -> pd.DataFrame:
    """
    Reshape a long prices/indices frame into the standard tidy shape.

    The Pink Sheet has no series codes, so the workbook's series name is the
    one dimension (``commodity`` or ``index``). ``value`` is the observation
    and ``unit`` the unit from the workbook header (``"%"`` for percentage
    changes); the monthly ``mdates`` label is dropped.

    Args:
        long (pd.DataFrame): A long frame with ``date``, ``dim``, a value
            column (``price`` or ``value``) and ``unit``.
        dim (str): The series-name column, kept as the dimension.

    Returns:
        pd.DataFrame: Columns ``date``, ``dim``, ``value`` (float64) and
        ``unit`` (string, ``<NA>`` when blank), sorted by ``dim`` then date.
    """
    value_col = "price" if "price" in long.columns else "value"
    tidy = pd.DataFrame(
        {
            "date": pd.to_datetime(long["date"]).astype("datetime64[ns]"),
            dim: long[dim].astype("string"),
            "value": pd.to_numeric(long[value_col], errors="coerce").astype("float64"),
            # A blank unit string carries no information, so treat it as missing.
            "unit": long["unit"].astype("string").replace("", pd.NA),
        }
    )
    return tidy.sort_values([dim, "date"], kind="stable").reset_index(drop=True)


def _as_polars(frame: pd.DataFrame) -> pl.DataFrame:
    """
    Convert a pandas result to a polars DataFrame, importing polars lazily.

    polars is an optional extra, so it is only imported when a caller asks for
    ``as_polars=True``. polars has no index, so a wide frame's date index is
    turned into a ``date`` column first.

    Args:
        frame (pd.DataFrame): The pandas result to convert.

    Returns:
        pl.DataFrame: ``polars.from_pandas(frame)``.

    Raises:
        ImportError: If polars is not installed.
    """
    try:
        import polars as pl
    except ImportError as exc:
        msg = (
            "polars is not installed; install it with "
            'pip install "worldbank-commodities[polars]"'
        )
        raise ImportError(msg) from exc
    if isinstance(frame.index, pd.DatetimeIndex):
        frame = frame.reset_index()
    return pl.from_pandas(frame)


def _key_strings(frame: pd.DataFrame, key_cols: Iterable[str]) -> pd.DataFrame:
    """
    Render a frame's key columns as comparable strings.

    A CSV round-trip changes dtypes (a date comes back as text), so both sides
    of a key comparison are cast to strings first; ``date`` is normalised to
    one ISO format and missing values to ``""``.

    Args:
        frame (pd.DataFrame): A fetched or stored long frame.
        key_cols (Iterable[str]): The identifying columns.

    Returns:
        pd.DataFrame: The key columns as plain strings, same index as ``frame``.
    """
    out = pd.DataFrame(index=frame.index)
    for col in key_cols:
        series = frame[col]
        if col == "date":
            series = pd.to_datetime(series, format="ISO8601").dt.strftime(
                "%Y-%m-%dT%H:%M:%S"
            )
        out[col] = series.astype("string").fillna("").astype(str)
    return out


def _to_numeric(col: pd.Series) -> pd.Series:
    """
    Coerce a column to float, mapping the World Bank's NA tokens to NaN.

    The price cells contain a handful of sentinel strings (see
    :data:`_NA_TOKENS`) that mean "not available". These are replaced with
    ``None`` before numeric conversion so pandas does not choke on them or keep
    the column as ``object`` dtype.

    Args:
        col (pd.Series): A raw column that may mix real numbers with the NA
            sentinel strings.

    Returns:
        pd.Series: The column as floats, with sentinels and any other
        unparseable values represented as NaN.
    """
    # Map known "not available" sentinels to None first, then let pandas coerce
    # everything else to numeric (turning any remaining junk into NaN).
    cleaned = col.map(
        lambda v: (
            None if (isinstance(v, str) and v.strip().lower() in _NA_TOKENS) else v
        )
    )
    return pd.to_numeric(cleaned, errors="coerce")


# ---------------------------------------------------------------------- #
# CLI
# ---------------------------------------------------------------------- #
class _PlainFormatter(logging.Formatter):
    """
    A file formatter that always renders tracebacks without color.

    ``logging`` caches a record's formatted traceback in ``exc_text`` for the
    next handler. The colored console formatter (on Python 3.13+) renders it
    with ANSI color codes, which would then leak into the log file; this
    formatter ignores the cache and formats the traceback itself.
    """

    def format(self, record: logging.LogRecord) -> str:
        """
        Format a record, re-rendering any traceback as plain text.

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
    Attach the CLI's console (and optional file) handlers to the package logger.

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
    import colorlog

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


def _name_mask(names: pd.Series, wanted: Iterable[str]) -> pd.Series:
    """
    Flag the series whose name matches any of the wanted terms.

    Matching is case-insensitive. A term equal to a full series name keeps just
    that series, so ``"Tin"`` is not also Platinum and ``"Energy"`` is not also
    ``"Non-energy"``. Any other term matches as a substring, so ``"crude oil"``
    keeps every crude-oil series.

    Args:
        names (pd.Series): The series names (the ``commodity`` column).
        wanted (Iterable[str]): The filter terms.

    Returns:
        pd.Series: A boolean mask aligned with ``names``.
    """
    lower = names.str.lower()
    terms = [w.lower() for w in wanted]
    exact = set(terms) & set(lower)
    partial = [w for w in terms if w not in exact]
    return lower.isin(exact) | lower.apply(lambda name: any(w in name for w in partial))


def _as_text(value: object) -> str | None:
    """
    Return a CLI date bound as text, leaving ``None`` alone.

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
    Command-line facade over :class:`WorldBankCommodities`.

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
        Set up CLI logging and a default :class:`WorldBankCommodities`.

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
        List the available commodities and their units as a printable table.

        Args:
            freq (str): Which workbook to describe.

        Returns:
            str: The catalog rendered as text.
        """
        return self._wb.list_commodities(freq).to_string(index=False)

    def list_indices(self, freq: str = "monthly") -> str:
        """
        List the available aggregate price indices as a printable table.

        Args:
            freq (str): Which workbook to describe.

        Returns:
            str: The index names rendered as text.
        """
        return self._wb.list_indices(freq).to_string(index=False)

    def describe(self, freq: str = "monthly") -> str:
        """
        Print the World Bank series definitions from the Description sheet.

        Args:
            freq (str): Which workbook to read.

        Returns:
            str: The definitions rendered as text.
        """
        return self._wb.describe(freq).to_string(index=False)

    @staticmethod
    def _resolve_out(path: str) -> str:
        """
        Route a bare filename into the ``outputs/`` folder.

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
        Write a frame to ``out``, choosing the format from its extension.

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
            excel.to_excel(out, index=wide, sheet_name=sheet)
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
        Fetch aggregate price indices and either print or write them.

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
        Fetch prices and either print them or write them to ``out``.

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
        Write prices to a CSV file and report where they went.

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
        Write prices to an Excel (.xlsx) workbook and report where they went.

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
        Write prices to a Parquet file and report where they went.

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
        Write prices to a JSON file and report where they went.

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
        Incrementally update a long-format CSV and report the row count.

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
        Print the rows missing from an existing long-format CSV.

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
    Parse a ``--commodities``/``--indices`` value, keeping a single name intact.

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
    from fire import parser

    if text.lstrip().startswith("["):
        return parser.DefaultParseValue(text)
    return text


def _keep_names_as_text() -> None:
    """
    Make the CLI keep series names that contain a comma in one piece.

    Registers :func:`_names_arg` with python-fire for every :class:`_Cli`
    command that takes a parameter in :data:`_NAME_ARGS`. Fire stores the
    setting on the method itself, so calling this again is harmless. :func:`main`
    calls it; tests that drive Fire directly call it too.
    """
    from fire import decorators

    for name, command in inspect.getmembers(_Cli, inspect.isfunction):
        if name.startswith("_"):
            continue
        params = inspect.signature(command).parameters
        if chosen := {arg: _names_arg for arg in _NAME_ARGS if arg in params}:
            decorators.SetParseFns(**chosen)(command)


def _bool_flags() -> list[str]:
    """
    Return the name of every boolean parameter of the CLI.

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
    Pin each bare boolean flag to ``True`` wherever it appears.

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
    Run the Fire-generated command-line interface.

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
    import fire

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


if __name__ == "__main__":
    main()
