# Agent guide

Instructions for AI coding agents working in this repository. Human contributors
may find it useful too.

## What this is

`worldbank-commodities` is a small, typed Python wrapper that extracts World Bank
"Pink Sheet" (Commodity Markets) price data. It scrapes the current workbook
URLs, parses the awkward multi-row-header Excel sheets into tidy pandas
DataFrames, and exposes prices, indices, descriptions, incremental updates and
CSV/Excel/Parquet/JSON export, plus a python-fire CLI.

Layout:

- `src/worldbank_commodities/`: the package (`core.py` is the whole
  implementation; `__init__.py` re-exports; `__main__.py` enables `python -m`).
- `tests/`: network-mocked pytest suite (no downloads).
- `outputs/`: default destination for CLI extracts (contents gitignored).

## Setup

Managed with [uv](https://docs.astral.sh/uv/). One command:

```bash
uv sync
```

Run anything through `uv run` (the console script lives in `.venv`):

```bash
uv run worldbank-commodities list-commodities
uv run python -m worldbank_commodities --help
```

## Quality gate (must pass before every commit)

CI runs exactly these; run them locally first:

```bash
uv run ruff check .
uv run ruff format --check .
uv run codespell src tests README.md CHANGELOG.md
uv run deptry src
uv run interrogate -c pyproject.toml src tests         # docstring coverage >= 95%
uv run mypy                                             # strict
uv run pytest                                           # also checks pyproject == CITATION
```

`uv run pytest` also enforces test coverage >= 93% (`fail_under` in
`[tool.coverage.report]`).

Do not weaken the gate to make it pass. Fix the code, or if a rule is genuinely
wrong for a case, add a narrowly-scoped ignore with a comment explaining why.

## Conventions

- **Docstrings**: verbose Google style: a summary line, an explanatory
  paragraph, then typed `Args:` / `Returns:` / `Raises:` (e.g. `freq (str): ...`).
  Every public and most private functions are documented; `interrogate` and the
  ruff `D`/`DOC` rules enforce this. Comment non-obvious lines.
- **Typing**: `mypy --strict` must pass; annotate everything. `from __future__
  import annotations` is on.
- **Exceptions**: assign the message to a `msg` variable, then `raise` (ruff
  `EM`). User-facing messages are fine (`TRY003` is disabled).
- **pandas**: prefer `.iloc` over `.iat` (`PD`); use `.pivot` not `pivot_table`
  where a duplicate key should raise.
- **Line length**: formatter targets 88; `E501` allows up to 150.
- **Cache**: `cache_dir` defaults to the `DEFAULT_CACHE_DIR` sentinel, which
  the constructor resolves to `~/.cache/worldbank_commodities`; `cache_dir=None` (or `""`)
  means no on-disk cache. Never resolve the home directory at import time.
- **Imports**: fire is imported lazily inside `main()` on purpose.

## Tests

- `tests/conftest.py` points `Path.home` at a temporary directory for every
  test (autouse `fake_home`), so no test touches the real `~/.cache`.
- Never hit the network. Feed synthetic workbooks by monkeypatching
  `WorldBankCommodities._download_workbook`, or stub `session.get`. See the
  `client` fixture and the `_build_*` helpers in
  `tests/test_worldbank_commodities.py`.
- CLI tests drive fire directly: `fire.Fire(cli, command=[...])`.
- Add tests for every new behavior; keep coverage healthy.

## Dependencies

- Add runtime deps with `uv add <pkg>`; dev/typing deps go in the `dev`/`typing`
  groups in `pyproject.toml`.
- A dependency used only at runtime by pandas (e.g. `openpyxl`, `pyarrow`) must
  be added to `[tool.deptry.per_rule_ignores] DEP002`, since it is not imported
  directly.

## Git and releases

- Work on a branch (`feature/…`, `fix/…`, `chore/…`), open a PR, and squash-merge
  once CI is green. Reference issues with `Closes #N`.
- **Commit as the repo owner.** Do not skip hooks or bypass signing.
- **Releasing** (SemVer): after merging to `main`,
  1. move the `[Unreleased]` changelog items under a new `## [X.Y.Z] - <date>`
     section and update the compare links at the bottom;
  2. bump the version in **`pyproject.toml`**, **`CITATION.cff`**, the README
     citation line, and **`uv.lock`** (`uv lock`);
  3. commit, push, wait for CI;
  4. `git tag -a vX.Y.Z` and `gh release create vX.Y.Z`.
- Publishing is automatic: a published GitHub release triggers
  `.github/workflows/publish.yml` (uv build + `uv publish` via PyPI Trusted
  Publishing, no token). The publish job re-checks that the tag, `pyproject` and
  `CITATION` versions all agree before uploading.

## Environment gotcha

`.python-version` pins the local environment to Python 3.12, the oldest version
that reads `.pth` files as UTF-8. On Windows, 3.10 and 3.11 read them in the
ANSI code page, so the editable install breaks when the clone's path has
non-ASCII characters and `import worldbank_commodities` fails. The supported
floor is still 3.10: CI runs the checks there by setting `UV_PYTHON` for the
job. Keep that variable. A `--python` flag on `uv sync` alone does not hold,
because the next `uv run` reads `.python-version` and rebuilds `.venv` on 3.12.

If an environment does end up on 3.10 or 3.11,
`PYTHONPATH=src uv run --no-sync python -m worldbank_commodities` still works.
