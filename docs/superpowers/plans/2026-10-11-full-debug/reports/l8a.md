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

## 审查修复第 1 轮

状态：**DONE_WITH_CONCERNS**（8 项 Important 与 3 项 Minor 已修复；最终除已知环境项外 0 failed。保留 TDD 时序证据缺口及一次未复现的桌面线程测试失败记录；未提交、未推送）。

### 修复与回归证据

| 项目 | 根因 | RED 证据 | 修复 | GREEN 证据 |
|---|---|---|---|---|
| 1 精度 | Web 锁只串行化；请求重建和 raw CSV 在环境精度解析。时间序列 helper 也在解析后重建 mpf。 | `test_precision_covers_request_snapshot_and_csv` 在 HEAD 副本中输入变成 `1.123456789012345691...`；旧 oracle 精度用例显示 σ 变成 `0.10000000000000000555...`。 | 锁内 precision_guard 覆盖解析、builder、计算、快照及导出；共享时间序列 token helper 自身也保护请求精度；σ 期望改为十进制 `0.1/0.2/0.3`。 | 长尾请求、结果 CSV、原始 CSV 逐位比较；冻结 oracle 全字段比较。 |
| 2 Bootstrap 预检 | 0 预算与 `or 2000` 执行值不一致；共享上限没有锁前检查。 | HEAD 副本中 0 请求未返回至少 100 错误；锁前禁止进入计算的边界测试覆盖 -1/0/99/100001。 | 共享解析函数只有缺省/空输入使用默认；先验证 100..100000，再 Web 样本数与工作量；canonical count 传入 builder。直接调用高级入口同样锁前校验。 | 下界/上界/预算拒绝、固定种子、工作量与请求值检查。 |
| 3 多列合并 | Web 丢失 value_columns 与 diagnostics；桌面内联合并未共享。 | 多列时间序列报 `column count must match value_columns`；metadata 用例先捕获重复 diagnostics。 | 新 `statistics_workflow_results.py` 统一 columns、value_columns、σ、uncertainty assumptions、diagnostics 合并；桌面和 Web 均调用，保留桌面去重和空结果检查。 | 多列时间序列和 Bootstrap、metadata、桌面既有统计测试。 |
| 4 结果结构 | diagnostics 非空时覆盖真实结果；矩阵式 fallback 丢失分组标识。 | `[1,2,3]` 的 2.0 缺失；X/Y mean 标签不可辨认；新增诊断分离测试先失败。 | 高级表格按核心输出的各工作流列结构展示完整行；group/column/metric/row/time/value/uncertainty/status 保留；诊断独立区块。 | 六组工作流逐字段比较核心输出与解析 CSV；渲染 HTML 校验 X=2、Y=8；诊断分离。 |
| 5 异常 | 高级分支不区分异常类型，原样 flash。 | 注入 RuntimeError 的 INTERNAL_SENTINEL 和内部路径进入响应；超长 ValueError 未截断。 | 仅允许 ValueError 且具有双语分隔及两侧非空消息，截断 500 字符并由 Jinja 转义；其余使用 `_error_key_for_exception` i18n 键并 logger.exception。 | 允许/隐藏两类、RuntimeError 即便双语也隐藏、HTML 转义、500 字符及异常日志断言。 |
| 6 显隐 | weighted 枚举陈旧；trim 与 workflow/target 不联动；只遍历首个 card。 | Node 执行真实页面脚本显示 weighted hidden、bootstrap trim hidden；复核另捕获 grouped value columns hidden。 | weighted_sigma 与兼容别名统一；全表单仅对工作流控件更新，workflow/mode/target 联动；无 JS 时所有工作流字段可见。 | 实际 JS 事件与 DOM 状态断言；复核发现的分组数值列已补 RED 后修复。 |
| 7 回填 | select/adjust 未从 POST 恢复。 | HEAD 副本连续两次提交 EWMA 请求由 span/adjust=True 变成 alpha/adjust=False。 | alignment、denominator、EWMA 类型、adjust、missing policy 全部回填。 | DOM 读取后第二次 POST，与第一次完整 request.inputs 相等。 |
| 8 旧 oracle | 手写期望冒充迁移等价性，第二列只比较单字段。 | 冻结旧源码 oracle 的环境精度用例先 1 failed / 110 passed。 | `frozen_l8a_statistics_requests.py` 从 dccdf44 抽出原函数，保留 helper/分支/ID、移除 Qt；新增 111 项逐字段比较全部 requests/options/IDs。 | oracle 与结构测试联合 117 passed；含多列、空/文本单元格、σ/时间/分组与选项组合。 |
| Minor 双语 | 共享 builder/列校验错误单语。 | 分组缺列、矩阵单列与空/重复/不存在列的双语匹配失败。 | UI 无关共享列校验和各 builder 使用 `_dual_msg`。 | 分组、矩阵、共享列校验回归。 |
| Minor 共用输出 | 高级分支绕过图与格式控件。 | HTML DOM 缺少 stats-fmt-digits（旧测试只搜脚本字符串未能检出）。 | 两类结果共用头部精度、格式控件、plots、LaTeX/PDF 区块，仅结果表分支不同。 | DOM 控件及 img src 断言；i18n/a11y 回归。 |
| Minor 规格 | 桌面 confidence/alpha 和 Web 默认值硬编码，服务端遗漏 fitted/window 上限。 | fitted=101 到达禁止进入的计算边界。 | 桌面视图、options、Web 引用共享默认常量；bootstrap、alpha、fitted、window/min_periods 使用共享界限。 | 锁前 fitted/window/min_periods 边界及桌面默认值测试。 |

