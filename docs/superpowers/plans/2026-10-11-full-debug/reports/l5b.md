# L5b 报告
状态：DONE_WITH_CONCERNS

## 条目
| ID | 结果 | 根因（1–2 句） | 修复摘要 | 新测试（文件::名称） | RED 失败摘要 |
|---|---|---|---|---|---|
| L5b-1 | FIXED | spreadsheet 覆盖了 Tab 且只支持单向单元格移动；对话框缺少语义、Escape 处理和 opener 恢复。 | 添加 dialog ARIA、双语控件名称、焦点循环与单一网格 Tab stop；方向键/Enter 移动单元格，Escape/关闭操作还原 opener。 | `tests/test_fd_l5b_spreadsheet_js.py::test_tab_cycles_forward_through_every_dialog_control` 等 L5b-1 用例 | 初次运行确认 `nextFocusIndex`/`cellNavigationTarget` 不存在，对话框属性缺失；行为测试通过修复后全部通过。 |
| L5b-2 | FIXED | 粘贴在无大小、行列或单元格限制下直接解析并重绘；单行偏移粘贴也可能扩展超限列数。 | 增加 1,000,000 字符、10,000 行、50 列、100,000 单元格限制；解析前拒绝并显示双语 alert，限制文本视图加载。 | `tests/test_fd_l5b_spreadsheet_js.py::test_check_paste_limits_boundaries` 等 L5b-2 用例 | 初次运行确认限额纯函数不存在；大小、行列、单元格边界及拒绝后数据不变等测试通过修复后全部通过。 |
| L5b-3 | FIXED | 清空按钮直接改写表格，没有确认步骤。 | 清空非空数据前通过双语 `window.confirm` 确认；拒绝时保持数据、焦点及对话框状态。 | `tests/test_fd_l5b_spreadsheet_js.py::test_clear_keeps_the_data_when_confirmation_is_declined` | 初次运行因清空行为缺少确认而失败；拒绝/接受/空表不提示三项测试通过修复后全部通过。 |

L5b-4、L5b-5、L5b-6、L5b-7 按续做简报视为已完成，本次未重做。

## 提交
- 未提交，由协调者提交。
- L5b-1：`app_web/static/js/spreadsheet.js`、`app_web/static/js/i18n.js`、`tests/test_fd_l5b_spreadsheet_js.py`
- L5b-2：`app_web/static/js/spreadsheet.js`、`app_web/static/js/i18n.js`、`tests/test_fd_l5b_spreadsheet_js.py`
- L5b-3：`app_web/static/js/spreadsheet.js`、`app_web/static/js/i18n.js`、`tests/test_fd_l5b_spreadsheet_js.py`
- 报告：`docs/superpowers/plans/2026-10-11-full-debug/reports/l5b.md`

## 验证
- `PYTHONPATH` 按仓库约定从 worktree 根目录；`QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 /Users/fanghao/miniconda3/bin/python -m pytest -q -p no:cacheprovider tests/test_fd_l5b_spreadsheet_js.py` → 66 passed。
- `rg -l 'DataLabSpreadsheet|spreadsheet\.js|spreadsheet' tests/*.py` → 只命中 lane 新测试文件；该文件已由上项执行。
- `/opt/homebrew/bin/node --check app_web/static/js/spreadsheet.js && /opt/homebrew/bin/node --check app_web/static/js/i18n.js` → 通过。
- `git diff --check` → 通过。
- `ruff check` 曾误用于 JS 文件，按 Python 语法解析并报错；JavaScript 语法由 `node --check` 覆盖，未运行 Python 文件 ruff（无 Python 产品代码修改）。
- `git status --short` → 仅包含本 lane 所有权范围内的 `spreadsheet.js`、`i18n.js`、lane 测试及本报告。

## 已有测试改动
- `tests/test_fd_l5b_spreadsheet_js.py` — 续做简报提供的未跟踪测试半成品；保留并补正 fake DOM 对现有 close 按钮实体及 textarea `rows` 属性的表达，并修正测试调用已切换后的 i18n 键与实际输入列数。首次 RED 运行发现原 harness 将 `innerHTML='&times;'` 报为测试设施错误，修正后缺陷测试按预期失败。

## 越界修改
- 无。

## 风险与遗留
- 伪 DOM 下的键盘/焦点行为测试通过；本环境没有浏览器自动化工具，未进行真实浏览器读屏器验收。
- 未运行全量测试，按公共规则由协调者集成后执行。
