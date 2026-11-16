# Capability matrix

DataLab has three entry points: the desktop application, the web application and the command-line batch runner (`python -m cli batch`). All three share the same computation core (`datalab_core`, `fitting/`, `extrapolation_methods/`, `root_solving/`), so results follow the same conventions; they differ in which settings and workflows each entry point exposes.

Legend: ✓ supported; — not available; "API" means available only through an HTTP endpoint, with no form on the page.

## Computation

| Feature | Desktop | Web | CLI batch |
|---|---|---|---|
| Sequence extrapolation: power-law (3-point), Richardson, Shanks, Levin u, custom (A,B,C) | ✓ | ✓ | — |
| Sequence extrapolation: Wynn ε acceleration | — | — | ✓ (`operation: calc`, fixed `wynn_epsilon`) |
| Error propagation: first/second-order Taylor, Monte Carlo, constants table | ✓ | ✓ | — |
| Fitting: polynomial, inverse power, Padé, power limit, custom model, selected-fit comparison | ✓ | ✓ | Partial (`operation: fit`: linear, quadratic/cubic polynomial, inverse power) |
| Fitting: implicit (self-consistent) models | ✓ | — | — |
| Fitting: parameter constraints (bounds, initial values) | ✓ | — | — |
| Fitting: weighted fits, "Scale parameter errors by √χ²_red" option | ✓ | ✓ | — |
| Fitting: MCMC refinement | ✓ | ✓ (polynomial / inverse power) | — |
| Fitting: automatic model selection | — (auto-fit settings in old workspaces are downgraded to an ordinary fit) | API (`/api/auto-fit/stream`) | — |
| Statistics: mean, descriptive statistics, σ-weighted mean, trimmed mean | ✓ | ✓ | — |
| Statistics: bootstrap confidence intervals, covariance/correlation matrices, grouped statistics, hypothesis tests, rolling/EWMA time series | ✓ | ✓ | — |
| Root solving: single equation, systems, uncertain constants, Monte Carlo uncertainty | ✓ | ✓ | — |
| Root solving: batch solving over data columns | ✓ | — | — |
| Unit annotations and dimensional checks | ✓ | — | — |
| Multi-process parallel computation | ✓ | — (web requests run serially) | — |

## Results and export

| Feature | Desktop | Web | CLI batch |
|---|---|---|---|
| LaTeX tables, PDF compilation | ✓ | ✓ | — |
| Plots | ✓ | ✓ | — |
| CSV export | ✓ | ✓ (full precision by default, plus an "as displayed" export) | — (results are written as JSON) |
| `.datalab` workspace save/restore | ✓ | — | — |
| Report bundles, recipes | ✓ | — | — |
| Jupyter notebook export | Python library only (`datalab_latex.notebook_export`) | — | — |

## Running and collaboration

| Feature | Desktop | Web | CLI batch |
|---|---|---|---|
| Background computation with cancel | ✓ | ✓ (with JavaScript: queued / computing / LaTeX, plots, PDF stages with elapsed time and Cancel; falls back to an ordinary submit otherwise) | — |
| Real-time collaboration | — | ✓ (off by default; enable with `DATALAB_ENABLE_COLLAB=1`, single-process deployment) | — |
| Automatic updates | ✓ | — | — |
| Chinese/English UI, dark theme, help | ✓ | ✓ | — |

## Precision and resource limits

| Item | Desktop | Web | CLI batch |
|---|---|---|---|
| Working precision (mpmath significant digits) | Up to 1 000 000 (core hard limit) | Default cap 2000 (`DATALAB_WEB_MAX_DPS`, never above the core limit) | Set by `precision` in the YAML, range-checked |
| Monte Carlo samples | UI ranges: error propagation ≤ 200 000, root solving ≤ 50 000, bootstrap resamples ≤ 100 000 (core hard limit 1 000 000) | Default cap 200 000 (`DATALAB_WEB_MAX_MC_SAMPLES`) | — |
| Total Monte Carlo work | Core hard limit 100 000 000 | Default cap 20 000 000 (`DATALAB_WEB_MAX_MC_WORK`); bootstrap "resamples × values × columns" counts too | — |
| Default precision when a page leaves it blank | Each panel's own setting | 16 digits; 80 for power-law, accelerators and fitting | — |

Over-limit web requests are rejected with a bilingual explanation before they take the computation lock.