### RED 证据说明

- 中断前最初测试草稿有两个测试自身错误（错误访问 mp.dps、漏写 client fixture 参数），不能视为精度/预算 RED；另有格式控件测试仅查字符串，不能证明 DOM 控件存在。
- 为弥补这些证据缺口，将 `git archive HEAD` 解包到 `/private/tmp/datalab-l8a-review1/baseline`（没有 checkout/reset/stash，不改工作区），复制最终行为测试运行：**13 failed / 23 deselected**，均命中本轮真实缺陷；这是补做的旧源码验证，不声称发生在最早代码修改之前。
- 新增行为测试初跑 **8 failed / 12 passed**；metadata/列名校验初跑 **4 failed**；诊断独立展示初跑 **1 failed / 1 passed**；复核发现的显隐回归初跑 **1 failed**。
- 证据日志：`/private/tmp/datalab-l8a-review1/{baseline-red,behavior-red,metadata-red,diagnostics-red,reviewer-red}.log`；旧 oracle RED：`/private/tmp/l8a_oracle_red.log`。

### 验证

- 本轮行为与原 L8a 请求/Web 测试阶段运行：48 passed。
- L8a、i18n closure、rendered a11y、file-size ratchet、desktop statistics 联合阶段运行：259 passed。
- mypy：Success: no issues found in 97 source files。
- 复核显隐修复后的行为测试：`$PY -m pytest -q -p no:cacheprovider --timeout=300 tests/test_fd_l8a_review_behavior.py` → **27 passed**；独立只读复核 **APPROVE**，无未解决确定问题。
- `node --check`：GET/POST 渲染出的 **6 段内联脚本**及 `app_web/static/js/i18n.js` 全部通过；日志 `/private/tmp/datalab-l8a-review1/node-final.log`。
- 最终验收首次复跑：**1832 passed / 8 failed**；除已知 7 项 LaTeX 外，桌面 Bootstrap worker 测试额外失败。由于验收脚本截断完整 traceback，不能确定原因；单独复跑整个 `tests/test_fd_l6b_statistics_worker.py` → **11 passed in 18.99s**（`worker-investigation.log`）。未改测试、代码或超时阈值；随后按同样 2 workers 加 XML 诊断重跑验收，桌面线程测试全部通过。这次偶发失败原因仍未确定，不将其归入已知 LaTeX 环境项。
- 最终命令：`QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 ACCEPT_WORKERS=2 PYTEST_ADDOPTS="--timeout=300 --junitxml=/private/tmp/datalab-l8a-review1/accept-diagnostic.xml" /private/var/folders/p6/mbyd_p7d1md2wcqhq2g07tw00000gn/T/opencode/datalab-debug/accept_lane.sh l8a` → **1833 passed / 7 failed in 219.62s**；101 个测试文件，其中 **L8a 161 项全部通过**。完整摘要 `/private/tmp/datalab-l8a-review1/accept-diagnostic.log`，XML 保留完整失败详情。
- 最终静态检查：ruff **All checks passed**；mypy **Success: no issues found in 97 source files**；JS 检查及 `git diff --check` 通过。
- 7 个失败均在用户列明环境项范围：`tests/test_latex_compile_e2e.py::test_statistics_latex_options_compile_with_all_discovered_local_engines`，本次直接错误为 xelatex `I can't write on file document.pdf`，不据此声称重新证明 RLIMIT 根因；`tests/test_latex_option_matrix.py::test_gui_generated_latex_options_compile` 的 `中文标题 × group_size(0,3,4) × use_dcolumn(False,True) × root_solving` 六组合均报 `STHeiti cannot be found`。未改这些测试或 LaTeX 安全设置。
- 验收脚本仍输出 `/dev/fd/62: Operation not permitted`，并继续完成 pytest/ruff/mypy/node；采用 pytest 实际摘要及 XML 核对，明确 **pytest rc=1**，不把脚本最终 exit 0 当成全绿。

