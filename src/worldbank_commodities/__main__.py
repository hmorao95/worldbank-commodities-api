"""
This module is the entry point enabling ``python -m worldbank_commodities``.

Running the package as a module simply delegates to
:func:`worldbank_commodities.cli.cli`, which launches the Fire-generated
command-line interface. This mirrors the ``worldbank-commodities`` console
script installed via the project's entry points.
"""

from worldbank_commodities.cli import cli  # For the console-script entry point it runs

if __name__ == "__main__":
    cli()
