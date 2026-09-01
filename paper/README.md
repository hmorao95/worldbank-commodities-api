# Paper: quantifying and optimizing fuel tax revenue under tax evasion

Target journal: European Journal of Operational Research (EJOR).

## Submission file

- `manuscript.tex`: the unified elsarticle manuscript. Abstract, introduction,
  related literature, model, data and calibration, numerical study, and
  conclusions, with one consolidated bibliography. Requires `elsarticle.cls`
  (ships with TeX Live) and the figures in `figures/`.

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

- `numerical_study.py`: calibrates the model and produces the figures and the
  results table. Runs on `numpy` and `matplotlib`.
- `estimation.py`: reconstructs the gap estimator on the real series and prints
  the netting sensitivity; produces the estimation figure.
- `figures/`: `revenue-gap`, `evasion-response`, `enforcement`, `allocation`,
  `estimation`, each as `.png` (preview) and `.pdf` (manuscript).

## Building

```
python numerical_study.py          # regenerate figures
pdflatex manuscript && pdflatex manuscript
```

`paper/` is excluded from the package quality gate in `pyproject.toml`; it holds
research and manuscript sources, not package code.
