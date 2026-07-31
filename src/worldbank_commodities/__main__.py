"""Enable ``python -m worldbank_commodities`` as a CLI entry point."""

from __future__ import annotations

from worldbank_commodities.core import main

if __name__ == "__main__":
    raise SystemExit(main())
