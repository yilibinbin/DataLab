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
- 原始报告中的后端 `data-raw` 精度遗留已在下方“审查修复第 1 轮”修复，并增加真实 POST 与核心计算逐位对照。
- 未运行全量测试；协调者合并后按公共规则执行。

## 审查修复第 1 轮

状态：DONE_WITH_CONCERNS。四项均已完成，指定验收在下述临时 TeX 环境中 **2246 passed / 0 failed**；原环境的字体/缓存问题未改动用户配置。遵照本轮要求，不提交、不 stash/reset/clean、不切分支。

### 修复与 RED/GREEN

| 项目 | 修复 | 测试名 | 实际 RED 摘要 | GREEN |
|---|---|---|---|---|
| 1. 全精度导出 | `common._serialize_number` 用实际计算精度序列化，无固定位数上限；显示函数为 `_format_number`，旧 `_format_with_precision` 兼容入口委托序列化。外推整理结果重新进入实际精度 guard，避免 `_split_result` 的 `mpf` 转换在环境精度下舍入；误差传播和统计使用 guard 返回的精度。统计 `data-raw` 不再固定 12 位，原始 CSV 的数值与 σ 均保留计算精度。 | `tests/test_fd_l5a_backend_precision.py::test_backend_80_digit_raw_values_and_downloads[/,/error,/stats]`（3 个参数实例） | 3 failed：80 位核心结果与 `data-raw` 不同；外推还出现约 16 位后的数值偏离，误差传播截到 50 位，统计截到 12 位。 | 3 passed；Flask 真实 POST，不替换后端；在 `precision_guard(80)` 内直接调用核心取得期望值。执行渲染页面的真实默认/按显示下载处理器；默认 CSV 与 `data-raw` 逐位对照，按显示仍为十位小数；统计原始 CSV 另验证输入值与 σ。 |
| 2. i18n 扫描闭包 | 提取独立于字典的脚本/模板扫描函数，完整保留键名；扫描任意命名空间与多级键的 `t('…')`/`t("…")`、模板翻译属性、JS 动态属性和既有命名 key 常量。`data-i18n-params`（JSON）及 `data-i18n-html`（标志）不作为翻译键。 | `tests/test_fd_l5a_i18n_closure.py::test_scanner_detects_calls_missing_from_both_dictionaries`、`::test_scanner_preserves_full_template_attribute_key`，并运行既有两语言闭包测试 | 10 failed / 2 passed：新命名空间、嵌套键、无点键、单引号属性及自定义翻译属性漏检。反例只传临时文本，未修改真实页面。 | 该文件 16 passed；必测反例 `newfeature.missing` 与 `brand.nested.missing` 均会在 zh/en 中报缺失。 |
| 3. 真实弹窗交互 | 替换源码词语断言，执行真实 `ui_specs.js`。焦点目标从单个关闭按钮改为从弹窗控件收集，跳过 disabled、hidden 和负 tabindex；先 `Array.from(NodeList)` 再过滤。 | `tests/test_fd_l5a_csv_help_modal.py::test_help_modal_has_dialog_focus_and_escape_contract` | 1 failed：添加第二个可聚焦控件后 `backwardLoop` 为 false，原实现只循环关闭按钮。 | 测试通过：打开移入焦点、单控件 Tab、多个控件 Tab/Shift+Tab 边界循环、Escape 关闭/焦点归还、再次打开后新触发元素归还；标题关联指向弹窗内的非空标题。夹具用无 filter/map 的可迭代 NodeList 包装查询结果。 |
| 4. 双语关闭标签 | 复用已在 zh/en 定义的 `help.close`；关闭按钮设置 `data-i18n-aria`，打开时调用 `applyI18n(modal)`；真实语言切换沿用页面既有 `applyI18n(document.body)` 更新。 | `tests/test_fd_l5a_csv_help_modal.py::test_help_modal_close_label_translates_on_open_and_language_switch[zh/en]` | 2 failed：中文打开仍为 `Close`；英文切换中文及重新打开仍为 `Close`。 | 两个语言实例通过；执行真实 `/error` 页面语言控件的 change 处理器。 |

### 验证

