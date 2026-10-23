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
