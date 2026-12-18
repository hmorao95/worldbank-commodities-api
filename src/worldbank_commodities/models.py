"""
This module defines the value types :class:`RateLimit` and :class:`Commodity`.

Immutable dataclasses with no HTTP: a request limit and where it is stated,
and one Pink Sheet series with its unit.
"""

from __future__ import annotations  # For postponed evaluation of annotations

from dataclasses import dataclass  # For the immutable value types


@dataclass(frozen=True)
class RateLimit:
    """
    This class holds a request limit and where it is stated.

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
        This method rejects a rate that is not positive.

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
        This method returns the minimum seconds between two requests to the same host.

        Returns:
            float: ``1 / requests_per_second``.
        """
        return 1.0 / self.requests_per_second

    def describe(self) -> str:
        """
        This method returns the limit in words, for error messages.

        Returns:
            str: For example ``"1 request every 1 s (no published limit; ...)"``.
        """
        text = f"1 request every {self.interval:g} s"
        return f"{text} ({self.source})" if self.source else text


@dataclass(frozen=True)
class Commodity:
    """
    This class holds immutable metadata describing a single commodity price series.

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
        This method returns a compact ``"name (unit)"`` representation of the series.

        Returns:
            str: The commodity name followed by its unit in parentheses.
        """
        return f"{self.name} ({self.unit})"
