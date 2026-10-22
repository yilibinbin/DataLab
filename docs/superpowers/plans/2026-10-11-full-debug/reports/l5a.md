# L5a 报告
状态：DONE_WITH_CONCERNS

## 条目
| ID | 结果 | 根因（1–2 句） | 修复摘要 | 新测试（文件::名称） | RED 失败摘要 |
|---|---|---|---|---|---|
| L5a-1 | FIXED | Web 页面缺少共享 UI 规格脚本加载。 | 已由既有 lane 改动加载 `ui_specs.js` 并验证方法切换、Levin 字段和失败提示。 | `tests/test_fd_l5a_ui_specs_loading.py` | 既有测试先验证脚本缺失/行为失败，现通过。 |
| L5a-2 | FIXED | Web 与桌面幂律默认值漂移。 | 已由既有 lane 改为从共享规格派生。 | `tests/test_fd_l5a_power_law_defaults.py` | 既有契约测试先失败，现通过。 |
| L5a-3 | FIXED | CSV 统一从显示文本重建，默认经过格式化。 | `number_format.js` 增加原始/按显示 CSV 构建函数；外推、误差、统计页面增加明确的按显示格式导出按钮，统计默认优先服务器 CSV。 | `tests/test_fd_l5a_csv_help_modal.py::test_number_format_exports_raw_and_displayed_csv`, `::test_csv_pages_expose_raw_and_displayed_export_buttons` | 函数不存在、按钮不存在；现通过。 |
| L5a-4 | FIXED | 求根不确定常数、样本数和种子未传入 Web 逻辑。 | 已由既有 lane 接入核心解析与传递。 | `tests/test_fd_l5a_root_constants.py` | 既有测试先失败，现通过。 |
| L5a-5 | FIXED | 英文字典缺少结果表头键。 | 已由既有 lane 补齐键闭包。 | `tests/test_fd_l5a_i18n_closure.py` | 既有键闭包测试先失败，现通过。 |
| L5a-6 | FIXED | 页脚和 i18n 硬编码 `1.0`。 | Flask context processor 注入 `current_version()`；i18n 仅保留双语前缀。 | `tests/test_fd_l5a_footer_version.py` | 页脚版本来源测试先失败，现通过。 |
| L5a-7 | FIXED | 双语文本按所有分隔符切分。 | 已改为只切分第一个 `" / "`。 | `tests/test_fd_l5a_dual_text.py` | 英文包含第二个分隔符时先被截断，现通过。 |
| L5a-8 | FIXED | Web API 内复制了占位符递归替换逻辑。 | `formula_help.substitute_help_placeholders` 成为共享入口，API 改为调用它。 | `tests/test_fd_l5a_csv_help_modal.py::test_help_endpoint_uses_shared_formula_help_placeholder_substitution` | 共享入口不存在且 API 未调用，现通过。 |
| L5a-9 | FIXED | 帮助弹窗没有 dialog 语义、Escape、焦点移入/还原和 Tab 边界。 | 增加 `role=dialog`、`aria-modal`、标题关联、Escape 关闭、焦点保存/恢复和 Tab 循环。 | `tests/test_fd_l5a_csv_help_modal.py::test_help_modal_has_dialog_focus_and_escape_contract` | 静态契约先失败，现通过。 |

## 提交
- 未提交，由协调者提交。
- L5a-3：`app_web/static/js/number_format.js`、`app_web/templates/index.html`、`app_web/templates/error.html`、`app_web/templates/stats.html`、`app_web/static/js/i18n.js`、`tests/test_fd_l5a_csv_help_modal.py`
- L5a-6：`app_web/server.py`、`app_web/static/js/i18n.js`、`app_web/templates/base.html`、`tests/test_fd_l5a_footer_version.py`
- L5a-8：`formula_help.py`、`app_web/blueprints/api.py`、`tests/test_fd_l5a_csv_help_modal.py`
- L5a-9：`app_web/static/ui_specs.js`、`tests/test_fd_l5a_csv_help_modal.py`

## 验证
- `PYTHON... pytest -q -p no:cacheprovider tests/test_fd_l5a_*.py` → 54 passed。
- `pytest -q -p no:cacheprovider -n 2 tests/test_web_api_smoke.py tests/test_help_specs_single_source.py tests/test_app_web_route_inventory.py` → 10 passed。
- `ruff check app_web/server.py app_web/blueprints/api.py formula_help.py` → passed。
- `node --check app_web/static/js/number_format.js app_web/static/js/i18n.js app_web/static/ui_specs.js` → passed。
- `git diff --check` → passed；`git status --short` 仅包含本 lane 文件改动及本报告/测试。

## 已有测试改动
- 无。

## 越界修改
- 无。

## 风险与遗留
- 外推与误差页面当前表格 `data-raw` 沿用后端提供的行值；新增 CSV 构建器会避免浏览器再次量化，但若后端行值本身已格式化，协调者合并时应结合后端原始 CSV/结果对象做最终全精度验收。
- 未运行全量测试；协调者合并后按公共规则执行。
