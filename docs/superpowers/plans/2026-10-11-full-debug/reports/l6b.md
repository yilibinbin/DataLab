# L6b 报告
状态：DONE_WITH_CONCERNS

## 条目
| ID | 结果 | 根因（1–2 句） | 修复摘要 | 新测试（文件::名称） | RED 失败摘要 |
|---|---|---|---|---|---|
| L6b-1 | FIXED | 前任实现者已完成并提交（ef06635）；本轮未重做。 | 保留既有实现。 | — | 未新增；相关测试回归通过。 |
| L6b-2 | FIXED | 运行态只有静态 Running/状态栏文字，没有不确定进度指示和耗时计时。 | 结果概览增加忙碌 `QProgressBar` 与 `QElapsedTimer`/1 秒 `QTimer` 耗时标签；运行开始显示并计时，完成、取消、失败及启动失败时停止并隐藏；双语可访问元数据随语言刷新。 | `tests/test_fd_l6b_run_progress.py::test_progress_indicator_and_elapsed_label_track_a_running_worker`；`::test_progress_indicator_stops_when_the_worker_is_cancelled_or_fails`；`::test_progress_indicator_stops_when_the_worker_fails_to_start`；`::test_progress_indicator_has_bilingual_accessible_names`；`::test_elapsed_time_format` | 本轮接手时半成品测试已存在；运行结果未再现失败，11 项全通过。 |
| L6b-3 | FIXED | 前任实现者已完成并提交（32c1ca2）；本轮未重做。 | 保留既有实现。 | — | 未新增；相关测试回归通过。 |
| L6b-4 | FIXED | “?” 控件普遍设置为 `Qt.NoFocus`，部分没有 accessibleName，或名称不会随语言注册刷新。 | 所有发现的问号帮助控件改为可聚焦，补充按主题区分的中英文 accessibleName/Description，并注册语言切换；覆盖外推、求根、数据文件、单位/常数帮助控件。 | `tests/test_fd_l6b_accessibility.py::test_question_mark_help_buttons_have_bilingual_accessible_metadata_and_tab_focus` | 基线运行失败：`assert all(name and name != "?" for name in zh_names)`；修复后通过。 |

## 提交
- 未提交，由协调者提交
- L6b-2：`app_desktop/window_extrapolation_mixin.py`、`app_desktop/workbench_results.py`、`tests/test_fd_l6b_run_progress.py`
- L6b-4：`app_desktop/views/helpers.py`、`app_desktop/views/extrapolation.py`、`app_desktop/views/root_solving.py`、`app_desktop/panels.py`、`app_desktop/constants_editor.py`、`tests/test_fd_l6b_accessibility.py`
- 报告：`docs/superpowers/plans/2026-10-11-full-debug/reports/l6b.md`

## 验证
- `$PY -m pytest -q -p no:cacheprovider tests/test_fd_l6b_run_progress.py tests/test_fd_l6b_accessibility.py` → 12 passed
- `$PY -m pytest -q -p no:cacheprovider -n 2 $(cat /tmp/l6b_related.txt)` → 762 passed
- `$PY -m ruff check app_desktop/window_extrapolation_mixin.py app_desktop/workbench_results.py app_desktop/views/helpers.py app_desktop/views/extrapolation.py app_desktop/views/root_solving.py app_desktop/panels.py app_desktop/constants_editor.py tests/test_fd_l6b_run_progress.py tests/test_fd_l6b_accessibility.py` → All checks passed
- `$PY -m pytest -q -p no:cacheprovider tests/test_fd_l6b_accessibility.py tests/test_fd_l6b_run_progress.py tests/test_constants_editor.py` → 47 passed
- `git diff --check` → 通过
- `git status --short` → 仅包含本 lane 文件：上述实现、测试及本报告

## 已有测试改动
- 无

## 越界修改
- `app_desktop/constants_editor.py` — 常数编辑器内部也创建了问号帮助按钮；为满足 L6b-4“每个问号按钮”要求，最小补充可聚焦及双语元数据。

## 风险与遗留
- L6b-2 的耗时标签以 Qt 单调时钟显示，测试通过注入时钟验证；全项目测试由协调者合并后执行。
- L6b-1、L6b-3 按续做简报视为已提交，本轮仅通过相关回归测试确认未引入失败。

## 审查修复第 1 轮

状态：BLOCKED（本轮三项代码修复及定向测试已完成；完整验收未达 0 failed）。本轮不提交（遵循本轮派发，覆盖公共规则中的提交要求）。

### 修复及 RED/GREEN