### 已有测试改动

- `tests/test_fd_l8a_requests.py::test_time_series_requests_preserve_decimal_sigmas`（原名 `test_time_series_requests_match_desktop_inline_inputs`）：把低精度污染的 σ 长尾改为 `0.1/0.2/0.3`；所有原手写字典用例改名为结构检查，真实迁移等价性由新冻结 oracle 提供，未删除/削弱断言。

### 范围与状态

- `common.py` 的中途改动已全部撤回；最终解析/预检在本 lane 新模块中。未改 LaTeX 测试、安全配置或 ratchet 基线。
- 仅委派了冻结 oracle 的明确测试文件所有权，以及只读代码复核；主代理进行集成与最终验收。
- 所有改动留在工作区，无 commit/push/分支操作。

### 本轮改动文件

- 桌面：`app_desktop/views/statistics.py`、`app_desktop/window_statistics_mixin.py`。
- Web：`app_web/blueprints/pages.py`、`app_web/logic/statistics_advanced.py`、新增 `app_web/logic/statistics_advanced_limits.py`、`app_web/static/js/i18n.js`、`app_web/templates/stats.html`、`app_web/templates/partials/stats_results.html`。
- 共享：`datalab_core/statistics_table_input.py`、`datalab_core/statistics_workflow_requests.py`、新增 `datalab_core/statistics_workflow_results.py`、`shared/statistics_workflow_specs.py`。
- 测试：`tests/test_fd_l8a_requests.py`、新增 `tests/frozen_l8a_statistics_requests.py`、`tests/test_fd_l8a_oracle.py`、`tests/test_fd_l8a_review1.py`、`tests/test_fd_l8a_review_behavior.py`。
- 报告：`docs/superpowers/plans/2026-10-11-full-debug/reports/l8a.md`。

## 审查修复第 2 轮

状态：**DONE_WITH_CONCERNS**（五项修复完成；最终除用户列明的 LaTeX 环境项外 0 failed；无提交、推送或分支操作）。

### 修复与 TDD 证据

