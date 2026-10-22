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
