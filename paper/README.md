# Paper: quantifying and optimizing fuel tax revenue under tax evasion

Target journal: European Journal of Operational Research (EJOR).

## Submission file

- `manuscript.tex`: the unified elsarticle manuscript. Abstract, introduction,
  related literature, model, data and calibration, numerical study, and
  conclusions. It carries two reference lists: one for the core paper after the
  conclusion, and a separate list for the online appendix at the end. Data
  sources (ENSE, DGEG, Banco de Portugal, EPCOL) are cited in the core list.
  Requires `elsarticle.cls` (ships with TeX Live) and the figures in `figures/`.

## Section drafts (superseded by the manuscript, kept for iteration)

- `introduction.tex`: standalone abstract and introduction.
- `model.tex`: standalone theoretical model with proofs.
- `model-diagram.tex` and `model-diagram-body.tex`: the TikZ model-structure
  diagram. The body is shared: the standalone wrapper and the manuscript both
  `\input` it. Build the standalone with `pdflatex model-diagram`.

## Supporting analysis and sources

- `research-plan.md`: the blueprint (argument, model derivation, empirical design).
- `literature-and-data.md`: sourced literature review and Portuguese data map.
- `epcol-study-2026.md`: extraction and critical appraisal of the EPCOL study
  used for calibration.
- `numerical-study.md`: calibration, results, and caveats for the numerical study.
- `estimation.md`: Section 4 draft, the gap estimator reconstructed on the real
  ENSE, Banco de Portugal, and DGEG series, with the netting correction.

## Reproducible code and figures

The scripts are single-file with PEP 723 inline dependencies, so `uv run` builds
their environment on the fly; they are linted and formatted with `ruff` and
type-checked with `ty` (Astral).

- `numerical_study.py`: calibrates the static model and produces the results
  table and the `revenue-gap`, `evasion-response`, `enforcement`, and
  `allocation` figures.
- `dynamic_study.py`: solves the discounted dynamic program (Section 6) by value
  iteration and produces the `dynamic-policy` figure.
- `estimation.py`: reconstructs the gap estimator on the real series and prints
  the netting sensitivity; produces the `estimation` figure.
- `figures/`: each figure as `.png` (preview) and `.pdf` (manuscript).

## Building

```
uv run numerical_study.py          # static figures and results table
uv run dynamic_study.py            # dynamic-policy figure
uv run estimation.py               # estimation figure and netting sensitivity
pdflatex manuscript && pdflatex manuscript
```

Lint, format, and type-check the code with Astral's tools:

```
uvx ruff check .
uvx ruff format .
uvx --with numpy --with matplotlib ty check .
```

`paper/` is excluded from the package quality gate in `pyproject.toml`; it holds
research and manuscript sources, not package code.
