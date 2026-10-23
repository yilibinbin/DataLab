"""Shared choices and limits for the desktop and Web statistics forms."""
from __future__ import annotations

# Tuples are (Chinese label, English label, submitted value), matching the
# desktop schema binder and the Web template context.
STATISTICS_WORKFLOW_CHOICES = (
    ("常规统计", "Standard statistics", "standard"),
    ("协方差/相关矩阵", "Covariance/correlation matrix", "covariance_correlation"),
    ("分组统计", "Grouped statistics", "grouped_statistics"),
    ("Bootstrap 置信区间", "Bootstrap confidence intervals", "bootstrap_confidence_intervals"),
    ("假设检验", "Hypothesis tests", "hypothesis_tests"),
    ("时间序列/滚动统计", "Time-series / rolling", "time_series_rolling"),
)
STATISTICS_MODE_CHOICES = (
    ("算术平均", "Arithmetic mean", "mean"),
    ("描述统计", "Descriptive statistics", "descriptive"),
    ("加权平均（σ 加权）", "Weighted mean (σ)", "weighted_sigma"),
)
BOOTSTRAP_TARGET_CHOICES = (
    ("均值", "Mean", "mean"),
    ("中位数", "Median", "median"),
    ("修剪均值", "Trimmed mean", "trimmed_mean"),
    ("标准差", "Standard deviation", "std"),
    ("方差", "Variance", "variance"),
)
HYPOTHESIS_TEST_CHOICES = (
    ("单样本 t 检验", "One-sample t-test", "one_sample_t"),
    ("配对 t 检验", "Paired t-test", "paired_t"),
    ("Welch t 检验", "Welch t-test", "welch_t"),
    ("精确符号检验", "Exact sign test", "sign_test"),
    ("卡方拟合优度", "Chi-square goodness-of-fit", "chi_square_gof"),
)
HYPOTHESIS_ALTERNATIVE_CHOICES = (("双侧", "Two-sided", "two_sided"), ("小于", "Less", "less"), ("大于", "Greater", "greater"))
HYPOTHESIS_EXPECTED_SOURCE_CHOICES = (("期望计数", "Expected counts", "counts"), ("期望概率", "Expected probabilities", "probabilities"))
TIME_SERIES_METHOD_CHOICES = (("滚动均值", "Rolling mean", "rolling_mean"), ("滚动中位数", "Rolling median", "rolling_median"), ("滚动标准差", "Rolling standard deviation", "rolling_std"), ("指数加权移动平均", "EWMA", "ewma"))
TIME_SERIES_ALIGNMENT_CHOICES = (("右对齐", "Right", "right"), ("居中", "Center", "center"))
TIME_SERIES_DENOMINATOR_CHOICES = (("样本 (n-1)", "Sample (n-1)", "sample"), ("总体 (n)", "Population (n)", "population"))
TIME_SERIES_EWMA_PARAMETER_CHOICES = (("alpha", "alpha", "alpha"), ("span", "span", "span"))
MATRIX_MISSING_POLICY_CHOICES = (("按行删除缺失值", "Listwise deletion", "listwise"), ("按对删除缺失值", "Pairwise deletion", "pairwise"))

BOOTSTRAP_CONFIDENCE_DEFAULT = "0.95"
BOOTSTRAP_RESAMPLE_MIN = 100
BOOTSTRAP_RESAMPLE_MAX = 100_000
BOOTSTRAP_RESAMPLE_DEFAULT = 2_000
BOOTSTRAP_SEED_DEFAULT = ""
HYPOTHESIS_NULL_DEFAULT = "0"
HYPOTHESIS_ALPHA_DEFAULT = "0.05"
HYPOTHESIS_FITTED_PARAMETER_MIN = 0
HYPOTHESIS_FITTED_PARAMETER_MAX = 100
HYPOTHESIS_FITTED_PARAMETER_DEFAULT = 0
TIME_SERIES_WINDOW_MIN = 1
TIME_SERIES_WINDOW_MAX = 100_000
TIME_SERIES_WINDOW_DEFAULT = 3
TIME_SERIES_MIN_PERIODS_DEFAULT = 3
TIME_SERIES_EWMA_PARAMETER_DEFAULT = "alpha"
TIME_SERIES_EWMA_VALUE_DEFAULT = "0.5"
TIME_SERIES_EWMA_ADJUST_DEFAULT = False