| 审查项 | 结果与最小修复 | 回归测试 | RED 摘要 |
|---|---|---|---|
| 1 / L6b-1 | FIXED：滚动窗口、EWMA 每点、矩阵每列/列对调用 `session.check_cancelled()`；矩阵对称性校验同样按列对响应取消。假设检验确有线性/更高规模数值循环，补齐输入转换、均值/方差、配对差值、符号计数/二项式尾和、卡方类别及期望值计算的检查点；未更换算法或 handler。 | `tests/test_fd_l6b_core_cancellation.py::test_real_time_series_stops_after_a_few_points[rolling_mean/ewma]`；`::test_real_matrix_stops_after_a_few_column_pairs[listwise/pairwise]`；`::test_real_hypothesis_stops_data_dependent_work[sign_test/chi_square_gof]` | 6 failed；虽然最终状态为 CANCELLED，两个时间序列仍各处理 100 点、两个矩阵仍各处理 100 列对；符号检验仍计算 102 个组合项，卡方仍处理 100 类别。 |
| 2 / L6b-4 | FIXED：分别注册输入单位、常数单位、参数单位及共享常数按钮的主题名；`ConstantsEditor.setToolTip()` 仅更新描述/tooltip，不重写名称。误差传递页两类单位编辑器也补上名称及 tooltip 翻译注册，防止中文模式保留英文描述。 | `tests/test_fd_l6b_accessibility.py::test_question_mark_help_buttons_have_bilingual_accessible_metadata_and_tab_focus[extrapolation/error/statistics/fitting/root_solving]` | 5 failed；期望“帮助：输入单位”，实际“常数帮助”。 |
| 3 / 测试强度 | FIXED：逐模式遍历全部 14 个“?”按钮，用明确字面量断言主题名与描述；中文→英文→中文反复切换；全部名称/描述非空且非“?”，焦点策略必须包含 `Qt.TabFocus`。共享常数描述按误差传递/自定义拟合模式保留其现有语义。 | 同上，5 个参数化用例；集合相等断言确保新增/遗漏问号按钮不能绕过覆盖。 | 同上；旧列表不等断言无法发现主题名被统一覆盖，新精确断言可复现。 |

取消测试全部通过 `create_core_session_service(cancellation_checker=...)` 调用真实统计算法；只包装逐点输出、列对分母、组合数和类别校验函数计数，保留原函数计算。处理 3 项后请求取消，断言 CANCELLED 且处理量介于 3 和 9，远少于 100。

### 验证

- 核心取消回归及既有时间序列/矩阵/假设检验：`QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 /Users/fanghao/miniconda3/bin/python -m pytest -q -p no:cacheprovider tests/test_fd_l6b_core_cancellation.py tests/test_datalab_core_statistics_time_series.py tests/test_datalab_core_statistics_matrix.py tests/test_datalab_core_statistics_hypothesis.py` → **58 passed**。
- 可访问性及常数编辑器：同环境 `-m pytest -q -p no:cacheprovider tests/test_fd_l6b_accessibility.py tests/test_constants_editor.py` → **40 passed**。初次完整断言另暴露测试预期需区分共享常数的现有模式描述，按源码语义修正明确预期后通过，没有修改该描述行为。
- 本轮全部 lane 测试：同环境 `-m pytest -q -p no:cacheprovider tests/test_fd_l6b_*.py` → **38 passed，22.70 秒**。
- 本轮修改的 Python 文件 `ruff check` → **All checks passed**；`git diff --check` → 通过。
- 已实际运行 `/private/var/folders/p6/mbyd_p7d1md2wcqhq2g07tw00000gn/T/opencode/datalab-debug/accept_lane.sh l6b`：覆盖 **147 个测试文件，2276 passed / 6 skipped / 15 failed，820.53 秒，pytest rc=1**；脚本内 ruff 全通过。脚本自身最终 exit=0，不能据此称验收通过；以其明确打印的 pytest rc=1 为准。沙箱还禁止脚本 `tee` 的 `/dev/fd/62` 重定向，因此默认 `accept-l6b.txt` 为空，以上汇总来自执行工具直接捕获的 stdout。
- 定向复跑：同环境 `-m pytest -q -p no:cacheprovider tests/test_fd_l6b_statistics_worker.py tests/test_latex_compile_e2e.py::test_statistics_latex_options_compile_with_all_discovered_local_engines tests/test_latex_option_matrix.py tests/test_update_controller.py --tb=short` → **112 passed / 13 failed，85.09 秒**。两项 worker 取消失败复跑均通过；其余失败稳定复现，不能按派发中唯一允许的 update 下载线程偶发失败例外豁免。
- 原始定向复跑明细：`/private/tmp/l6b-review-round1/accept-failures.txt`；更新测试复现：`/private/tmp/l6b-review-round1/update-repro.txt`；字体失败复现：`/private/tmp/l6b-review-round1/latex-repro.txt`（均为仓库外临时日志）。
- 独立 Python 审查及可访问性审查均 APPROVE，未报告需修复的问题。