| 项目 | 根因 | RED | 修复 | GREEN |
|---|---|---|---|---|
| 1 异常筛选 | 第一轮只检查分隔符和非空两段，英文内部消息可伪装成双语；标准路径直接显示预算异常且其他异常不记录堆栈。 | 真实 `/stats` 注入 `ValueError("INTERNAL_SENTINEL / private service detail")` 泄露；标准 `ComputeBudgetError` 同样泄露，其他异常缺日志。 | `app_web/logic/common.py::is_user_facing_value_error` 供后续页面复用：仅 ValueError（含预算子类），按第一个 ` / ` 分割、左段含 CJK、两段非空。统计全部路径共用；显示最多 500 字符，由 Jinja 转义，其余通用 i18n 键并 `_logger.exception`。 | `test_route_hides_internal_errors` 覆盖标准/高级 × ValueError 两种哨兵形状/RuntimeError/ComputeBudgetError；真实缺列、标准精度预算和 Bootstrap 预算仍显示。第一轮转义/截断测试保留通过。 |
| 2 EWMA 空数值 | 桌面和 Web 将 span 空值统一变成 alpha 默认值 `0.5`；Web 空白字符串也没有回退；共享 builder 的省略值仍固定为 `0.5`。 | span 核心报 `span must be greater than or equal to 1`；空白值报必须提供 alpha/span；追加 builder 省略值 RED 为 `{'span': '0.5'} != {'span': '3'}`。 | 共享 `time_series_ewma_value_default` 保留旧表达式语义：alpha → `"0.5"`，其余 → `"3"`。桌面/Web/builder 共用；builder 空值作为待解析默认。Web 回填和参数切换使用共享默认，非默认自定义值不覆盖。 | 桌面 mixin → builder → 核心以及 Web → builder → 核心的 alpha/span 空值请求与冻结旧实现逐字相等且计算成功；Web 空白输入、POST 回填与实际 Node 切换事件均通过。 |
| 3 初始显隐 | 服务端隐藏分支输出空 style，且未考虑 workflow；工作流字段只由 JS 隐藏。 | GET mean 和 POST 六工作流渲染断言失败；复核进一步发现现有 `.field-label`/`.checkbox` CSS 覆盖 `hidden`，新增限定样式回归先 1 failed。 | 模板内同一字段映射驱动服务端 HTML 与 JS；trim/weighted 初始 display 与 JS 相同，隐藏控件保持可提交。补 `#stats-form [hidden] { display: none !important; }`；同步中英文无 JS 操作说明。 | GET 默认、POST 六工作流、统计模式/Bootstrap 目标组合、字段 hidden/未 disabled、JS 事件及限定 CSS 规则通过；i18n/a11y/lazy import 联合 113 passed。 |
| 4 oracle | 冻结适配丢失缺 sample/min_periods/EWMA/trim 控件语义；只测 builder 且手动补旧 ID，无法发现桌面调用遗漏 ID；单位仅禁用。 | oracle RED 26 failed / 114 passed，命中冻结缺控件及真实桌面适配请求字段/ID差异；builder 缺省追加 RED 1 failed / 141 passed。 | 对照 dccdf44 校正 frozen：matrix/grouped sample=True，grouped 缺 trim=None，min_periods=window_size，缺 EWMA 值先空再按参数回退；文件头注明。桌面 matrix/grouped/hypothesis/time-series 显式传旧 ID（bootstrap 原有 ID 保留）。 | oracle **142 passed**；五工作流经真实 mixin + 假控件逐请求比较 mode/inputs/options/ID，包括启用 display_only 单位、缺控件、多列及 EWMA 核心结果。 |
| 5 默认值集中 | 模板零假设值与桌面时间序列窗口、min_periods、EWMA/方法/对齐/分母回退仍是局部字面量。 | 渲染测试改变共享零假设默认后仍显示 `0`；桌面 window=2 且缺 min_periods 控件与旧请求不一致。 | 模板/桌面引用共享零假设常量；时间序列默认来源集中到 specs；桌面缺 min_periods 时跟随已解析窗口，保持旧条件默认语义。 | 共享默认渲染、桌面缺控件全请求等价、既有桌面统计 UI 与行数限制通过。 |

### 测试时序与范围说明

- Web 初始测试草稿有两个测试自身错误：`ResultStatus.SUCCESS` 应为 `SUCCEEDED`、预算提示期望应为 `Bootstrap work exceeds`。修正后、生产改动前重跑：**28 failed / 6 passed**，日志 `web-red-corrected.log`；不把草稿错误当缺陷 RED。
- Web 修复后第一轮相关行为测试 **70 passed**；全部 L8a 中间验证 **224 passed**；补 builder 省略值等测试后，L8a + 桌面 UI + ratchet **280 passed**。
- 原有 oracle 测试仅追加用例；未削弱/删除已有断言。冻结文件的四处默认值修正以上表为准，均由 dccdf44 原码与新增缺控件测试支持。
- 用户已澄清 com/halflife 为简报笔误；桌面/Web 仍只提供 alpha/span，未扩展核心参数支持，未添加 com/halflife 计算成功测试。
- 启用单位 fixture 使用 `enabled=True, mode=display_only, outputs.mean.unit=m`，验证请求传递等价；不声称测试了依赖 pint 的单位换算。
- 仅本轮点名/L8a 所有权文件有改动；`common.py` 为本轮明确授权的共享判定位置。未改其他页面异常处理、LaTeX 测试/安全设置、file-size ratchet 基线。

