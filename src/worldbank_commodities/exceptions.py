"""
Exceptions raised by :mod:`worldbank_commodities`.

:class:`RateLimitError` is raised when a caller asks for a faster request rate
than :data:`~worldbank_commodities.client.RATE_LIMIT` allows.
"""

from __future__ import annotations


class RateLimitError(ValueError):
    """A caller asked for a faster request rate than :data:`RATE_LIMIT` allows."""
