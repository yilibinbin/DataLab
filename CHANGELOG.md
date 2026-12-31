# Changelog

All notable changes to DataLab are documented in this file.
DataLab follows [Semantic Versioning](https://semver.org/) and the
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) format.

## [Unreleased]

## [2.9.0] — 2026-12-31

Full-package debug hardening (PR #87), Desktop UI modernization (PR #88), and Web UI modernization (PR #89). Every item below has regression tests.

### Added
- **Desktop UI modernization (PR #88)**:
  - 14 pure-Qt 2× DPR vector icons (`app_desktop/icons.py`, zero `QtSvg` dependency) with theme-aware toolbar icon re-tinting, vertical group dividers, and backwards-compatible `make_toolbar_button()` supporting both icon names and `QStyle.StandardPixmap`.
  - Modernized form controls, checkboxes (crisp checkmark glyphs and distinct `:checked:disabled` appearance), splitter handles, borderless workspace canvas, themed `OptionsDialog` with hairline dividers, and unified semantic tokens (`_TOKENS`) in `app_desktop/theme.py` / `app_desktop/theme_controls.py`.
  - Guided empty-state panel (`app_desktop/empty_state.py`) with 16px bold heading, muted hint, `Open examples` / `Run calculation` quick actions, and shortcut chips.
- **Web UI modernization (PR #89)**:
  - Unified Slate/Blue light (`#f3f5f7` / `#2563eb`) and dark (`#14171c` / `#3b82f6`) design system matching the Desktop workbench, removing legacy cyan-mint radial gradients and hardcoded navy backgrounds while preserving WCAG AA contrast and `:focus-visible` contracts.
  - Responsive desktop-parity two-pane workbench layout (`>= 1140px`) across all 5 compute pages (`/`, `/fit`, `/error`, `/roots`, `/stats`) with sticky right-side results pane and bilingual guided empty state (`workbench_empty.html`), collapsing to a single column on narrow screens.
  - Modernized `#stream-progress` indicator (pulsing dot respecting `prefers-reduced-motion` and dynamic sticky offset preventing header overlap) and `#collab-dialog` modal card with WCAG AA contrast across both themes.
- **CLI `-V` / `--version` flag (PR #87)**.

### Fixed
- **Desktop polish & usability (PR #87)**:
  - Removed invalid top-level `QMenu` icons; improved dark-theme `PlaceholderText` / `Mid` / `Dark` palette readability.
  - Auto-expanded and screen-clamped `history_popup` (restoring its parent on hide); hid legacy duplicate `函数支持` buttons.
  - Made `result_status_strip` mode-aware with recorded run elapsed duration (preserving elapsed time on repeated stop during language switches); fixed English colon and uncertainty semantics in screen-clamped `result_overview_popover`.
- **Packaging, security & typing hygiene (PR #87)**:
  - Bundled `data_extrapolation_gui.py` and `DataLab.png` in the wheel; added `cryptography` to `DataLab.spec` and build scripts.
  - Added `Referrer-Policy` and `Permissions-Policy` security headers; replaced all inline `onclick=` handlers with guarded delegated click listeners (`document.addEventListener` feature-checked for minimal DOM mocks).
  - Enforced HTTPS/loopback scheme checks and `ValueError` guards for malformed URLs in `crash_reporter`.
  - Fixed `root_solving/plotting.py` and `datalab_core` mypy issues and removed duplicate PNG writes.
- **Review hardening (PR #88 / PR #89)**:
  - Guarded temporary icon directory creation/saving against `OSError` in `app_desktop/icons.py`; restored process-global `QApplication` palette/stylesheet between desktop modernization tests.
  - Localized empty-results preview landmark via `data-i18n-aria="workbench.emptyAria"`.

## [2.8.0] — 2026-12-31

Full-project debugging pass (PR #85) and desktop workbench overhaul (PR #84). Every item below has a regression test.

### Added
- Desktop two-pane workbench overhaul: toolbar-driven Run/Stop, options/history/overview popups, sheet-tabbed Input/Constants cards with independent file precedence, and a design-token theme pass.
- On-demand LaTeX rebuild from persisted result snapshots with engine-adaptive `siunitx` digit grouping (native S-column width when supported, app-side fallback otherwise).
- Web `self_consistent` (implicit) fitting mode mirroring desktop form validation and solver options.
- Quadratic three-point extrapolation option exposed in the desktop selector.
- Per-IP rate limiting on Web compute POST routes and `/api/run/<page>` streaming submissions.
- Web progress and cancel: with JavaScript enabled the five computation pages
  submit through `POST /api/run/<page>` (server-sent events) and show the
  current stage (queued, computing, LaTeX, plots, PDF, rendering), the elapsed
  time and a Cancel button. Cancelling or closing the page stops the
  computation at its next checkpoint and frees the shared computation lock;
  a request still waiting for the lock gives up as soon as it gets it. Without
  streaming support the form falls back to an ordinary POST, which renders
  the same page. `SessionService.submit` now honours an outer cancellation
  scope as well as its own checker.
- Web advanced statistics: bootstrap confidence intervals, covariance /
  correlation matrices, grouped statistics, hypothesis tests and rolling /
  EWMA time series are now available on the web statistics page, using the
  same request builders and table parser as the desktop (one shared
  implementation, checked against a frozen copy of the previous desktop
  code). Results keep full precision in the raw CSV, bootstrap work is
  checked against the web Monte Carlo limits before the computation lock,
  and only bilingual user-input errors are shown.
- Web real-time collaboration UI (opt-in with `DATALAB_ENABLE_COLLAB=1`,
  off by default): create or join a room from any page, share form inputs and
  the data table with a bilingual participant list. Updates carry a
  server-assigned version so every client converges on the server state;
  table text that the spreadsheet would reject stays a local draft. The
  invite token travels only in the URL fragment and an `X-Collab-Token`
  header (no `?token=` query); empty rooms are kept until the idle TTL. Ships
  socket.io-client 4.8.4 (MIT) locally; the CSP allows `ws:`/`wss:` for the
  current host only while collaboration is enabled. The development server
  refuses non-loopback hosts when collaboration is on and debug is off.

### Changed (results or accepted input may differ)
- Weighted fits now treat supplied uncertainties as **absolute σ** by default:
  the parameter covariance is `(JᵀWJ)⁻¹` and is no longer multiplied by
  χ²/dof, so a perfect fit no longer reports zero parameter errors. A new
  “Scale parameter errors by √χ²_red” option (desktop, web, workspaces,
  recipes) restores the relative-weight convention. Known-σ fits use
  χ²-based AIC/BIC (`χ² + 2k`, `χ² + k ln n`).
- Error propagation rejects data columns, constants, aliases or reserved
  names that collide after normalisation instead of silently shadowing or
  renaming them.
- Root solving enforces declared lower/upper bounds on every path and
  brackets sign changes; a bounded problem with no root in range now reports
  “not converged” instead of returning an out-of-range root. The non-scan
  residual tolerance scales with the working precision.
- Weighted mean treats only an exact `σ = 0` as an anchor (small positive σ
  are ordinary weights). χ² goodness-of-fit excludes structural-zero
  categories from the degrees of freedom and rejects `expected = 0` with
  `observed > 0`.
- Formula expressions are validated once by the shared engine (including
  function arity) before evaluation, compilation or LaTeX formatting.
- Web pages now show the specific bilingual reason for an input error (for
  example the line and cell that could not be parsed) instead of a generic
  message; internal errors still show a generic message and are logged
  without echoing their text. Core failure envelopes carry an
  `error_category` (`user_input` or `internal`).
- Web: precision and Monte Carlo work are capped (`DATALAB_WEB_MAX_DPS`,
  default 2000; `DATALAB_WEB_MAX_MC_SAMPLES`, default 200 000;
  `DATALAB_WEB_MAX_MC_WORK`) and over-limit requests are rejected before the
  computation lock. Pages without a precision entry use their page default
  (16, or 80 for power-law/accelerators/fitting) instead of the process-wide
  mpmath precision. The core rejects precision above 1 000 000 digits and
  caps Monte Carlo samples/work.
- The per-user process limit for LaTeX compilation (`DATALAB_LATEX_MAX_PROC`,
  POSIX `RLIMIT_NPROC`) is now off unless set. It counts every process of
  the user, so the former default of 2048 made XeLaTeX fail on busy desktops
  with a misleading "I can't write on file" error. CPU, memory and file-size
  limits and the disabled shell escape are unchanged.
- `.datalab` workspaces and report bundles must list exactly the archive
  members they contain; undeclared members are rejected.
- Removed the desktop unit-annotation UI (`单位标注`) to streamline options.
- Tightened Web implicit `max_iter` validation (1–10 000) and guarded the full
  LaTeX formatting pipeline against ambient precision loss and large integer
  parts.

### Fixed
- Data fidelity: desktop paste, CLI CSV input, CLI fit JSON, notebook export
  and web CSV/`data-raw` keep full decimal precision (no binary64 round
  trip); pasted numbers outside the binary64 range are kept as text.
- `precision_guard` serialises the process-wide mpmath precision with a
  re-entrant lock (rebuilt after `fork`); thread pools run serially inside a
  guard to avoid deadlock.
- Power-law extrapolation validates its real domain; Levin fallback emits a
  warning; worker budgets are released even when stopping a process fails.
- Parameter constraints validate bounds and finite values; `compose()` never
  leaves the bounds. MCMC takes an optional seed and reports the seed used.
- Security hardening: formula → LaTeX formatting no longer uses dynamic
  evaluation; LaTeX compilation uses a fixed file name, kpathsea paranoid
  file access and shorter error summaries; collaboration `leave` only ends
  the caller's own membership, revokes its authorisation, repeated joins
  count once, room creation is rate limited and online rooms are never
  evicted; the SSE deadline now interrupts the real fit path.
- Packaging: the wheel ships `datalab_core`, top-level shims, web templates,
  static files, help specs and docs (checked by `tools/wheel_smoke.py` in CI);
  PyInstaller builds use `--noupx`; release mode (`DATALAB_RELEASE=1`) makes
  OS code signing and notarisation hard gates.
- CLI: colliding job outputs are rejected and results are written atomically.
- Desktop updater: downloads can be cancelled and have stall and total
  deadlines (short read timeouts, so cancel takes effect within about a
  second); update checks and the final verification run off the GUI thread
  with a real deadline; exit no longer force-terminates update threads and
  removes partial downloads; stale update locks left by dead processes are
  taken over; the verified installer is staged in a private directory and
  re-verified (macOS `.pkg` signature checked) before launch; download URLs
  must be HTTPS on allow-listed hosts at every redirect. Tests no longer read
  or write the real user settings and update cache.
- Desktop: advanced statistics run on a cancellable worker (core loops check
  for cancellation); a busy indicator and elapsed time are shown; the toolbar
  Run/Stop follows the run state; manual-table structure edits mark the
  workspace dirty; the constants editor keeps a usable viewport; equation
  systems preview as stacked `F_1 … F_n`; formula previews are readable in the
  dark theme; `?` help buttons have bilingual names and keyboard focus.
- Web: `ui_specs.js` is loaded (method switching, Levin fields, help);
  power-law defaults come from `shared/ui_specs.py`; root solving accepts
  uncertain constants, Monte Carlo samples and a seed; English table headers,
  versioned footer, first-`" / "` bilingual split, shared help placeholders,
  accessible help and spreadsheet dialogs, paste size limits, labelled
  controls, announced status messages, ≥ 3:1 focus rings and a scrollable
  mobile navigation.
- Error-propagation LaTeX tables render `inf`/`NaN` as placeholder cells;
  special functions (erf, ζ, Γ, Bessel, polylog, hypergeometric, log₁₀, power)
  have proper LaTeX.
- Workbench overhaul & review hardening (PR #84): non-finite value guards in
  LaTeX table formatting and fitting reports, Shanks convergent diagnostics,
  docs TOC anchor regex, desktop constants-file precedence, workspace
  save/restore edge cases (preserving attachments on missing files and
  requiring `source_kind == "file"`), LaTeX preview concurrency/failure status
  handling, custom LaTeX engine preservation across language switches,
  interactive statistics worker/workflow on-demand TeX stashing, `FitJob`
  serialization for `latex_group_size`/`uncertainty_digits`, and bilingual
  messages for SSE wall-clock timeouts and missing archive members.

## [2.7.4] — 2026-06-04

### Fixed
- Improved root-solving GUI layout bounds so the configuration pane cannot
  be narrowed enough to hide controls.
- Fixed root-solving result display and LaTeX export to preserve compact
  value-with-uncertainty formatting.
- Kept root-solving LaTeX export settings stable across background worker
  completion.
- Added SciPy package coverage and smoke checks for packaged desktop builds.
- Hardened root-solving worker payload defaults and result formatting for
  compatibility with older or partial workspace data.

## [2.7.3] — 2026-06-03

### Added
- Added localized root-solving result output, warnings, logs, and
  LaTeX table export.

### Changed
- Parallelized batch root solving through the shared parallel backend
  while reusing prepared root-expression systems.
- Removed the visible root-solving Auto mode and migrated legacy
  root-solving workspaces to scalar mode.
- Included SciPy in the packaged desktop application for
  double-precision root solving and fitting paths.

### Fixed
- Preserved high-precision root result values for raw result payloads
  and LaTeX export.
- Made root-solving constants default to disabled in the desktop UI.
- Kept root-solving workspace restore paths from retaining stale UI
  state when older workspaces omit root configuration.

## [2.7.2] — 2026-06-03

### Changed
- Simplified root-solving uncertainty controls by replacing the visible
  automatic mode with explicit Taylor, Monte Carlo, and disabled options.
- Added a Taylor order control that supports first- and second-order
  derivative propagation while preserving legacy workspace compatibility.

### Fixed
- Kept root-solving uncertainty normalization shared between desktop workers
  and the root-solving backend.
- Persisted Taylor-order changes in workspace dirty tracking and workspace
  restore paths.

## [2.7.1] — 2026-06-03

### Added
- Added selectable uncertainty propagation methods for root solving,
  including automatic linear propagation, Monte Carlo propagation,
  scalar second-order propagation, and an option to disable propagation.
- Added root-solving example workspaces for linear uncertainty,
  Monte Carlo uncertainty, and batch quadratic solving.

### Changed
- Persisted root-solving uncertainty options in workspace files and
  worker payloads.
- Improved root-solving result metadata so uncertainty method choices
  are reported consistently.

### Fixed
- Hardened restoration of root-solving uncertainty settings from
  saved workspaces.
- Improved validation and diagnostics for malformed root-solving
  workspace settings and Monte Carlo sample counts.

## [2.7.0] — 2026-06-02

### Added
- Added a dedicated root-solving workflow with scalar, polynomial,
  system, and scalar multi-root scan modes.
- Added batch root solving from input data columns, including constants,
  uncertainty-aware inputs, result tables, CSV output, and workspace
  persistence.

### Changed
- Reused the shared computation-input and constants-normalization
  paths for root-solving data so formula symbols, constants, and data
  columns are validated consistently.

### Fixed
- Hardened root-solving result restoration, stale display cleanup,
  header-only data handling, and expression-scope validation.

## [2.6.0] — 2026-06-01

### Added
- Added a generic output-inversion initializer for self-consistent and
  implicit fitting models when the output expression can be inverted
  from the target values.

### Changed
- Simplified implicit fitting backend selection by keeping the
  observed-linear fast path and routing other implicit models through
  the general output-space solver.
- Removed obsolete implicit backend toggles and stale specialized
  implicit strategy paths.

### Fixed
- Preserved uncertainty-bearing sigma values when self-consistent fits
  are sent through worker subprocesses.
- Recomputed target-dependent implicit candidates for systematic
  refits so uncertainty analyses use the correct output targets.

## [2.5.2] — 2026-05-31

### Fixed
- Preserved rendered result table formatting when saving and reopening
  workspace files.
- Kept workspace result snapshots compatible with existing plain-text
  snapshots.

## [2.5.0] — 2026-05-31

### Changed
- Refined fitting workflows around explicit model selection and shared
  fitting input normalization.

### Fixed
- Preserved custom fitting constants during parameter normalization.
- Rejected ambiguous or missing CLI batch fit models instead of changing
  fitting behavior silently.
- Normalized fitting constants, parameter names, and uncertainty inputs
  consistently across desktop, web, and CLI paths.
- Preserved weighted-fitting uncertainty semantics and rejected invalid
  non-finite uncertainties.
- Made checked-in workspace examples byte-stable across Python and zlib
  versions.
- Restored custom parameter constraints before loading workspace parameter
  rows, including legacy workspace formats.
- Hardened implicit fitting derivative and sequence length guards.

### Removed
- Removed the AIC/BIC model-selection workflow from desktop, web, CLI,
  and public fitting exports. Use explicit fitting models instead.

## [2.4.0] — 2026-05-29

### Added
- Added desktop parallel compute preferences for execution mode, worker
  count, reserved CPU cores, nested parallelism policy, and backend
  rollback gates.
- Added a shared parallel backend for serial, thread, process, and
  killable subprocess execution.

### Changed
- Routed sampling and self-consistent fitting subprocess execution
  through the shared backend while preserving rollback behavior.

### Fixed
- Cleaned up active fitting subprocesses during shutdown and made
  multiprocessing child shutdown handling safer.

## [2.3.2] — 2026-05-29

### Added
- Added rendered formula previews for custom formulas, error
  propagation, custom fitting, and self-consistent fitting editors.
- Added shared custom and self-consistent fitting parameter and
  constants editors with automatic parameter detection.

### Changed
- Unified constants and parameter editing across fitting workflows so
  table and text drafts, constraints, and workspace state use shared
  components.

### Fixed
- Preserved custom and self-consistent fitting parameter and constants
  drafts in workspace files, including disabled editors and inactive
  text-view drafts.
- Passed custom fitting constants through manual and worker execution
  paths.

## [2.3.1] — 2026-05-28

### Changed
- Refined the self-consistent / implicit fitting workflow with a
  formula-first editor, independent parameter and constants tables, and
  clearer generic defaults.
- Moved self-consistent fitting execution through a subprocess boundary
  so long implicit fits can be cancelled or timed out more reliably.

### Fixed
- Preserved high-precision implicit parameter values through workspace
  restore and worker serialization.
- Preserved draft implicit constants rows in workspace files, including
  duplicate or incomplete rows that should remain editable.
- Marked workspaces dirty when persisted implicit fitting controls are
  changed.

## [2.3.0] — 2026-05-28

### Added
- Added a general self-consistent / implicit fitting model for user
  defined variables, implicit equations, and output expressions.
- Added a quantum-defect implicit-model preset built on the general
  self-consistent fitting mechanism.
- Preserved self-consistent fitting setup and results in `.datalab`
  workspace files and fitting reports.

### Changed
- Improved update dialogs with localized platform-specific release
  messages and visible download progress including transfer speed.

### Fixed
- Preserved the native macOS application icon path so packaged Dock
  icons keep the expected rounded app appearance.
- Kept generic implicit-model parameter inference independent from the
  quantum-defect preset constants.

## [2.2.1] — 2026-05-28

### Added
- Registered `.datalab` workspace files with the desktop app on macOS
  and Windows installers.
- Added startup and file-open handling so opening a `.datalab`
  workspace from the operating system restores the saved workspace
  directly.

### Fixed
- Preserved unsaved-work prompts and busy-worker guards when opening a
  workspace from the operating system.
- Hardened repeated or unsupported file-open events so failed opens do
  not block later valid workspace opens.

## [2.2.0] — 2026-05-26

### Added
- Added a user-authorized installer-based update flow with release-note
  prompts, offline-friendly automatic checks, installer integrity
  verification, and platform installer packaging hooks.

## [2.1.0] — 2026-05-26

### Added
- Desktop app now supports self-contained `.datalab` workspace files
  for saving and reopening a calculation session.
- Workspace files preserve embedded input data, constants, current
  configuration, LaTeX source, CSV/result text, and saved plot
  snapshots without depending on the original input file paths.
- File menu now includes New, Open, Save, and Save As workspace
  actions with dirty-state window titles and prompts for unsaved work.

### Changed
- Restored workspace results are clearly treated as saved snapshots:
  users can inspect and export saved artifacts, and recomputation
  restores full live result interactivity.

### Security
- `.datalab` files are validated as hostile ZIP input, including
  schema checks, path traversal rejection, duplicate-entry detection,
  attachment limits, and plot/source hash validation.

## [2.0.2] — 2026-05-02

### Added
- Desktop Help menu now links to the public project homepage and checks
  GitHub Releases for newer DataLab versions.
- About dialog now uses a native rich-text presentation with the DataLab
  icon, repository link, license link, and desktop documentation link.

### Fixed
- PyInstaller-frozen desktop builds no longer reopen extra GUI windows
  when automatic fitting starts multiprocessing worker processes.
- Frozen desktop packages now bundle `pyproject.toml` and the app icon
  image so version display, update checks, and About branding work in
  packaged apps.
- Update checker now prefers bundled version metadata over stale
  installed package metadata, so released apps do not falsely report
  themselves outdated.

## [2.0.0] — 2026-04-26

First public release. Desktop is shipped as one-click installable
macOS / Windows bundles with Python, PySide6, and the full scientific
stack embedded — no external runtime needed.

### Added
- **Sequence extrapolation** — Richardson, Wynn-ε, Levin u-transform,
  custom power-law formulas
- **Curve fitting** — automatic model selection by AIC/BIC + optional
  MCMC posterior refinement
- **Error propagation** — `1.23(4)[-2]` compact uncertainty syntax +
  SymPy-based symbolic partial derivatives
- **Weighted statistics** — weighted mean, standard error, RMS
  dispersion
- **LaTeX export + inline PDF preview** — Tectonic engine by default
  (auto-downloaded to `~/.datalab/bin/`, no TeX Live install needed);
  pdflatex / xelatex still selectable
- **Bilingual UI** — 中文 / English toggleable from the menu
- **5 bundled example files** under `examples/` covering all four
  modes
- **Two frontends, one core** — PySide6 desktop + Flask web app share
  the same `extrapolation_methods/`, `fitting/`, `datalab_latex/`,
  `shared/` packages

### Fixed
- siunitx v2 / v3 (incl. Tectonic-bundled v3.0.49) full
  compatibility — `digit-group-size` guard date = 2024-01-01
- Pathological fit parameters no longer produce 21-digit integers
  like `4(1543551156637860)[\text{-18}]` in LaTeX output
- LaTeX tab — line-number gutter + engine selector moved to the
  semantically correct location (was previously inside the compute
  panel)
- Data table — equal column widths + add/remove row & column
  buttons (previously could only add)
- Windows GBK / CP936 encoded `.tex` files now load correctly
- MCMC pre-flight + health checks prevent NaN walkers from
  contaminating the chain
- `DataLab.spec` paths are portable — any clone can build, not just
  the original author's machine

### Tests
- `pytest -q` → **769 passed, 11 skipped**
- Coverage spans high-precision Mathematica reference values, all four
  modes end-to-end, and every LaTeX output path

[Unreleased]: https://github.com/yilibinbin/DataLab/compare/v2.5.0...HEAD
[2.5.0]: https://github.com/yilibinbin/DataLab/compare/v2.4.0...v2.5.0
[2.4.0]: https://github.com/yilibinbin/DataLab/compare/v2.3.2...v2.4.0
[2.3.2]: https://github.com/yilibinbin/DataLab/compare/v2.3.1...v2.3.2
[2.3.1]: https://github.com/yilibinbin/DataLab/compare/v2.3.0...v2.3.1
[2.3.0]: https://github.com/yilibinbin/DataLab/compare/v2.2.1...v2.3.0
[2.2.1]: https://github.com/yilibinbin/DataLab/compare/v2.2.0...v2.2.1
[2.2.0]: https://github.com/yilibinbin/DataLab/compare/v2.1.0...v2.2.0
[2.1.0]: https://github.com/yilibinbin/DataLab/compare/v2.0.2...v2.1.0
[2.0.2]: https://github.com/yilibinbin/DataLab/compare/v2.0.0...v2.0.2
[2.0.0]: https://github.com/yilibinbin/DataLab/releases/tag/v2.0.0
