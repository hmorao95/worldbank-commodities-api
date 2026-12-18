"""
This module defines the exceptions raised by :mod:`worldbank_commodities`.

:class:`RateLimitError` is raised when a caller asks for a faster request rate
than :data:`~worldbank_commodities.client.RATE_LIMIT` allows.
"""

from __future__ import annotations  # For postponed evaluation of annotations


class RateLimitError(ValueError):
    """This class is raised when a caller asks for a faster request rate than :data:`RATE_LIMIT` allows."""