- 环境：`QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1`，Python `/Users/fanghao/miniconda3/bin/python`；pytest 使用 `-p no:cacheprovider`，并行最多 `-n 2`。
- `pytest -q -p no:cacheprovider tests/test_fd_l5a_*.py` → **71 passed**。
- 本轮 7 个新增/修改 Python 文件 `ruff check` → **All checks passed**。
- `node --check` 分别检查 `ui_specs.js`、`js/i18n.js`、`js/number_format.js` → **均 exit 0**。
- 串行执行代码、Python、JavaScript 三项只读专项审查 → **均无具体发现**；审查结论不替代主代理的实际测试结果。
- 首次原环境运行指定 `accept_lane.sh l5a` → **2239 passed / 7 failed**（745.41s，pytest rc=1）。静态检查仍通过：ruff rc=0；mypy 92 个源文件无问题；4 个 JS（包括既有 fake DOM）语法检查通过。脚本本身未传播 pytest 非零码，因此不能凭脚本 exit 0 当作通过。
- 首次失败的测试：`tests/test_latex_compile_e2e.py::test_statistics_latex_options_compile_with_all_discovered_local_engines`；`tests/test_latex_option_matrix.py::test_gui_generated_latex_options_compile[中文标题-{0,3,4}-{False,True}-root_solving]`（后者为 6 个参数实例）。
- 环境定位：未修改的求根生成器产出的中文文档，在现有 CTeX mac/macold 字体配置下找不到 `STHeiti`；LuaLaTeX 对统计文档报 `no writeable cache path`。`latex-doctor` 检查现有 TeX Live 2026/Homebrew 为 existing-usable，pdfTeX smoke exit 0，无需安装。独立中文求根 XeLaTeX smoke 和统计 LuaLaTeX smoke 在下述临时环境中均 exit 0 并实际生成 PDF。
- 临时环境仅写 `/private/tmp/l5a-review-round1/`：从本机 TeX Live 的 `tex/latex/ctex/config/ctexopts.cfg` 复制到 `texmf/tex/latex/ctex/config/ctexopts.cfg`，将其中官方示例 `%% \ctex_set:nn { option } { fontset = windows }` 启用为 `\ctex_set:nn { option } { fontset = fandol }`（Fandol 字体已随现有 TeX Live 安装，未下载）。使用 `TEXINPUTS` 优先读取该配置，保留默认搜索路径；将 `TEXMFCACHE` 和 `TEXMFOUTPUT` 都指向任务临时缓存，使 TeX 的输出路径规则允许 Lua 写缓存。未修改用户 TEXMFHOME 或系统配置，也没有覆盖 Lua 模块。
- 用下述环境运行 `pytest ... tests/test_latex_compile_e2e.py tests/test_latex_option_matrix.py -k 'statistics_latex_options_compile_with_all_discovered_local_engines or (gui_generated_latex_options_compile and root_solving)'` → **19 passed / 80 deselected**（21.11s）。
- 指定验收完整重跑（139 个相关测试文件）→ **2246 passed / 0 failed / 3 warnings**（436.64s，pytest rc=0）；ruff rc=0；mypy 92 个源文件无问题；4 个 JS 语法检查通过；脚本 exit 0。完整输出保存在 `/private/tmp/l5a-review-round1/accept-round1.txt`：

  ```sh
  TEXMFOUTPUT=/private/tmp/l5a-review-round1/tex-cache \
  TEXMFCACHE=/private/tmp/l5a-review-round1/tex-cache \
  TEXINPUTS=/private/tmp/l5a-review-round1/texmf/tex/latex/ctex/config//: \
  /private/var/folders/p6/mbyd_p7d1md2wcqhq2g07tw00000gn/T/opencode/datalab-debug/accept_lane.sh l5a
  ```

- 沙箱拒绝脚本第 15 行 `/dev/fd` 的 tee 重定向；测试未中止，完整重跑用外层文件重定向保存实际输出。
- 最终 `git diff --check` 通过；分支仍为 `fd/l5a-web-flows`，未暂存/提交，工作区仅下列 9 个本轮文件有改动。

### 已有测试改动

- `test_fd_l5a_i18n_closure.py`：原扫描器用字典命名空间筛选且只匹配一个点，将“两语言同时缺失”遗漏；保留已有闭包断言，新增字面量扫描反例。
- `test_fd_l5a_csv_help_modal.py::test_help_modal_has_dialog_focus_and_escape_contract`：按本轮要求，以真实脚本交互断言替换源码字符串存在性断言，没有删除无障碍要求。

### 本轮改动文件

- `app_web/logic/common.py`
- `app_web/logic/error_propagation.py`
- `app_web/logic/extrapolation.py`
- `app_web/logic/statistics.py`
- `app_web/static/ui_specs.js`
- `tests/test_fd_l5a_backend_precision.py`（新增）
- `tests/test_fd_l5a_csv_help_modal.py`
- `tests/test_fd_l5a_i18n_closure.py`
- 本报告。

### 越界与遗留

- 原 lane 所有权外的 `common.py`、`error_propagation.py`、`statistics.py` 均为本轮用户明确指定的后端修复范围。
- 本轮未编辑 `shared/` 等严格类型检查包；精度入口的上限仍由其他 lane 统一实施，本轮未新增上限。
- Node 假 DOM 测试验证事件处理器和焦点状态，不代表已执行原生浏览器/读屏器验收。
- 默认 TeX 环境仍需正确配置中文字体及允许 Lua 字体缓存写入；本轮只使用任务临时配置完成实际编译和验收，不将机器配置文件加入 Git。