### 验收失败与阻塞证据

- 首次验收的 `tests/test_fd_l6b_statistics_worker.py::test_statistics_workflow_stop_cancels_running_service[bootstrap_confidence_intervals]` 与 `[covariance_correlation]`：包含整个 worker 文件的串行定向复跑均通过，未修改测试或超时。
- 以下 6 个 `tests/test_update_controller.py` 用例稳定失败：`test_manual_update_available_runs_download_and_launch`、`test_download_update_payload_error_warns_and_resets_idle`、`test_download_oserror_warns_and_resets_idle`、`test_download_runtime_error_warns_and_resets_idle`、`test_launch_failures_warn_and_reset_idle`、`test_launch_false_resets_idle_without_exit_or_warning`。实际警告为 `[Errno 1] Operation not permitted: '/Users/fanghao/Library/Caches/DataLab/Updates/.update.lock'`。`shared/update_payload.py:251` 的 macOS 缓存路径固定依赖 `Path.home()`，`:405` 起在下载/注入的异常逻辑前获取锁；此位置在本会话可写根之外。未修改该无关模块、未改 HOME、未绕过锁或沙箱。
- 以下 6 个参数化用例稳定失败：`tests/test_latex_option_matrix.py::test_gui_generated_latex_options_compile[中文标题-{0,3,4}-{False,True}-root_solving]`。实际 XeLaTeX 错误为 `Package fontspec Error: The font "STHeiti" cannot be found`，命中本机 `/Users/fanghao/texmf/tex/latex/ctex/fontset/ctex-fontset-macold.def`。未安装字体或修改用户 TeX 配置。
- `tests/test_latex_compile_e2e.py::test_statistics_latex_options_compile_with_all_discovered_local_engines`：稳定在 `statistics-options-lualatex-False-0-English caption` 编译失败，返回无 PDF；捕获真实编译器输出确认 `luaotfload-init.lua:301: system : no writeable cache path, quiting`。诊断仅包装错误摘要函数保存原始输出，没有替换编译器或改动源码，日志为 `/private/tmp/l6b-review-round1/lualatex-output.txt`。与 STHeiti 缺失是不同的环境阻塞。
- 因上述 13 项失败，本轮 **未达到派发要求的完整验收 0 failed**；保留失败记录，不加 skip/xfail、不弱化断言、不为取得全绿修改无关模块。

### 已有测试改动

- `tests/test_fd_l6b_accessibility.py::test_question_mark_help_buttons_have_bilingual_accessible_metadata_and_tab_focus`：按本轮要求将弱的名称列表比较和排除 NoFocus，替换为逐模式/逐按钮/逐语言的精确名称、描述及 TabFocus 断言；未削弱、删除或 skip 任何断言。

### 越界修改

- `datalab_core/statistics_time_series.py` — 本轮明确授权：主循环缺少检查点，worker 取消无法中断真实算法；仅添加取消导入及两个逐点检查点。
- `datalab_core/statistics_matrix.py` — 本轮明确授权：成对计算及对称性遍历按列/列对检查取消。
- `datalab_core/statistics_hypothesis.py` — 本轮明确要求检查并补齐数据规模相关循环；局部可取消迭代器复用于高精度列表/生成器运算，避免更改数值公式。
- `app_desktop/constants_editor.py` — 与本轮审查第 2 项直接相关，删除 tooltip 重写 accessibleName 的分支；这是上一轮已涉及的越界文件。

### 本轮改动文件

- `datalab_core/statistics_time_series.py`
- `datalab_core/statistics_matrix.py`
- `datalab_core/statistics_hypothesis.py`
- `app_desktop/views/helpers.py`
- `app_desktop/views/error.py`
- `app_desktop/panels.py`
- `app_desktop/constants_editor.py`
- `tests/test_fd_l6b_core_cancellation.py`（新增）
- `tests/test_fd_l6b_accessibility.py`
- `docs/superpowers/plans/2026-10-11-full-debug/reports/l6b.md`

### 风险与边界

- 保持协作式取消：检查点在点/列对/元素之间，不抢占一次单独的 mpmath 运算或单个滚动窗口/列对内部的整次计算。
- 未安装依赖、未修改共享精度包或 Web 前端、未提交、未切分支、未 stash/reset/clean。