### 验证

- 证据目录：`/private/tmp/datalab-l8a-review2/`；RED：`web-red-corrected.log`、`oracle-red.log`、`oracle-missing-default-red.log`、`css-red.log`；GREEN：`web-green.log`、`oracle-green.log`、`focused-green.log`、`css-green.log`。
- `$PY -m mypy shared fitting extrapolation_methods datalab_latex` → **Success: no issues found in 97 source files**；改动 Python 的 ruff → **All checks passed**。
- GET 与六种 POST 的 **21 段渲染后内联脚本**以及 `app_web/static/js/i18n.js` 的 `node --check` 全部通过，见 `node.log`；实际参数切换/工作流显隐脚本由 Node 回归测试执行。
- 只读复核初次发现 CSS 覆盖问题，经 RED→GREEN 修复后结论 **APPROVE**、无未解决确定问题；独立复跑本轮行为与 oracle **184 passed**。
- 首次完整验收（CSS 最后修正之前）：**2016 passed / 7 failed / 3 warnings in 200.73s**，108 个测试文件；7 项为已知 LaTeX 环境问题，XML `accept.xml` 保留具体失败。
- 最终命令：`QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 ACCEPT_WORKERS=2 PYTEST_ADDOPTS="--timeout=300 --junitxml=/private/tmp/datalab-l8a-review2/accept-final.xml" /private/var/folders/p6/mbyd_p7d1md2wcqhq2g07tw00000gn/T/opencode/datalab-debug/accept_lane.sh l8a` → **2017 passed / 7 failed / 3 warnings in 206.45s**，108 个测试文件；**L8a 234 项全部通过**。除以下已知环境项外 **0 failed**。日志 `accept-final.log`，完整失败详情 `accept-final.xml`。
- 环境失败：`tests/test_latex_compile_e2e.py::test_statistics_latex_options_compile_with_all_discovered_local_engines` 的 xelatex 报 `I can't write on file document.pdf`（本轮不重新声称证明 RLIMIT 根因）；`tests/test_latex_option_matrix.py::test_gui_generated_latex_options_compile` 的 `中文标题 × group_size(0,3,4) × use_dcolumn(False,True) × root_solving` 六组合均报 `STHeiti cannot be found`。未改相关测试或 LaTeX 安全设置。
- 三个 warning 为既有绘图 log-axis 清理两项及 duplicate manifest ZIP fixture 一项。验收脚本仍输出 `/dev/fd/62: Operation not permitted` 后继续执行；实际 **pytest rc=1**，不把脚本最终 exit 0 当成全绿。
- 最终验收内 ruff **All checks passed**、mypy **97 source files 通过**、`i18n.js` node 检查通过；`git diff --check` 通过。Python 专项只读复核同样 **APPROVE**。
- 交付时分支 `fd/l8a-web-advanced-stats`、HEAD `3a4affe` 均保持不变。

### 本轮改动文件

- `app_desktop/window_statistics_mixin.py`
- `app_web/blueprints/pages.py`
- `app_web/logic/common.py`
- `app_web/logic/statistics_advanced.py`
- `app_web/templates/stats.html`
- `datalab_core/statistics_workflow_requests.py`
- `shared/statistics_workflow_specs.py`
- `tests/frozen_l8a_statistics_requests.py`
- `tests/test_fd_l8a_oracle.py`
- 新增 `tests/test_fd_l8a_review2.py`
- `docs/web/statistics.zh.md`
- `docs/web/statistics.en.md`
- `docs/superpowers/plans/2026-10-11-full-debug/reports/l8a.md`

## 审查修复第 3 轮（协调者完成）

