# Web statistics

The statistics page provides standard statistics plus five advanced workflows. The first row is the table header; subsequent rows may be separated by spaces, tabs, commas, or semicolons. Numeric values remain high-precision text and may use parenthesized uncertainty.

## Workflow

1. Select standard statistics, covariance/correlation matrix, grouped statistics, Bootstrap confidence intervals, hypothesis tests, or time-series/rolling statistics.
2. Enter one or more value columns (comma-separated) and the fields for the selected workflow. Initial visibility follows the current workflow, statistics mode, and Bootstrap target. JavaScript updates it immediately when options change; without JavaScript, submit the selected workflow first, then fill in its displayed fields. Hidden controls remain part of form submission; the server reads only fields for the selected workflow.
3. Submit to view the result table, raw-precision CSV, and LaTeX source. Enable PDF compilation when a PDF is needed.

## Workflows

- **Standard statistics**: arithmetic mean, descriptive statistics, or σ-weighted mean with sample/population variance, trimming, and a 95% mean interval.
- **Covariance/correlation matrix**: select at least two columns and choose listwise or pairwise missing-data handling.
- **Grouped statistics**: provide a text group column and one or more value columns, with an optional σ column; groups are reported in first-seen order.
- **Bootstrap confidence intervals**: bootstrap the mean, median, trimmed mean, standard deviation, or variance. The percentile confidence level is fixed at 95%; an integer seed is optional and makes runs reproducible.
- **Hypothesis tests**: one-sample t, paired t, Welch t, exact sign, and chi-square goodness-of-fit. Supply the second column, null parameter, alternative, significance level, and expected counts/probabilities as required.
- **Time-series/rolling statistics**: rolling mean, median, standard deviation, and EWMA with optional time column, window/minimum periods, alignment, denominator, and EWMA alpha/span.

Advanced workflows share request construction and the high-precision statistics core with the desktop, so their semantics are aligned. Multi-column Bootstrap and time-series runs are computed per column and merged into one result.

## Web resource limits

Limits are checked before acquiring the mpmath computation lock. Defaults can be overridden by environment variables and remain bounded by core limits:

- `DATALAB_WEB_MAX_DPS`: mpmath precision, default 2000 digits;
- `DATALAB_WEB_MAX_MC_SAMPLES`: Monte Carlo/Bootstrap samples, default 200000;
- `DATALAB_WEB_MAX_MC_WORK`: Monte Carlo work, default 20000000.

Bootstrap also checks `resample count × selected value-column count × data-row count`. Over-budget requests show a specific bilingual error. Advanced Web requests use serial parallel configuration so a submission does not start background processes.

## Exports

Result CSV uses computation precision by default. The “export displayed format” button applies the table’s decimal/scientific display settings. The raw-data CSV retains the input columns and serializes values at computation precision. LaTeX and optional PDF are generated from the same semantic result snapshot.
