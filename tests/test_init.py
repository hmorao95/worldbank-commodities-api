"""This module tests the package interface: exports and version."""

from __future__ import annotations  # For postponed evaluation of annotations

import re  # For reading versions out of the files
from pathlib import Path  # For the repository file paths

import worldbank_commodities  # For the package's __version__


def _file_version(path: Path, pattern: str) -> str:
    """This function returns the first version captured by ``pattern`` in ``path``."""
    match = re.search(pattern, path.read_text(encoding="utf-8"), re.MULTILINE)
    assert match is not None, f"no version found in {path}"
    return match.group(1)


def test_pyproject_and_citation_versions_agree() -> None:
    """This function checks that the pyproject.toml, CITATION.cff and ``__version__`` versions stay in lockstep."""
    root = Path(__file__).resolve().parents[1]
    pyproject = _file_version(root / "pyproject.toml", r'^version = "([^"]+)"')
    citation = _file_version(root / "CITATION.cff", r'^version:\s*"?([^"\s]+)"?')
    assert pyproject == citation
    assert worldbank_commodities.__version__ == pyproject