| 项目 | 根因 | RED 证据 | 修复 | GREEN 证据 |
|---|---|---|---|---|
| Important：标准解析器把内部异常文本包进双语用户消息 | `app_web/logic/statistics.py::_parse_stats_data` 捕获任意异常并把 `({exc})` 嵌入 `_dual_msg`；第 2 轮起标准路径显示双语 `ValueError`，内层原文随之外露 | `tests/test_fd_l8a_review3.py`：注入 `ValueError/RuntimeError('INTERNAL_SENTINEL / private service detail')` 时页面显示哨兵；RuntimeError 未走通用键；“不确定度不是有限数”被外层包装吞掉 → 5 failed / 1 passed | 只包装 `ValueError`，只回显出错单元格/行，不嵌入内层原文；其他异常原样上抛（路由记日志 + 通用键）；有限性检查移出 try | 同文件 6 passed |
| Minor：默认值字面量 | 桌面 `fitted_parameter_count … else 0`、Web `or 0` 与 `adjust` 默认 `False` 未引用共享规格 | 复审逐行核对 | 改为 `HYPOTHESIS_FITTED_PARAMETER_DEFAULT`、`TIME_SERIES_EWMA_ADJUST_DEFAULT`（数值不变） | 见下方验收 |

同类写法（`fitting.py`、`common.py` 上传解码、`root_solving.py`）不在统计页路径上，列入 L8b（五页统一错误显示）一并清理。

## 审查修复第 4 轮（协调者完成）

| 项目 | 根因 | RED 证据 | 修复 | GREEN 证据 |
|---|---|---|---|---|
| Important：高级时间序列数值 token 解析嵌入内层异常 | `datalab_core/statistics_table_input.py::statistics_time_series_parse_numeric_token` 捕获任意异常并把 `({exc})` 嵌入双语消息（从桌面抽出，桌面本地显示无害，Web 上经共享判定外露） | 注入 ValueError/RuntimeError/TypeError 哨兵后 POST `time_series_rolling`：3 项均外露 | 只包装 `ValueError` 且只回显 token；其他异常原样上抛（路由记日志 + 通用键） | `tests/test_fd_l8a_review3.py` 12 passed |
| Important：标准计算边界把任意异常转成 `ValueError(str(exc))` | `app_web/logic/statistics.py::_run_statistics` 对 `build_statistics_requests` 与 `submit` 的任意异常重抛为 ValueError，带双语形状的内部 RuntimeError 可通过判定 | 注入 `RuntimeError("内部错误 / INTERNAL_SENTINEL")`：2 项外露、无通用键 | 删除这两层包装：builder 的 ValueError 原样传递，其他类型进入路由通用处理；`submit` 本身把处理器异常转为失败信封 | 同上 |

驳回（附证据）：复审指出注入到 `parse_uncertainty_format` 的 `ValueError` 显示为“第 2 行无法解析数字: 1”而非通用键。该函数正是以 `ValueError` 报告用户输入格式错误，此边界无法区分“内部”与“用户”ValueError；页面只回显出错单元格，不含内层文本，无信息泄露（测试断言哨兵不出现）。

## 审查修复第 5 轮（协调者完成）

| 项目 | 根因 | RED 证据 | 修复 | GREEN 证据 |
|---|---|---|---|---|
| Important：失败信封把处理器内部异常原文送到页面 | `SessionService.submit` 把任意处理器异常记为 `message=str(exc)`；Web 的 `_core_failure_message` 不区分类型，各页面统一重抛为 `ValueError`，带双语形状的内部异常（核心中确有双语 `TypeError` 用于载荷不变量）通过共享判定 | 真实 `SessionService` + 处理器抛 `RuntimeError("内部错误 / INTERNAL_SENTINEL")`：标准与五个高级工作流 6 项外露 | 核心失败载荷新增 `error_category`（`ValueError` → `user_input`，其他 → `internal`）；`_core_failure_message` 对 `handler_exception` 且非 `user_input` 记录错误日志并返回调用方默认文案（各页面共用，一处修复覆盖全部）；DTO 精确载荷测试同步加字段 | `tests/test_fd_l8a_review3.py` + `test_datalab_core_dtos.py` 70 passed；用户 `ValueError` 仍显示（6 项） |

记入台账、不在本 lane 修复（既有代码，L8a 未改动；真实输入无泄露，仅在人为注入非 `ValueError` 时出现）：
- `datalab_core/statistics_grouped.py:646/886`、`statistics_time_series.py:661`、`statistics.py:2056/2083` 捕获任意异常并转为不含原文的 `ValueError`（注入 `RuntimeError` 时被误报为用户输入错误）。
- `datalab_core/statistics_time_series.py:601` 把 `TypeError/ValueError` 文本写入 `invalid_sigma` 诊断（真实输入下文本来自核心自身的双语校验消息）。
