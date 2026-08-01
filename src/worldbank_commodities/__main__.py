"""
Module entry point enabling ``python -m worldbank_commodities``.

Running the package as a module simply delegates to
:func:`worldbank_commodities.core.main`, which launches the Fire-generated
command-line interface. This mirrors the ``worldbank-commodities`` console
script installed via the project's entry points.
"""

from __future__ import annotations

from worldbank_commodities.core import main

if __name__ == "__main__":
    main()
