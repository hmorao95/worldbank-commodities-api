"""Check that pyproject, CITATION.cff and (optionally) a release tag agree.

Run with no arguments to assert the ``pyproject.toml`` and ``CITATION.cff``
versions match. Pass ``--tag vX.Y.Z`` (as CI does on a release) to also require
the tag to match. Exits non-zero with a clear message on any mismatch.

    python scripts/check_version.py
    python scripts/check_version.py --tag v0.7.0
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


def _read_version(path: str, pattern: str) -> str:
    """Return the first version string matching ``pattern`` in ``path``."""
    regex = re.compile(pattern)
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        match = regex.match(line)
        if match:
            return match.group(1)
    message = f"No version found in {path}"
    raise SystemExit(message)


def main(argv: list[str] | None = None) -> int:
    """Compare the pyproject, CITATION and (optional) tag versions."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", help="Release tag to compare, e.g. v0.7.0")
    args = parser.parse_args(argv)

    pyproject = _read_version("pyproject.toml", r'\s*version\s*=\s*"([^"]+)"\s*$')
    citation = _read_version("CITATION.cff", r'\s*version\s*:\s*"?([^"\s]+)"?\s*$')

    versions = {"pyproject.toml": pyproject, "CITATION.cff": citation}
    if args.tag:
        versions["tag"] = args.tag.lstrip("v")

    unique = set(versions.values())
    if len(unique) != 1:
        detail = ", ".join(f"{k}={v}" for k, v in versions.items())
        print(f"Version mismatch: {detail}", file=sys.stderr)
        return 1

    print(f"Versions agree: {pyproject}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
