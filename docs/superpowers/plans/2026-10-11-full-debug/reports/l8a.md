# L8a 报告
状态：DONE_WITH_CONCERNS

## 条目
| ID | 结果 | 根因（1–2 句） | 修复摘要 | 新测试（文件::名称） | RED 失败摘要 |
|---|---|---|---|---|---|
| L8a-1 | FIXED | 桌面端五个高级统计工作流各自内联解析表格和构造请求，Web 无法复用，默认值与边界也没有共享来源。 | 新增 UI 无关的表格解析、五类 frozen options、请求 builder 和多列结果合并；桌面统计视图/mixin 改为调用共享实现，保留原输入语义。 | `tests/test_fd_l8a_requests.py::test_bootstrap_request_matches_desktop_inline_inputs`；`::test_matrix_request_matches_desktop_inline_inputs`；`::test_grouped_request_matches_desktop_inline_inputs`；`::test_hypothesis_request_matches_desktop_inline_inputs`；`::test_time_series_requests_match_desktop_inline_inputs`；`::test_shared_statistics_specs_expose_desktop_defaults_and_bounds` | 迁移前等价性测试无法从共享模块构造请求并与桌面内联输入比较；补齐共享规格、解析器和 builder 后通过。 |
| L8a-2 | FIXED | `/stats` 原先只处理标准统计，缺少五个高级工作流的字段、派发、快照和导出路径。 | 增加高级 Web 逻辑、工作流选择器、结果 partial、双语错误、原始精度 CSV/按显示 CSV、LaTeX/PDF/可选图；请求在 mpmath 锁前执行精度与 Bootstrap 工作量检查，并显式使用串行并行模式。 | `tests/test_fd_l8a_web.py::test_stats_get_keeps_advanced_logic_lazy`；`::test_advanced_stats_workflows_render_result_and_latex`；`::test_stats_advanced_hypothesis_chi_square_and_ewma`；`::test_stats_bootstrap_rejects_work_budget_with_bilingual_error` | 初始 Web 测试在高级工作流选择器/结果区块/派发尚未实现时失败；修复后当前 lane 测试 14 passed，相关 Web、i18n、a11y、桌面与核心统计测试均通过。 |
| L8a-3 | FIXED | Web 统计文档仍把高级工作流描述为桌面专属，未说明 Web 字段、导出和资源上限。 | 更新中英文统计文档，覆盖五个工作流、无 JS 行为、原始/显示格式导出、LaTeX/PDF 以及 Web 精度和工作量上限。 | 文档内容核对（无独立自动化测试） | 不适用：文档条目以内容核对验收。 |

## 提交
- 未提交，按用户要求将改动留在工作区，由协调者验收后提交。
- L8a-1：`datalab_core/statistics_table_input.py`、`datalab_core/statistics_workflow_requests.py`、`shared/statistics_workflow_specs.py`、`app_desktop/views/statistics.py`、`app_desktop/window_statistics_mixin.py`、`tests/test_fd_l8a_requests.py`
- L8a-2：`app_web/logic/statistics_advanced.py`、`app_web/templates/stats.html`、`app_web/templates/partials/stats_results.html`、`app_web/blueprints/pages.py`、`app_web/static/js/i18n.js`、`tests/test_fd_l8a_web.py`
- L8a-3：`docs/web/statistics.zh.md`、`docs/web/statistics.en.md`

## 验证
- `$PY -m pytest -q -p no:cacheprovider tests/test_fd_l8a_*.py` → **14 passed**。
- L8a 请求、Web、桌面统计相关测试 → **58 passed**。
- i18n/a11y/请求相关测试 → **67 passed**。
- 核心统计及示例 workspace 相关测试 → **207 passed**。
- Web baseline 相关测试 → **170 passed**。
- `$PY -m ruff check`（全部改动 Python 文件）→ **All checks passed**。
- `$PY -m mypy shared fitting extrapolation_methods datalab_latex` → **Success: no issues found in 95 source files**。
- `node --check app_web/static/js/i18n.js` → **通过**。
- `git diff --check` → **通过**。
- `/private/var/folders/p6/mbyd_p7d1md2wcqhq2g07tw00000gn/T/opencode/datalab-debug/accept_lane.sh l8a` → **1669 passed / 7 failed**；ruff、mypy、node 均通过。

## 已有测试改动
- 无。

## 越界修改
- 无。

## 风险与遗留
- 验收脚本的 7 个失败均为既有 LaTeX CJK/XeTeX 环境问题：`STHeiti` 字体缺失，涉及 `tests/test_latex_compile_e2e.py::test_statistics_latex_options_compile_with_all_discovered_local_engines` 及 `tests/test_latex_option_matrix.py` 中 6 个 `root_solving` 中文标题组合；未修改这些测试、字体配置或其他 lane 文件。
- 验收脚本在当前 sandbox 还输出 `/dev/fd/62: Operation not permitted`，但仍完成测试与静态检查；报告采用 pytest 实际摘要，不把脚本末尾状态码当作测试通过依据。
