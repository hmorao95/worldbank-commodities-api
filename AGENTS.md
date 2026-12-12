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

- `src/worldbank_commodities/`: the package.
  - `__init__.py`: re-exports the public API and holds `__version__`.
  - `__main__.py`: only enables `python -m worldbank_commodities` (runs
    `cli.cli`).
  - `cli.py`: the Fire CLI (`_Cli`, `main()`), its logging setup and the
    console-script entry point `cli()`.
  - `client.py`: `WorldBankCommodities`, the only module that makes HTTP
    requests, with `RATE_LIMIT`, the per-host throttle and the retry policy.
  - `exceptions.py`: `RateLimitError`.
  - `models.py`: the `RateLimit` and `Commodity` value types.
  - `frames.py`: pure reshaping helpers (period bounds, name matching, the
    tidy shape, polars output, numbers).
- `tests/`: network-mocked pytest suite (no downloads), one `test_<module>.py`
  per module, plus `test_rate_limit.py`, `test_retries.py` and
  `test_user_agent.py` for the client. `helpers.py` holds the synthetic
  workbook helpers; `conftest.py` the shared fixtures.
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
uv run codespell src tests docs README.md CHANGELOG.md
uv run deptry src
uv run interrogate -c pyproject.toml src tests         # docstring coverage >= 95%
uv run mypy                                             # strict
uv run pytest                                           # also checks pyproject == CITATION
```

`uv run pytest` also enforces test coverage >= 93% (`fail_under` in
`[tool.coverage.report]`).

The Docs workflow builds the Sphinx site in `docs/` with warnings as errors
and publishes it to GitHub Pages on pushes to `main`:

```bash
uv sync --group docs
uv run sphinx-build -W --keep-going -b html docs docs/_build/html
```

`docs/layout.md` includes the README's Layout section, between the
`<!-- docs-layout-start -->` and `<!-- docs-layout-end -->` markers; edit that
text in the README and keep the markers.

Do not weaken the gate to make it pass. Fix the code, or if a rule is genuinely
wrong for a case, add a narrowly-scoped ignore with a comment explaining why.

`uvx pre-commit run --all-files` runs the hooks in `.pre-commit-config.yaml`
(install them once with `uvx pre-commit install`). Besides ruff, codespell and
mypy they validate `pyproject.toml` (validate-pyproject), check that `uv.lock`
matches it (uv-lock) and check the workflows (zizmor, actionlint,
check-github-workflows). mypy runs through `uv run` at the locked version;
every other hook is pinned to a commit SHA. Update them with
`uvx pre-commit autoupdate --freeze`, then set ruff and codespell back to the
versions in `uv.lock` if it moved them past those.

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
- **No cache**: the client stores no workbooks on disk. Do not add a cache;
  files are written only by the exports the user asks for (`to_csv`,
  `update_csv`, ...). The only memos are per client and in memory: the
  discovered URLs (`_url_cache`) and the parsed frames and series lists
  (`_frame_cache`, `_meta_cache`).
- **Imports**: fire is imported lazily inside `main()` on purpose.

## Writing for human readers

- Comments, docstrings, docs, changelog entries, commit messages and PR
  descriptions are for whoever reads them later, not for the agent session
  that wrote them.
- Base public text on the final code and on facts you checked. Say what a
  user sees, or what was broken, before how the code does it, and use the
  real names of functions, files and parameters.
- Leave out abandoned approaches, intermediate edits, the tools and local
  commands used, branch or draft status and the session's history, unless the
  reader needs them.
- A PR description says what changed and why. Do not list the checks CI
  runs; do mention what a reviewer cannot see from CI, such as a run against
  the live API or a decision about the source's data terms.
- Keep existing comments that are still useful; change them only when the
  change makes them wrong.
- Before finishing, reread every text you changed as someone who has none of
  the session's context.

## Code review

- Be thorough: report bugs, regressions, missing or weak tests, unclear code,
  needless complexity and departures from this guide.
- Number the findings, most severe first. Cite the file and line of each and
  say whether it blocks the merge.
- Review the change, not the codebase: leave unrelated pre-existing problems
  out, and do not hold human authors to rules meant only for agents (such as
  committing as the repo owner).

## Tests

- Never hit the network. Feed synthetic workbooks by monkeypatching
  `WorldBankCommodities._download_workbook`, or stub `session.get`. See the
  `client` fixture in `tests/conftest.py` and the `_build_*` helpers there and
  in `tests/test_client.py`.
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
     citation line, `__version__` in `src/worldbank_commodities/__init__.py`,
     and **`uv.lock`** (`uv lock`);
  3. commit, push, wait for CI;
  4. `git tag -a vX.Y.Z` and `gh release create vX.Y.Z`.
- Publishing is automatic: a published GitHub release triggers
  `.github/workflows/publish.yml` (uv build + `uv publish` via PyPI Trusted
  Publishing, no token). The publish job re-checks that the tag, `pyproject`,
  `CITATION` and `__version__` versions all agree before uploading.

## Python version

Python 3.12 is the minimum supported version. `.python-version` pins the
local environment to 3.12, and CI runs the checks on 3.12.
