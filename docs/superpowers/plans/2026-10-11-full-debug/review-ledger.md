# 审查台账（Findings Ledger）

每次审查记录：命令/任务 id、审查者（模型）、覆盖的修订、每条发现及有证据的处置。处置取值：FIX（已核实，进入修复轮）、FIXED（修复已验证）、DISMISSED（附反证）、LEDGER（非阻塞，记录不修）。

## L3 · 数值核心

### 审查 1 — 规格 + 质量（Codex 只读）
- 任务：`task-mvjrbneo-6u9bsf`，`gpt-6-astra` effort `high`，`--cwd fd-l3`
- 覆盖：`fix/full-debug-20261011..e6584a0`（L3-1…L3-9 + 报告）
- 协调者前置验收：accept_lane.sh 2140 passed；ruff/mypy 通过；L3-7/L3-9 撤掉产品代码后测试失败（RED 确认）

| # | 严重度 | 发现 | 协调者核实 | 处置 |
|---|---|---|---|---|
| 1 | Important | `_build_symbol_table` 对规范化同名列自动加后缀，`a_b` 指向另一列 | 读代码 `shared/error_propagation_engine.py:38-55` 确认 | FIX（决定：拒绝而非加后缀） |
| 2 | Important | `_normalize_constants` 去空格后静默覆盖同名常数 | 读代码 `datalab_core/uncertainty.py:2318+` 确认 | FIX |
| 3 | Important | 停止操作抛异常时预算不释放（规格要求 finally） | 读代码确认 `wait()` finally 先 `_ensure_stopped()` | FIX |
| 4 | Minor | 求根无根错误只有英文（L3-2 规格要求双语） | 审查者附 16/80 dps 复现输出 | FIX |
| 5 | Minor | 报告只列 3 项、提交状态过时 | 读报告确认 | FIX |
| 6 | Minor（协调者） | `_finalize_if_process_dead` 名不副实 | 读代码 | FIX（随 #3 一并改名） |

- 修复轮 1：`task-mvjrqhms-muv39c`（gpt-6.1-sol high）

## L5a · Web 主流程

协调者验收：accept_lane.sh l5a 1699 passed；ruff/mypy/node 通过 → 提交 10591a5。审查：`task-mvjsr4la-ri9yy4`（gpt-6-astra medium）。

### 协调者验收（审查前）
| # | 严重度 | 发现 | 证据 | 处置 |
|---|---|---|---|---|
| 1 | Important | L5a-3 只修了前端：`app_web/logic/common.py::_format_with_precision` 以 `min(mp_precision, 50)` 截断，外推与误差传递页 `data-raw` 最多 50 位，“原始精度”CSV 仍丢精度 | `_format_rows` → `_format_with_precision`；error_propagation.py:108-109 同样 | FIX |

## L6a · 桌面数据

### 协调者验收（审查前）
| # | 严重度 | 发现 | 证据 | 处置 |
|---|---|---|---|---|
| 1 | Important | L6a-4 对每个方程调用一次 `open_formula_preview_dialog`，而它内部 `dialog.exec()` 是模态 → N 个方程依次弹 N 个对话框；规格要求纵向组合成一张预览，任一行失败 ok=False | `app_desktop/views/root_solving.py` diff；`app_desktop/formula_preview.py:145-152` | FIX |
| 2 | Important | L6a-3 新视觉契约 `constants_editor_overflow` 在 4 个已有界面扫描测试中触发 210 次（真实溢出或误报待查） | accept_lane.sh l6a：6 failed / 1912 passed；单独重跑 5 个仍失败 | FIX |
| 3 | Important | L6a-5 回归：放大预览对话框固定浅色背景，渲染颜色却随主题变浅 → `test_formula_preview_dialog_uses_palette_independent_high_contrast` 失败 | 同上 | FIX |
| 4 | — | `test_update_controller.py::test_qt_window_update_download_runs_in_worker_thread` 在高负载下失败，单独重跑通过 | 重跑 1 passed | LEDGER（偶发，非 L6a 引起） |

- 修复轮 1：`task-mvjsr48x-83f7i1`（`--resume-last`，gpt-6.1-sol high）

## L6b · 桌面运行

协调者验收：accept_lane.sh l6b 1725 passed；ruff 通过 → 提交 688846c、e2e141b、e54242b。审查：`task-mvjsr56p-d95zni`（gpt-6-astra medium）。

### 协调者验收（审查前）
| # | 严重度 | 发现 | 证据 | 处置 |
|---|---|---|---|---|
| 1 | Minor | 报告把已提交的 L6b-1/L6b-3 标为 REJECTED（应为“前任已完成”） | 报告表格 | FIXED（协调者改报告） |
| 2 | 已核 | L6b-2 报告承认 RED 未复现 | 协调者暂存撤掉 workbench_results.py / window_extrapolation_mixin.py 改动后 `tests/test_fd_l6b_run_progress.py` 11 failed | DISMISSED（RED 成立） |

## L5b · Web 无障碍

协调者验收：accept_lane.sh l5b 366 passed；ruff、node --check 通过 → 提交 c2db1cb、5ea7558。审查：`task-mvjrump8-jl4b50`（gpt-6-astra medium）。

## L7a · 渲染与编译加固

协调者验收：accept_lane.sh l7a 368 passed；ruff/mypy 通过；基线失败测试 `tests/test_latex_compile_e2e.py` 3 passed → 提交 1ef5725、456d7f3。审查：`task-mvjrum4k-6fhhzn`（gpt-6-astra high，安全相关）。

### L7a 审查 1（`task-mvjrum4k-6fhhzn`，gpt-6-astra high，覆盖 1ef5725）
| # | 严重度 | 发现 | 协调者核实 | 处置 |
|---|---|---|---|---|
| 1 | Important | `1e-3*x` → `1e-3 \cdot x`（语义改变）；`1_000`、`0x10` 同类 | 复现：基线 `0.001 \cdot x` | FIX |
| 2 | Important | 合法标识符 `温度`、`a_b` 被拒，且错误单语 | 复现：基线正常 | FIX |
| 3 | Important | `Power(-x,2)` → `-x^{2}`、`Power(x^2,3)` → 双重上标 | 复现 | FIX |
| 4 | Important | 预览路径 Power/BesselJ/PolyLog 结构丢失 | 审查附实测输出 | FIX |
| 5 | Important | 预览按第一个逗号切分已渲染参数，嵌套调用定界符错配 | 审查附实测输出 | FIX |
| 6 | Important | `_FormulaParser` 是第二套解析器，与引擎规则分歧（`True`/`2j`/`%`），违反 CLAUDE.md | 复现 `x%2` 被拒 | FIX（设计决定：引擎 `_parse_validated_expression` → 已有 `_render_node`） |
| 7 | Minor | 编译测试未断言外部无新增文件、未预注入 TEXMFOUTPUT | 读测试确认 | FIX |
| — | — | 审查者在只读沙箱中无法实际编译 | 协调者已在可写环境跑 `tests/test_latex_compile_e2e.py` 3 passed | DISMISSED |

- 修复轮 1：`task-mvjtkbfv-pptdvz`（gpt-6-astra high，新线程；简报写明设计）

### L3 修复轮 1 验收
- 协调者：accept_lane.sh l3 2253 passed；ruff/mypy 通过；无 `_finalize_if_process_dead` 残留 → 提交 a3b41c3、367dd83、9043fe0、e3a6a7e。
- 复审：`task-mvjticu7-x82mh2`（gpt-6-astra high，范围 e6584a0..HEAD）

### L5b 审查 1（`task-mvjrump8-jl4b50`，gpt-6-astra medium，覆盖 c2db1cb）
| # | 严重度 | 发现 | 协调者核实 | 处置 |
|---|---|---|---|---|
| 1 | Important | `_focusables` 对 `querySelectorAll()` 结果直接 `.filter()`；浏览器 NodeList 无 filter → Tab 时 TypeError；测试夹具返回数组掩盖了问题 | 读 spreadsheet.js:218 确认；夹具改为 FakeNodeList 后 5 failed（RED） | FIXED（协调者自修，机械修正：Array.prototype.slice.call；127 passed；全部前端 JS 无同类误用）→ 提交见 fd-l5b 最新提交 |
L5b 其余条目审查结论 ✅。L5b 可合并。

### L5a 审查 1（`task-mvjsr4la-ri9yy4`，gpt-6-astra medium，覆盖 10591a5 及之前）
| # | 严重度 | 发现 | 协调者核实 | 处置 |
|---|---|---|---|---|
| 1 | Important | `_format_with_precision` 50 位硬截断影响外推、误差传递、统计原始数据 CSV | 读 common.py:162、statistics.py:283/288 | FIX |
| 2 | Important | 统计结果表 `data-raw` 固定 12 位（statistics.py:250） | 读代码确认 | FIX（并入 #1） |
| 3 | Important | i18n 闭包扫描漏检新命名空间/多级键 | 审查附内存注入复现 | FIX |
| 4 | Minor | 帮助弹窗测试只做源码字符串匹配 | 读测试确认 | FIX |
| 5 | Minor | 帮助弹窗关闭按钮 `aria-label="Close"` 单语 | 读 ui_specs.js:725 | FIX |
- 修复轮 1：`task-mvjtnehl-7apnvc`（gpt-6.1-sol high，新线程）

### L6b 审查 1（`task-mvjsr56p-d95zni`，gpt-6-astra medium，覆盖 e54242b 及之前）
| # | 严重度 | 发现 | 协调者核实 | 处置 |
|---|---|---|---|---|
| 1 | Important | 时间序列/矩阵核心循环无 `check_cancelled()`，Stop 不能中途停止 | grep：time_series 0、matrix 0、hypothesis 0（bootstrap 4、grouped 3） | FIX |
| 2 | Minor | 单位帮助按钮名称不分主题，被 tooltip 注册覆盖 | 审查附 Qt 复现 | FIX |
| 3 | Minor | 可访问性测试只比较中英文列表不等 | 读测试确认 | FIX |
| — | — | `window_statistics_mixin.py:377` 仍有同步 submit | 审查确认 `_run_statistics_mode` 无生产调用点 | DISMISSED |
- 修复轮 1：`task-mvjtnerf-fc1h2f`（gpt-6.1-sol medium，新线程）

## L1 · 发布/CLI/导出
- 协调者验收：accept_lane.sh l1 574 passed；ruff/mypy 通过。`tools/wheel_smoke.py` 首次在本机失败：新建 MPLCONFIGDIR 触发系统字体扫描，本机 `system_profiler -json SPFontsDataType` 返回 `{}` → matplotlib `KeyError: '_items'`（与 wheel 无关；同样命令在空 MPLCONFIGDIR 下直接 import matplotlib 也失败）。协调者改为沿用调用者的 Matplotlib 缓存（tools/wheel_smoke.py 两行），smoke exit 0「wheel smoke passed」→ 提交 5978df8、8f93183。
- 审查：`task-mvjtzl3g-s4b350`（gpt-6-astra medium）

## L4 · 并发与预算
- 协调者验收：accept_lane.sh l4 2859 passed；ruff/mypy 通过；阅读锁实现；AST 扫描 guard 内 yield 仅 `app_desktop/workers_core.py:452`（@contextmanager 包装，同线程进出，安全）；RED 补验：撤掉锁后 31/77 交错测试失败。→ 提交 b6ffbe1、e2008bc、4f7c6a6。
- 疑点交审查：worker 包装在 `dps is None` 时不进入 guard（不持锁）。
- 审查：`task-mvjtzk0d-iv8uz7`（gpt-6-astra high）

## L7b · Web 可靠性
- 协调者验收：accept_lane.sh l7b 862 passed；ruff/mypy 通过；L7b-1 RED 补验（撤掉 3 个产品文件 → 7 failed）→ 提交 2b577f8、605d564、5c45556。
- 审查：`task-mvjtzkjm-v0jz0h`（gpt-6-astra high）

## L2 · 拟合统计语义
- 协调者验收：accept_lane.sh l2 → 12 failed / 2715 passed：9 个 `test_mcmc_pre_flight_health.py`（`MCMCResult` 新增必填 `seed`、假任务无 `mcmc_seed`）；`test_file_size_ratchet`（`workspace_controller.py` 2081 > 2040+40）；`test_update_controller` 与 formula panel 重叠测试单独重跑通过（偶发）。未提交。
- 验收修复：`task-mvjuiygy-gnwrph`（--resume-last，gpt-6.1-sol high）

## L9 · 更新器
- 协调者验收：ACCEPT_WORKERS=0 串行 478 → 1 failed：`test_fd_l9_updater.py::test_verify_worker_runs_launcher_off_gui_thread` 在全集中超时，单独 3 次通过（顺序依赖，疑似真实用户目录残留锁）。未提交。
- 验收修复：`task-mvjuiyrz-uasjyx`（--resume-last，gpt-6.1-sol high）

## 第三批（2026-10-22 夜）

### L3 复审（`task-mvjticu7-x82mh2`，astra high，覆盖 e6584a0..e3a6a7e）
| # | 结论 | 处置 |
|---|---|---|
| 1 同名列拒绝 | ✅ | — |
| 2 常数去空格冲突 | ✅（recipe 入口传空常数，非问题） | — |
| 3 停止异常预算 | 部分：`wait()` 第二次停止失败会替换首个异常（Important） | FIXED（协调者自修 f8093d3；RED：收到 ProcessLookupError；GREEN：PermissionError 原样抛出、预算恢复；61 passed） |
| 4 求根双语 | ✅ | — |
| 5 报告 | 部分：仍写“未提交” | FIXED（3df6753） |
**L3 结束。**

### L5a、L6b 修复轮 1 验收
- L5a：accept 2245 passed / 1 failed（`test_example_workspaces.py::test_quantum_defect...` 单独重跑 1 passed，负载偶发）→ 提交（3 个）。复审 `task-mvjx72d2-q7yc7l`。
- L6b：accept 2279 passed / 12 failed（全部单独重跑 12 passed，负载偶发；其中 `test_fd_l6b_statistics_worker` 停止测试对时序敏感，记 LEDGER）→ 提交（3 个）。复审 `task-mvjx72o5-xa4gzx`。
- 注：首次复审派发因 bash 3.2 不支持 `${id^^}` 导致简报缺头，立即 cancel（无改动）并重派。

### L1 审查（`task-mvjtzl3g-s4b350`，astra medium）
| # | 严重度 | 发现 | 处置 |
|---|---|---|---|
| 1 | Important | `build_notebook` 未传 precision 时用 `max(50, mp.dps)` | DISMISSED：生产代码无调用方（仅库 API/测试）；docstring 明示“至少 50 位”下限，防止在 guard 外调用拿到默认 15 位；精确精度由调用方显式传 `precision=` |
L1 其余条目 ✅。**L1 结束。**

### L4 审查（`task-mvjtzk0d-iv8uz7`，astra high）
| # | 严重度 | 发现（均附实测复现） | 处置 |
|---|---|---|---|
| 1 | Important | fork 子进程继承他线程持有的精度锁 → 死锁 | FIX（register_at_fork 重建锁） |
| 2 | Important | worker 包装 `dps is None` 不进 guard（协调者先前疑点，已证实可达） | FIX |
| 3 | Important | SSE 超限静默夹取 | FIX（决定：拒绝，上限 min(Web 上限,1000)） |
| 4 | Important | 只校验显式精度，默认 80/50 绕过上限；上限<10 冲突 | FIX（决定：默认值降到上限；显式超限拒绝；上限<10 按 10 + 警告） |
| 5 | Important | Web MC 工作量漏算引用常量 | FIX（复用依赖分析） |
| 6 | Important | 底层 `error_propagation(method="mc")` 无硬上限 | FIX |
| 7 | Minor | 工作量超限显示为通用错误 | FIX（ComputeBudgetError） |
| 8 | Minor | 新消息 `English / 中文` 顺序反 | FIX |
| 9 | Minor | 审计报告遗漏 | FIX |
- 修复轮 1：`task-mvjx8pxb-eypbtp`（astra high，新线程）

### L7b 审查（`task-mvjtzkjm-v0jz0h`，astra high）
| # | 严重度 | 发现 | 协调者核实 | 处置 |
|---|---|---|---|---|
| 1 | Important | SSE 真实路径 `fit_linear_model` 无取消检查；检查点加在 SSE 不用的 hp_fitter | 读路径确认 | FIX |
| 1b | Important（协调者） | `fitting/hp_fitter.py` 导入 `datalab_core.session` → 分层违规（基线 fitting/ 从无 datalab_core 导入） | git diff；全 lane 变体扫描仅 L7b | FIX（设计：取消原语下沉 `shared/cancellation.py`，session 重新导出；加分层测试） |
| 2 | Important | TTL sweep 删除有参与者的会话 | 读代码 | FIX |
| 3 | Important | leave 后 Flask session 授权未清，仍可 state_update | 读代码 | FIX |
| 4 | Minor | 未知目录成员单语拒绝 | 读代码 | FIX |
| 5 | Minor | SSE 时序测试阈值 0.5s 不稳 | 审查实测 0.70–1.77s | FIX |
- 修复轮 1：`task-mvjx9vjm-dbqa3v`（gpt-6-astra high：方法错误升一级）

### L7a 修复轮 1 验收
- accept 首次运行 30 分钟超时（exit 124），无法复现：带 `--timeout=120` 重跑 527 passed / 30 s；lualatex/xelatex（含 fontspec）单次编译 0.3–0.6 s，与基线相同 → 推断为当时机器过载。集成全量测试时统一加 `--timeout` 复查。
- 协调者复现原问题全部修复（`1e-3`→`1 \times 10^{-3}`、`温度`/`a_b` 接受、`Power` 括号、`x%2`、`True`/`2j`/字符串/`__import__` 双语拒绝）；`_FormulaParser` 已删除。
- 修复轮在引擎 `_parse_validated_expression` 中加了 `_validate_expression_ast` → 影响所有计算路径；协调者扩大到 108 个公式相关测试文件：1195 passed / 3 failed（`test_fit_custom_model_rejects_unsafe_expressions` 断言“构建成功、求值才报错”的延迟行为；现于构建时报同一双语错误）。协调者改测试为“构建或求值时拒绝且消息正确”；核对前端调用点（window.py 内部生成表达式、recipes 已捕获 ValueError）。
- 已有测试改动（协调者核对均为设计变化，非削弱）：`\left( \right)` 括号风格、函数名大小写跟随引擎（引擎本就拒绝 `sin(x)`）、引擎接受的下划线标识符不再拒绝。
- 提交 3067f2c、c739307、395f0bd。复审 `task-mvjyraav-1d722o`（astra high，含引擎校验等价性核对）。
- LEDGER：`Log[8,2]` 预览 `\ln\left(8, 2\right)` 应为 `\log_{2}(8)`（交复审判断是否本轮引入）。

### L6a 修复轮 1 验收
- 根因：真实溢出（构造期固定最小高度快照未随 QSS/布局更新）；修复后 1440×900 中英文 × custom/system 几何数据见 l6a 报告；契约仍能检出原缺陷反例。
- 协调者 accept：1929 passed / 1 failed（`test_update_controller` 已知偶发）→ 提交 9a3ec75、5045b92、ebebdcd。
- 完整审查 `task-mvjyra01-81gcth`（astra medium）。

## 第四批

### L5a 复审（`task-mvjx72d2-q7yc7l`）
4 项：2–4 ✅；1 实现 ✅，真实 POST 测试在审查者只读沙箱受阻 → 协调者在可写环境跑 `test_fd_l5a_backend_precision.py` 等 25 passed。**L5a 结束。**

### L6b 复审（`task-mvjx72o5-xa4gzx`）
3 项全部 ✅，结论“可以合并”；GUI 动态验证受审查者沙箱阻塞 → 协调者 accept 已覆盖（2279 passed，12 项负载偶发单独重跑通过）。**L6b 结束。**

### L7a 复审（`task-mvjyraav-1d722o`）
| # | 结论 | 处置 |
|---|---|---|
| 1 数字 / 2 标识符 / 3 幂 / 5 参数切分 / 7 编译测试 | ✅ | — |
| 引擎新验证器等价性 | ✅：29 函数、56 合法表达式、33 非法样例与原求值器一致，未拒绝此前合法表达式 | — |
| 4 预览统一 AST | 部分：仅正则命中特定函数时走 AST；`1e-3*x`、`x^2^3` 预览仍错（基线亦错） | FIX（r2） |
| 6 / 新增 | Important（本轮回归）：参数个数错误（`Power(x)`、`Sqrt()`、`Abs(1,2)`…）被验证器与格式化器接受，求值才 TypeError；基线格式化器会拒绝 | FIX（r2：引擎按元数校验） |
| Minor | `Log[8,2]` 渲染 `\ln(8,2)` 非本轮引入，但新测试把错误输出固定为期望 | FIX（r2：`\log_{2}(8)`） |
- 修复轮 2：`task-mvjzczkj-cjxni6`（astra high）

### L6a 完整审查（`task-mvjyra01-81gcth`）
| # | 严重度 | 发现 | 处置 |
|---|---|---|---|
| 1 | Important | 粘贴规范化仍依赖 float 有限性：`1,25e400` 丢失规范化文本；无表头时首行被当表头 | FIX（r2） |
L6a-2…5 ✅。
- 修复轮 2：`task-mvjzczvf-rldmze`（gpt-6.1-sol high）

### L4 修复轮 1（报告摘要，待协调者验收）
- 9 项均有 RED→GREEN；实现者 accept 2940 passed（在隔离 TeX 环境：本沙箱 STHeiti/luaotfload 缓存问题）。
- 行为变化（协调者接受，需写入 CHANGELOG）：误差传递/统计/求根未填精度时默认 16（页面占位值），不再沿用进程全局 `mp.dps`（通常 15）。

### L7b 修复轮 1（报告摘要，待协调者验收）
- 取消原语下沉 `shared/cancellation.py`，`datalab_core.session` 重导出（协调者核对身份一致）；新增分层测试；`fitting/` 无 datalab_core 导入。
- 越界但接受：`fit_linear_model` 改用 `mp.qr(..., mode="skinny")`，避免构造 n×n 完整 Q（原 SSE 5000 点即 2500 万高精度元素，属资源隐患）；实现者复核 60 位下 full/skinny 参数与协方差逐值相等。`_CancellableMatrix` 在 QR 元素访问处检查取消（无令牌时仅一次 ContextVar 查询）。

### L2 验收修复后
- accept_lane.sh l2：2727 passed / 1 failed（`test_update_controller` 已知偶发）→ 提交 e186f8a、44a6c68、136cae7。审查 `task-mvjzn1na-1gwll5`（astra high）。

### L9 验收修复后
- 根因（实现者查明，协调者认可）：完整窗口 Qt 测试读写**真实用户** QSettings 与更新缓存 → 顺序依赖、并发争用真实更新锁；这也是各 lane 反复出现的 `test_qt_window_update_download_runs_in_worker_thread` 偶发失败的原因。修复：`tests/conftest.py` 每测隔离 Qt 用户状态与更新缓存。
- ACCEPT_WORKERS=0：480 passed → 提交 3f32391、82e1852、81a7d5d。审查 `task-mvjzn20q-g14nob`（astra high）。

### L4 / L7b 修复轮 1 验收
- L4：accept 3376 passed / 3 failed（`test_implicit_d8_runner_regression…quickly`、`test_implicit_fit_worker_cancellation…subprocess`、`test_update_controller`）→ 单独重跑 3 passed（负载偶发）→ 提交 b65f558、56f06ad、428bb41。复审 `task-mvk04klk-i6k8i9`。
- L7b：accept 3123 passed / 3 failed（`test_implicit_fit_worker_cancellation`、`test_implicit_model…systematic_refits`、`test_update_controller`）→ 单独重跑 3 passed → 提交 36e770f、bb3c26f、510f72d。复审 `task-mvk04kwt-0wk42m`（含 skinny QR 逐值一致与开销核对）。

## 第五批
- L2 审查（`task-mvjzn1na-1gwll5`）：`compose()` 接受 NaN（Important）→ 协调者自修 5998deb（RED 3 failed；532 拟合测试 passed）。其余 ✅（三条协方差路径金标准独立复算通过）。**L2 结束并合并 b85c399。**
- L9 审查（`task-mvjzn20q-g14nob`）：读取阻塞期间取消迟滞 + 退出 terminate 遗留 .part（Important）；检查时限事后判定（Important）；单语错误（Minor）；`.dmg/.app` 签名 → DISMISSED（发布与安装器只用 .pkg）。修复轮 `task-mvkbbsmd-rveo58`。
- L4 复审（`task-mvk04klk-i6k8i9`）：custom/quadratic 默认精度被改为 80（Important，审查附基线对照：`1e90+1-1e90` 结果 1.0→0.0）→ 协调者自修 10403b7（按方法：power-law/加速 80，其余 16）；`1e5000` 预算消息越过 4300 位限制（Minor）→ 同提交修复。复审 `task-mvkbraff-tw5ua2`。
- L7b 复审（`task-mvk04kwt-0wk42m`）：同 sid 重复 join 致永久幽灵房间（Important）→ 协调者自修 d31b253（`join(count=)` + `_is_tracked`；为守住 870 行基线合并三处 sid 获取为 `_current_sid()`、精简注释）。skinny QR 专项全部通过。复审 `task-mvkbraqg-7il663`。
- L7a 修复轮 2：协调者扩大测试 1623 passed；ruff/mypy 通过 → 提交 842c9c9、3f71131。复审 `task-mvkdv3e1-6nlofi`。
- L6a 修复轮 2：accept 1944 passed / 1 已知偶发 → 提交 9f8fe34、e09915b。LEDGER：window.py 主题刷新的延迟构建防护被并入解析提交（提交粒度瑕疵，不改写历史）。复审 `task-mvkdv3ph-k6bhsq`。
- 工具修正：accept_lane.sh 改用三点 diff（此前对已前进集成分支的两点 diff 过度包含）。

## 第六批
- L4 复审 r2 ✅、L7a 复审 r2 ✅（参数元数、预览统一、Log 底数）→ 合并 ade1ad1（uncertainty.py 导入冲突手工合并）、3474f7b。
- L7b 复审 r2：并发重复 join 仍泄漏（检查/计数/登记非原子，审查用 Barrier 复现）→ 协调者 7521ffc（`_sid_lock` 内原子化，锁顺序 sid→registry；慢 join 测试 RED [True,True] → GREEN，5 次稳定）→ 复审 r3 ✅ → 合并 ea11cd5（auto_models.py 导入冲突：保留 shared.cancellation 与 L2 的 covariance_scale_factor，二者在协方差段落共存）。
- L6a 复审 r2 ✅ → 合并 cf33a60。
- 集成缺陷（跨 lane）：L2 新增 `fit_scale_errors_help_btn` 未遵循 L6b 可访问性约定 → L6b 精确测试 5 个模式失败 → 协调者 dccdf44（configure_help_button + 测试表加行）。
- 集成测试：第一次 2682 passed（上述 5 + 1 pdf_preview 偶发）；L7b/L6a 合并后 1629 passed / 0 failed；mypy 95 文件通过。
- L9 修复轮 1：串行 accept 500 passed → 05d7694、b4719da；复审 `task-mvkge701-3pu7ga`。
- Wave 2：L8a `task-mvkg017l-0eistp`；L8c `task-mvkgfm17-qet28v`（socket.io-client 4.8.4 由协调者从 npm 下载，sha512 integrity 核对通过，SHA-256 d5d79a35…f7b3f）。

## 第七批：Wave 1 集成关口
- L9 复审 r1：`UpdateTaskThread` 退出时向已销毁 Qt 对象发信号（Important）→ 协调者 753a676（shiboken6.isValid 守卫；RED `Signal source has been deleted` → GREEN）→ 复审 r2 ✅ → 合并 998fd14；串行 1016 desktop/update 测试 passed。**Wave 1 十个 lane 全部合并。**
- 集成 wheel smoke：通过（core、5 页 + /docs/、CLI 批处理、桌面导入）。
- 全量 pytest（-n 2, --timeout=600）：4700 passed / 3 failed；ruff 全仓通过；mypy 96 文件通过。
  1. `test_file_size_ratchet`：panels.py 2209、window_extrapolation_mixin.py 1173、hp_fitter.py 932，各超 1–2 行（多 lane 合并叠加）→ 不调基线，去重：panels 改用 `configure_help_button`、更新线程判断改循环、hp_fitter 合并为模块级导入 → 2200 / 1163 / 930（91516cc）。
  2. `test_release_import_hygiene…`：600 s 超时，栈停在 `subprocess._communicate` 的 `os.write` → `subprocess.run(input=…, capture_output=True)` 在本机 macOS 管道上死锁（main 检出同样复现，非本次改动引入；临时文件或写线程均 0.2 s 完成）→ 改为临时文件喂 stdin + 回归测试（RED 死锁 → GREEN 5.6 s）246a8a8。仓库内无其他 `input=` 子进程调用。
  3. `test_fd_l9_review_round1::test_shutdown_deletes_known_part…`：caplog 为空（日志状态被同 worker 先前测试污染；收集全部、仅运行该测试时通过，非导入期副作用）→ 用 logprobe 插件全量定位污染源（进行中）。

## 第八批：集成偶发项定性
- logprobe 全量（4699 passed / 5 failed）：`app_desktop.update_controller` 的 logger 状态在 L9 退出测试前从未被改动 → “日志污染”假设不成立。
- L9 `test_shutdown_deletes_known_part…` 根因：假下载只阻塞 `release.wait(3)`，负载下从 `entered` 到 `cancel_and_wait` 超过 3 s 时线程已正常结束、不记警告（产品行为正确）。插入 3.2 s 延迟可稳定复现同一特征（只有 caplog 断言失败）→ 同文件 6 处改为由测试放行（上限 30 s，均在 finally 中 set）→ 延迟探针 GREEN，整文件 21 passed / 1.2 s。
- 量子亏损隐式示例 ×2、公式面板按钮重叠：单独串行均通过 → 负载偶发。
- `test_latex_compile_e2e::test_statistics_latex_options…`（xelatex “I can't write on file document.pdf”）：根因是 `app_web/latex_security.py` 的 `RLIMIT_NPROC` 软限制 2048 按**整个用户**计数，本机当时用户进程 2184（主要是其他 Codex/MCP 会话），XeTeX 无法 popen `xdvipdfmx`；把限制抬高即成功，pdflatex 不受影响。属既有、已在 deploy.en.md 记载的默认值取舍，未修改安全默认值 → 列入交付报告待用户决定。
- 本机 `ps -U` 中无 DataLab 测试孤儿进程；已结束 fd-l9 遗留 38233/38234/40490。

## 第九批：Wave 2 审查
- L8c 验收：880 passed / 1 skipped；守卫 57 passed；vendor SHA-256/LICENSE 一致。审查 r1（task-mvkmhe17-2oylao，astra high）：开关、后端事件/TTL/鉴权、vendor/CSP/令牌、对话框、文档 ✅；4 个 Important（协调者对照源码核实成立）：① include_self=False + 客户端无条件应用 → 并发后各端不收敛；② 隐藏字段先于 `loadFromText` 被替换且忽略其拒绝；③ 表格文本视图输入不发事件、编辑器在 `main` 外 → 不实时同步；④ 远端更新丢失单元格焦点。→ 修复 r1（astra high）。
- 协调者疑点“`ordered_events` 锁内 emit 队头阻塞”驳回：`engineio.socket.Socket.send` 只 `queue.put`，不在锁内阻塞写网络。
- L8a 验收：1692 passed / 1 failed（xelatex NPROC 环境项，集成分支同样复现，见第八批）；ruff、mypy 97 文件通过；守卫 57 passed。审查 r1 task-mvkmpnjj-4gmgoz（astra high），协调者附加疑点：高级工作流任意异常 `flash(str(exc))`。
- L8a 审查 r1：分层、表格解析语义、a11y/i18n/懒导入、文档 ✅；8 Important（协调者抽查核实：精度上下文缺失、`or 2000` 零值绕过 + 100001 越界、多列时间序列合并沿用首个 `value_columns`、`weighted_sigma` 与模板 `weighted` 不一致——核心两者都接受，仅显隐坏）：① 高级路径无精度上下文 ② Bootstrap 预算预检可绕过 ③ 多列时间序列必然失败、共享合并未完成 ④ 结果表遗漏/丢失识别信息 ⑤ 内部异常原样显示（协调者疑点成立）⑥ 显隐破坏加权方差与 trimmed_mean ⑦ POST 后参数重置 ⑧ 等价性测试缺旧实现 oracle；3 Minor（双语退化、高级结果不显示图/格式控件、默认值重复硬编码）→ 修复 r1（astra high，fix_l8a_r1.md）。
- L8c 修复 r1：协调者验收 892 passed、守卫 147 passed → f1ecfc3、be533e2。复审 r1（task-mvkns3ss-8e7la1）：原②③④ ✅；①部分修复——新 Important：文本视图把表格会拒绝的数据（51 列）自动发布，发送者与他端永久分歧（实际广播回放 senderMatches=true / peerMatches=false）；Minor：广播 `sender_sid`（已核实 python-socketio 5.16.1 namespace sid ≠ engine.io sid，用其 GET/POST 均 400，不可劫持）。版本递增在锁内、`ordered_events` 覆盖合并与广播、锁顺序不变、重连/错误回滚 ✅。→ 修复 r2（astra medium，fix_l8c_r2.md）。
- L8c 修复 r2（三次因服务端过载中断后续跑完成）：文本视图同源限制检查、`state_ack` 定向确认、广播去掉 sid → 协调者验收 895 passed、守卫 147 passed → 0309c11、3aa4e35 → 复审 r2 task-mvkpqwar-6jd3pg。
- L8c 复审 r2 ✅（无新问题）→ 合并 11da38a；集成 Web/协作/守卫测试 814 passed / 0 failed；删除 fd-l8c；CHANGELOG “Added” 记入协作。
- L8a 修复 r1（两次服务端过载中断后续跑完成）：协调者验收 1839 passed / 1 failed（xelatex NPROC：用户进程 2356，`DATALAB_LATEX_MAX_PROC=100000` 单独重跑 passed）；守卫 + 统计 worker 68 passed；协调者阅读：锁内 `precision_guard` 覆盖全路径 ✅、锁前规范化预算 ✅、异常过滤只看 ` / ` 未要求 CJK（列入复审核对，L8b 统一）→ 7acf939、3a4affe → 复审 r1 task-mvkqy3wi-duqwuh。
- L8a 复审 r1（task-mvkqy3wi-duqwuh）：精度 ✅、预算 ✅、多列合并 ✅、结果完整 ✅、回填 ✅、builder 双语 ✅、图/格式控件 ✅；oracle 与 dccdf44 七个辅助函数 AST 相同；werkzeug 3.1.4 `dict(ImmutableMultiDict)` 取单值 ✅。剩余 Important：① 异常筛选只看 ` / `，英文内部 ValueError 仍显示（协调者疑点 c 成立）② 桌面 EWMA 空 span 默认从 "3" 变 "0.5"，核心失败（行为回归）；Minor：无 JS 初始显隐、oracle 缺控件回退/空 span/桌面调用链/启用单位覆盖、默认值未完全集中 → 修复 r2（astra high，fix_l8a_r2.md）。
- L8a 修复 r2：Codex 询问 com/halflife 是否扩展核心 → 协调者核实界面只提供 alpha/span（简报笔误）→ 保持旧范围。协调者验收 2023 passed / 1 failed（NPROC 环境项）、守卫 68 passed；阅读 `is_user_facing_value_error`（左段须含 CJK）与 oracle 修正 → d142dff、f0926cb → 复审 r2 task-mvku2eq8-uimoo8。
- L8a 复审 r2（task-mvku2eq8-uimoo8）：EWMA ✅、无 JS 显隐 ✅、oracle/调用链/请求 ID/单位 ✅；503 个统计 `_dual_msg` 全部通过新判定。新 Important：标准解析器把 `({exc})` 嵌入双语外壳 → 内部细节经新判定外露（复审真实 POST 复现）；Minor：3 处默认值字面量。→ 第 3 轮由协调者修复（改动仅数行）：RED 5 failed → GREEN 6 passed；验收 2029 passed / 1 failed（NPROC）；守卫 68 passed → 复审 r3。同类写法（fitting.py、common.py 上传解码、root_solving.py）列入 L8b 简报。
- L8a 复审 r3（task-mvkum2ng-tetlyc）：解析器原文泄露 ✅、默认值 ✅、有限性 ✅、无新 500 ✅；新 Important（既有路径）：`statistics_table_input.py:101` 嵌入 `{exc}`（高级时间序列外露）、`statistics.py:207/211` 把任意异常转 ValueError。驳回 1 项（注入 ValueError 显示“第 2 行无法解析数字: 1”：用户输入格式错误通道、仅回显单元格、无泄露）。→ 协调者第 4 轮（SDD 单任务循环：实现者两轮后由会话模型处理）：RED 5 failed → GREEN 12 passed；验收 2035 passed / 1 failed（NPROC）；守卫 + oracle 210 passed → 复审 r4（要求系统性列出统计页全部 except 块）。
- L8a 复审 r4（task-mvkv0s31-d4pu5y）：驳回理由成立 ✅、token 解析器 ✅、桌面非 ValueError 处理 ✅、取消/busy ✅。新 Important：失败信封 `message=str(exc)` 经 Web 统一重抛为 ValueError（六工作流外露）。另列既有核心路径（grouped/time_series/statistics 捕获任意异常、sigma 诊断带 `str(exc)`）→ 分级为 Minor（L8a 未改、真实输入无泄露），记入台账待最终审查。→ 协调者第 5 轮：核心失败载荷加 `error_category`，`_core_failure_message` 仅对 user_input 透传消息（五页共用）；RED 9 failed → GREEN 70 passed；验收 119 文件 2248 passed / 1 failed（NPROC）→ 复审 r5。
- **待最终审查的既有 Minor**：`datalab_core/statistics_grouped.py:646/886`、`statistics_time_series.py:601/661`、`statistics.py:2056/2083` 的宽泛 `except Exception`。
- L8a 复审 r5 ✅（无新问题；认可台账 Minor 分级）→ 合并 90b41e9。集成测试 2573 passed / 1 failed：`test_fd_l5a_csv_help_modal` 读 `stats.html` 源码找导出按钮，L8a 已移入 partial（跨 lane 集成缺陷）→ 测试改为跟随 include（8ecdafa）；验收脚本补“读取模板文件的测试”选择规则。mypy 97 文件通过。删除 fd-l8a。
- 协调者：能力矩阵 `docs/web/capabilities.{md,zh.md,en.md}`，与协作指南一起登记到 `DOCS_PAGES` 与 mkdocs 导航（RED 6 failed → GREEN；文档相关 20 + 36 passed）。各格逐项对照代码核实（桌面自动拟合已移除、桌面 MC 界面范围按功能不同、CLI 拟合仅线性/二三次多项式/反幂且输出 JSON）。L8b 合并后补“流式进度与取消”一行。

## 第十批：L8b（2026-11-16 恢复）
- 恢复时发现临时目录（验收脚本、简报、审查脚本、终审脚本）已被系统清理；仓库与提交完好，`main` 仍为 506b9c3。工具重建于 `.worktrees/_fd-tools/`。
- L8b 实现（task-mvkwg1ao-482pzz）DONE_WITH_CONCERNS：其验收借助进程局部 TeX 字体与进程上限配置。协调者在原始环境复验：248 个测试文件 3972 passed / 3 skipped / 0 failed（本机用户进程 1113，未触发 NPROC）；守卫 201 passed；ruff、mypy 97、node 通过 → effe46f、33dfb1e、9bc3012、00db1d2。
- 协调者阅读：`SessionService.submit` 外层/自身取消“或”合并 ✅；`report_stage("computing")` 在锁内检查取消、异常经 `with` 释放锁 ✅；前端取消先置 `finished` 再 abort，不触发回退 ✅。列入审查核对：计算线程以 BaseException 结束时生成器是否只发保活；`prepare_page` 宽泛 except 对原提示的影响。
- 审查 r1：task-mwjcxmuo-958j6s（只读；按更新后的规则使用 Codex 默认模型与 effort）。
- L8b 审查 r1：首次 task-mwjcxmuo-958j6s 因 Codex `Quota exceeded` 失败（9 s）；一行 `codex exec` 探测返回 OK → 重派 task-mwjd1nje-ixqun1 完成。结论：协议/CSRF/路由 ✅、锁与取消检查 ✅、断连取消与锁释放（真实探针）✅、SessionService 外层取消/嵌套/并发/error_category ✅、共享页面函数 ✅、前端解析/取消/回退/a11y/i18n ✅、行数基线 ✅、TeX 临时配置未入库 ✅。Important：worker 以 CoreJobCancelled/BaseException 结束时流只发保活（探针复现）；Minor：上传 OSError 退化为通用键、比较候选结构错误纯英文。
- 协调者修复 r1（改动仅数行）：RED 14 failed（含测试夹具问题两次修正：multipart 编码在客户端读文件 → 先用 EnvironBuilder 编码再补丁）→ GREEN 12 passed；验收 249 文件 3984 passed / 0 failed；守卫 201 passed → e136075、88f1538 → 复审 r1 task-mwjf6gkc-dga5ge。
- L8b 复审 r1（task-mwjf6gkc-dga5ge）✅：三项已修复；以 00db1d2 载入内存时新增 12 个用例全红、当前全绿；KeyboardInterrupt/SystemExit 探针均收到终态、无线程异常钩子触发。→ 合并 eda8867；删除 fd-l8b。**Wave 2 三个 lane 全部合并。**
- 集成测试 2991 passed / 1 failed：`test_fd_l7b_cancellation::test_real_sse_deadline_interrupts_point_loop[polynomial]` 在 `-n 2` 下 0.05 s 截止时间先于首个 `mp.power` 触发（单独 3/3 通过；L8b 未改 sse/auto_models/cancellation）→ 截止时间放宽到 0.3 s，`calls < 100` 与 `elapsed < 1.0` 仍检验中断（0081897）。
- CHANGELOG 与能力矩阵补 L8b（流式进度与取消、五页双语输入错误）。

## 第十一批：Phase 5 集成验证
- ruff 全仓 ✅；mypy 97 文件 ✅；wheel 隔离安装冒烟 ✅（core、5 页 + /docs/、CLI 批处理、桌面导入）。
- 全量 pytest（d8b64a1，-n 2，--timeout=600）：5201 passed / 2 failed（`test_fd_l3_error_symbol_table` 两项，单独 23/23 通过）。根因：`test_expression_compile_cache` 与 `test_hp_fitter_seed_parallel` 直接设置 `mp.dps`（40/50）不恢复，L3 测试在 `workdps(30)` 外比较，结果只精确到约 32 位。dpsprobe 插件全量确认只有这两个测试泄漏，无产品代码泄漏。修复：conftest 自动恢复 `mp.prec`；L3 断言移入 `workdps(30)` 内（每层单独即可消除失败）。

## 终审 r1（高风险：数值结果、安全、并发、Web 契约）
- 覆盖：`git diff main...84066d6`（产品代码与已全量测试的 d8b64a1 相同；之后只改测试/台账），按领域切分为 A 数值核心 / B1 Web 后端安全 LaTeX 归档 / B2 Web 前端 / B3 打包发布更新器 / C 桌面 UI，`uncovered.txt` 为空。切分原因：整体约 830 KB，超出单次提示的稳妥上限。
- 席位：Codex（second-opinion 参照文件：gpt-6-astra max，只读 ephemeral，输出 schema）与 Antigravity（gemini-4-hydrogen-xhigh）。开审前两席一行探活均回复 OK。
- CodeRabbit：CLI（无 PR）`--agent --deep --fresh --committed --base main`；额度 4/5。
- 定向检查（不依赖被审代码的参照）：绝对 σ 参数误差对手推闭式解（`tests/test_fd_l2_absolute_sigma.py`）；Mathematica 参照（误差传递一阶/二阶、统计、外推、特殊函数）；SciPy 拟合参照；L8a 迁移前桌面实现冻结副本（`tests/frozen_l8a_statistics_requests.py`，AST 与 dccdf44 一致）。
- 全量 pytest（84066d6，-n 2，--timeout=600）：**5203 passed / 9 skipped / 0 failed**（7 分 24 秒）。
- **终审 r1 结果**（覆盖 84066d6）：
  - Codex（second-opinion 参照文件模型）5 腿全部完成：A 6 条、B1 6、B2 6、B3 6、C 4；结论均为 “patch is incorrect”。Antigravity（gemini-4-hydrogen-xhigh）5 腿全部完成，A 7、B1 9、B2 13、B3 13、C 7。
  - CodeRabbit：整分支一次运行退出 0、`review_completed`，但 0 条发现、无 `unreviewedFileCount`、本地无存储结果、用量未变 → **判为无效覆盖**；单目录诊断（app_web/blueprints）即有 6 条。改为 14 个目录逐个审查（全部 `review_completed`，共 76 条）。按目录审查的副作用：大量“接口缺定义/导入失败”类条目系只见本目录所致，逐条驳回（全量 5203 测试通过，定义存在）。
  - 分诊（`final-review/r1-triage.md`）：34 个阻断项（B1–B34，均对照源码核实，其中 Chromium 实测 `document.write` 重复声明、端到端复现 Web 拟合 LaTeX 截断、实测 `int(Decimal('1e1000000'))` 超时、实测 `security -p installer` rc=2、实测 CLI 读成 `1000e-400`），记入台账若干 Minor，驳回 12 条。
  - 修复第 1 轮（审查步骤 3 的第 1 轮）：6 个并行 Codex 任务，独立 worktree，均基于 e628846：webfront `task-mwjm1e43-phqrgo`、webback `task-mwjm1edo-u62l1y`、corefit `task-mwjm1enc-si54ye`、corestat `task-mwjm1exc-pc1seq`、desktop `task-mwjm1fa6-coy0vu`（gpt-6.1-sol high）、pkg `task-mwjm1g1g-h4ffyo`（gpt-6.1-sol medium；标准档 gpt-6.1-terra 两次 503 不可用）。
- **修复第 1 轮验收**（协调者，原始环境）：
  - pkg 69d555f：协调者另改两处（公证后不再对无票据的 .app 做执行评估；清单哈希交接原实现路径不匹配且 macOS 无 `sha256sum` → 改为 hashlib 记录裸文件名、在 `dist/` 内校验，本机模拟一致 OK / 篡改失败）；wheel 冒烟（隔离 venv、逐包校验安装位置）通过；44 + 6 passed。
  - corefit 3bd74d4：验收 2105 passed / 0 failed；隐式残差权重以显式模型闭式解（1/56）为参照。
  - webback 1ebe4a2：验收 2400 passed / 0 failed；实现者未留 RED 证据的项由协调者在 e628846 临时 worktree 补做：24 项失败、1 项（Bootstrap 巨大次数）卡死，失败原因均对应真实缺陷。
  - webfront a076c85：验收 535 passed；Chromium 端到端（本机开发服务器）流式替换后控制台 0 错误、方法切换与重新加载一致。
  - corestat 49df97d + 76446af：验收 2752 passed / 1 failed → 系统调试：74 文件串行稳定复现；插桩显示测试替身 handler 3 s 安全截止先到、GUI 线程被前序测试拖慢约 5 s → 截止改 60 s（仅测试）→ 同序列 1289 passed。第 8 项 Anderson 回归有 main 对照证据。L3 幂律定义域错误改为逐行跳过（行为变更）。
  - desktop d7f2a8b：验收 2402 passed / 0 failed。
  - 依次合并到集成分支（无冲突）：a881dbf、2c93149、fb3e1a3、d6ac7a2、686112f、cc07d4f。
- **复审 r1**（覆盖 `e628846..cc07d4f`，修复 diff 63 文件 +2869/−351）：两席探活均 OK；Codex 与 Antigravity 同一提示（附分诊清单，逐条核对 B1–B34 是否关闭 + 新缺陷）；CodeRabbit CLI `--base-commit e628846`。
- **复审 r1 结果**（`e628846..cc07d4f`）：
  - 合并后全量 pytest（cc07d4f）：**5324 passed / 9 skipped / 0 failed**；ruff、mypy 97、wheel 冒烟通过。
  - Codex（second-opinion 参照模型）完成：B1、B2、B4–B10、B12–B20 等已关闭；**B3 未关闭**（queued 后收到 error 仍自动重提）；B11 部分（种子已校验；MCMC 运行异常降级为 LSQ + 警告属原有设计 → 台账 M）；B21 部分（Windows 不回收、无标记兼容分支可能误删用户目录）；B32 部分（超长单行、成功渲染无截断提示）；新风险：隐式重加权在斜率依赖参数时。
  - CodeRabbit（`--base-commit e628846`，71 文件，17 条）：有效运行。成立：隐式重加权反例（a=4/21 vs 显式最优 3/17）、求根判据两处回归（附反例）、bfcache 恢复后协作失效、暂存清理异常阻断启动（惰性 iterdir、非法 UTF-8）、Bootstrap 19 位种子被拒（第 1 轮 `_parse_int` 防护的副作用）、语言切换与流式结果、表格列显示、工作流 `inputs.version` 内插、默认次数绕过上限、双语警告重复、取消时先放锁后删 .part；驳回：`decimal_rows` 缺失（存在）、corefit 测试参数无效（测试通过）、求根未读 MC 样本数（`root_solving.py:121–123` 读取）；台账：triage 文档表格竖线（文档）。
  - **Antigravity 缺席**：探活通过后正式腿以 `RESOURCE_EXHAUSTED (429) / AI credits balance is too low` 失败（rc=3，0 字节）。按规则额度错误不重试，判缺席；仅一席 → 本复审**待定**，已询问用户。
- **修复第 2 轮**（审查步骤 3 的第 2 轮）：4 个 Codex 任务（gpt-6.1-sol high），基于 a823e4c：webfront `task-mwjtefci-j8vfjh`、desktop `task-mwjtefnd-959zhm`、corefit `task-mwjteg0d-yosk5u`、corestat `task-mwjtegch-0nwppc`。
- **用户决定（2026-11-16）**：① Antigravity 缺席 → 由会话内审查（会话模型的审查子代理）代替，完成第 1、2 轮修复的复审；记为“经用户豁免、非独立于会话模型”。② LaTeX `RLIMIT_NPROC`：默认不设，只有显式设置 `DATALAB_LATEX_MAX_PROC` 时启用（CPU、内存、文件大小限制不变）。
- **会话内替代审查 r1**（ses_e198e6b90ffe0YRQVf5aX471bB，top tier，代替缺席的 Antigravity，经用户同意；非独立于会话模型）：B1–B34 中 30 关闭、4 部分（B3/B21/B24/B30，均已在第 2 轮）；Critical 0、Important 1（B25 修复引入：Web 分组大小上限 6 ≠ UI 12，`/fit` 8 被拒，已复现）、Minor 7。协调者核实：Important-1 成立；Minor-6 部分成立（方程组每未知量一个根，方阵时口径一致，超定方程组误拒）→ 改用未知量个数；Minor-5（Windows `python3`）成立；Minor-3（dof=0 警告措辞）记台账（结果 NaN 正确，hp_fitter 已到行数上限）。
- **修复第 2 轮进度**：webfront 270d4b4（验收 567 passed）；desktop f0e9dac（验收 1846 passed）；extras 12a3943（协调者：Important-1 及 Minor-1/2/5/6/7，RED 12 → GREEN 61 + 19）；corefit、corestat 进行中。
- **修复第 2 轮验收与合并**：
  - corefit 025fb37：Codex 方案（斜率依赖参数改走通用输出空间路径）**不采纳**——协调者在 `main` 上复现同一反例得 a=4/21（`observed_linear`，加权与不加权相同），该估计是原有设计而非回归；采纳会改变既有估计并使 D8 加权拟合由 < 1 s 变为约 225 s、3 个既有测试失败。CodeRabbit/Codex 的该条按证据驳回（R11），交付报告列为设计说明。协调者只加每轮取消检查与未收敛双语诊断（RED 2 → GREEN；验收 294 passed；`implicit_model.py` 997 行）。
  - corestat e737cc5：协调者验收发现**本轮引入的回归**——重写 `parse_bootstrap_resample_count` 时把 `int()` 移到上限比较之前，B24 复发；表现为验收卡死（`sample` 栈 `mpd_qexport_u`），第 1 轮回归测试正是卡住项 → 改为 Decimal 比较后再转换；验收 1274 passed。另结束第 1 轮遗留孤儿 pytest 5 个（2 个满 CPU 约 5 小时）。
  - 合并（无冲突）：c7c91b2 webfront、7aca39f desktop、aded263 extras、6c400d3 corefit、f882cf1 corestat。全量 pytest（f882cf1）**5366 passed / 9 skipped / 0 failed**；ruff、mypy 97、wheel 冒烟通过。
- **复审 r2**（`cc07d4f..f882cf1`，29 文件 +945/−135，含 44124d1）：探活 Codex OK；Antigravity 仍 429 额度不足 → 按用户决定由会话内审查代替（ses_e19353247ffeeH3AIz8Ysm56U7）；CodeRabbit `--base-commit cc07d4f`（额度 5/5）。
- **复审 r2 结果**（`cc07d4f..f882cf1`）：
  - Codex（4145 s）：R1–R10、R12–R15 等关闭；R11 驳回证据“归因成立”；新发现 P2×2（重加权未收敛诊断在桌面路径被 `attach_fit_diagnostics` 抹掉；黄金分割迭代上限不足以达到新停止条件）、P1×2（标记文件无界读取；单行截断提示措辞）。
  - 会话内替代（ses_e19353247ffeeH3AIz8Ysm56U7）：R1–R23 中 21 关闭、R9/R11 部分；R11 驳回证据成立（main、cc07d4f、f882cf1 均 4/21）；**Critical C1**：scan_multiple 在精度约 20–35 位丢失 10–15 位（协调者以解析解复现：p=20/25/30 由 6e-22/1e-26/7e-32 退化为 1.46e-19；p=35 在第 2 轮前已是 1.46e-19）；Important I1（同 Codex P2）、I2（预览不规范化 U+2028/NBSP，预览与计算不一致）；Minor 7。
  - CodeRabbit（`--base-commit cc07d4f`，有效运行）：3 条 minor（单公式截断信息、固定表头被扩列、合并根继承他者容差）。
  - 三方都确认：暂存清理不会删除无标记目录；Bootstrap 次数解析先比较后转换；bfcache 逻辑正确。
- **修复第 3 轮（审查步骤 3 的最后一轮）**：基于 100b03e，3 个并行任务——root `task-mwjztcmt-oss3tr`（gpt-6-astra high：该区域连续两轮修复后又出回归）、desktop `task-mwjztcxj-kg6mc6`（gpt-6.1-sol high）、web `task-mwjztd81-cl4ddb`（gpt-6.1-sol medium）。清单见 `final-review/r2-items.md` 与各简报。
- **修复第 3 轮验收与合并**：
  - root c06a9f0（gpt-6-astra high）：协调者用 `_fd-tools/probe_root_accuracy.py`（解析解参照，6 个方程、精度 16–60 共 13 档）复验：cc07d4f 在 p=25/33/35 不达标、修复前 p=23–35 全部 1.46e-19、修复后 13/13 达标（p=35 误差 6.4e-37）；病态缩放标量 p=80 误差 1.2e-81 不变。验收 720 passed。
  - desktop 5b44820：验收 1187 passed；`attach_fit_diagnostics` 合并上游诊断（两个调用者）。
  - web 1ad455e：验收 1304 passed。
  - 合并（无冲突）：13539fe、fe1eccf、e01a7c5。全量 pytest（e01a7c5）**5447 passed / 9 skipped / 0 failed**；ruff、mypy 97、wheel 冒烟通过；精度探针 13/13。
- **复审 r3**（2026-12-17 恢复后）：Codex 与 CodeRabbit 复审第 3 轮（`fdc8c79..e01a7c5`，14 文件 +796/−132）；**Antigravity 额度恢复**（探活 OK）→ 按规则以恢复的席位替换会话内替代，复审全部三轮修复（`e628846..e01a7c5`，核对 B1–B34、R1–R23、S1–S11）。
- **复审 r3 结果**（证据：`_fd-tools/final/rr3/findings_r3.md`，探针 `probe_cr1.py`、`probe_codex.py`）：
  - 审查方：CodeRabbit CLI（committed，base fdc8c79，`review_completed`，2 条 major）；Antigravity gemini-4-hydrogen-xhigh（整体复审 e628846..e01a7c5：66/68 关闭，B9、B12 部分；R11 驳回证据成立）；Codex **gpt-6.3-astra max**（用户 2026-12-17 起的长期选择；gpt-6-astra 代理 404）：S1/S6/S8 部分，其余关闭；S1 精度 180 组达标。
  - **阻断 6 项**（均已由协调者复现）：T1 去重锚点漂移（r3）、C1 大坐标重复计数挤掉真根（r3）、C2 不合格括号候选覆盖合格极小值→整次求解报错（r3）、C3 p>2000 黄金分割预算耗尽静默漏根（r3）、T2 隐式线性路径 dof 钳 1→误差 0 无警告（B9 残留，main 既有）、T3 空表头误判重名（r1 B12 引入）。
  - 建议同批修：T4 高级统计 0→3、T5 超长回显截断破坏双语、T6 桌面测试 0.2 s 计时、C5 复制与显示不一致、C6 渲染缓存持有编辑器、C7 诊断合并 O(n²)。
  - 台账：T7/C4 固定表头隐藏列与单行粘贴扩列（main 既有）、C8 测试缺口、C9 前导空白截断边界、Antigravity P0 信息项。
  - 审查步骤 3 的 3 轮修复已用尽 → 交用户决定（缩小改动 / 换方案 / 放弃）。撤回 r3 求根改动不可行（会恢复 r2 Critical 精度回归）。
- **用户决定（2026-12-17）**：授权超出 3 轮上限的一轮**窄范围补修（第 4 轮）**，范围仅限 T1、C1、C2、C3、T2、T3（阻断）与 T4、T5、T6、C5、C6、C7（同批）；修后由原提出方复审（Codex gpt-6.3-astra、Antigravity、CodeRabbit）并跑全量。
- **补修第 4 轮验收与合并**（基于 9866c88；16 文件 +905/−100，不含计划文档）：
  - misc（协调者 TDD，T2/T3/T4/T5/C7）0b4b324：15 个新测试修复前 12 红、修复后全绿；验收 1707 passed；合并 83e2330。
  - root（Codex gpt-6.3-astra xhigh，T1/C1/C2/C3）：协调者用 `rr3/probe_cr1.py`、`probe_codex.py` 复验全部用例正确，`probe_root_accuracy.py` 13/13 达标，病态缩放 p=80 误差 1.19e-81。协调者另补修该轮引入的误报（p>≈2090 时简单根旁极小值必然耗尽预算 → 精确括号根也带“精化未完成”警告并改 solver_status）：警告只在未完成极小值本身被报告、或被拒极小值区间内无合格根时给出（3 测试先红后绿）。验收 738 passed；d06c83c，合并 ba3e928。
  - desktop（Codex gpt-6.1-terra high；gpt-6.1-sol 代理 404）C5/C6/T6：协调者改“公式已修改”提示为按界面语言显示（测试先红后绿），渲染器改用 `dataclasses.replace`。T6 冷进程 5/5；验收 699 passed；613f4b0，合并 5093d67。
- **第 4 轮合并后全量**：首次（5093d67）5486 passed / 2 failed：① `workbench_formula_panel.py` 808 行超 800 软上限 → 59483e8 把待刷新逻辑移入 `FormulaPreviewLabel.set_pending_refresh`，降到 799 行（未调基线；去掉刷新则 C5 测试失败）；② D8 隐式拟合 2.01 s > 2.0 s，单跑 0.95–1.13 s，与 9866c88（0.95–0.97 s）同量级，超时发生在并发探活期间，判为负载抖动。重跑（59483e8，无并发任务）**5488 passed / 9 skipped / 0 failed**；ruff、mypy 97、wheel 冒烟通过。
- **复审 r4 启动**：范围 `9866c88..59483e8`；Codex gpt-6.3-astra max、Antigravity gemini-4-hydrogen-xhigh、CodeRabbit CLI（committed，base 9866c88）。
- **复审 r4 结果**（范围 9866c88..59483e8；证据 `_fd-tools/final/rr4/findings_r4.md`，探针 `rr4/probe_r4.py`）：
  - 审查方：Codex gpt-6.3-astra max（patch is incorrect 0.98；T6/C1/C3/C5 部分，其余关闭）；Antigravity gemini-4-hydrogen-xhigh（patch is incorrect 0.90；C5 部分，其余关闭）；CodeRabbit CLI（committed，base 9866c88，`review_completed`，0 条，reviewedFiles 19 个即范围内全部文件，unreviewedFileCount 字段缺省）。两席均独立复验 p=16–60 共 180 组简单根精度与三个历史反例，全部通过。
  - **阻断 3 项**（协调者均已复现）：X1 预算用尽的极小值保留后与真根重复计数、挤掉其他根（r4 C3 引入；默认参数 `(x-1)/1e1000` 即可复现）；X2 相对容差把两个确定根（精确采样或括号）合并成一个，静默丢根（r4 C1 引入；显式容差与默认参数均可复现）；X3 被拒极小值的警告被“初始区间内有其他合格根”过滤掉，漏根仍静默（既有漏根，C3 未关闭）。
  - 同批建议修：X5 max_roots 截断后误报精化失败（r4）、X4 假设检验接受歧义空列名（相对 9866c88 回归，main 同）、A1 空编辑器首次快速点击不刷新不弹窗（既有）、X6/A3 T6 新测试仍依赖墙钟、X8 高精度警告端点显示不可区分、A2 核心层逐根证据缺 `refinement_incomplete`。
  - 台账：X7 警告过滤 O(n·m)（随 X3 重写消除）、A4 无公式模式保留旧预览文本、若干信息项。
  - 根因判断：X1–X3 都源于没有使用极小值候选的实际精化区间；建议以“每个候选的位置不确定半径”取代 r4 的相对容差，详见 findings_r4.md。
  - 用户授权的第 4 轮已用完 → 交用户决定。
- **用户决定（2026-12-18）**：再授权一轮（第 5 轮），只修求根扫描：以“每个候选的位置不确定半径”取代第 4 轮的相对容差，警告按最终精化区间判断（X1、X2、X3、X5、X8），并加以解析根为参照的随机回归测试；顺带修 X4、A1、X6/A3、A2。修后跑全量，三方复审。
- **补修第 5 轮验收与合并**（基于 0c4fe85）：
  - misc（协调者 TDD，X4/A1/X6/A3/A2）0bc6d7c：11 个新测试，修复前 6 红；两项计时测试在产品代码上已绿，反向确认（deadline 移回旧位置、或期限缩回 0.2 s 即失败）；验收 1877 passed；合并 d2daa4d。
  - root（Codex gpt-6.3-astra xhigh；首次任务因代理 504 中断，`--resume-last` 续跑）X1/X2/X3/X5/X8/X7：协调者用 `rr4/probe_r4.py`、`rr3/probe_codex.py`、`rr3/probe_cr1.py`、`probe_root_accuracy.py` 复验全部正确（13/13 档，病态缩放 1.19e-81）；核对两确定根之间只用绝对容差、内部字段不进 details。新增固定种子随机解析根测试 42 例（修复前 8 例少报根）。验收 815 passed；e91d127，合并 430f77e。fr5-* 已删。
- **第 5 轮合并后全量**：首次（ea1314f）5560 passed / 1 failed：`test_mypy_strict_clean_modules` 报 `root_solving/residuals.py` 两处严格类型错误（r5 root 引入；验收脚本只在四个 strict 包改动时跑 mypy，漏检）→ b91dc2e 修复（`cast(int, sample_index)`、`same_root` 返回 `bool`，无行为变化），验收脚本改为任何 .py 改动都跑 mypy 与类型/行数守卫测试。重跑（b91dc2e）**5561 passed / 9 skipped / 0 failed**；ruff、mypy 97、wheel 冒烟通过。
- **复审 r5 启动**：范围 `0c4fe85..b91dc2e`；Codex gpt-6.3-astra max、Antigravity gemini-4-hydrogen-xhigh、CodeRabbit CLI（committed，base 0c4fe85）。
- **复审 r5 结果**（范围 0c4fe85..b91dc2e；证据 `_fd-tools/final/rr5/findings_r5.md`，探针 `rr5/probe_r5.py`，在 HEAD、0c4fe85、9866c88、main 上对照）：
  - 审查方：Codex gpt-6.3-astra max（patch is incorrect 0.99；270 组精度与历史反例通过，自造随机 149 例中 137 例通过，其余与基线相同）；Antigravity gemini-4-hydrogen-xhigh（patch is incorrect 0.95）；CodeRabbit CLI（committed，base 0c4fe85，`review_completed`，1 条 major）。X3、X4、X5、X7、X8、A1、A2 两席均判关闭。
  - **阻断 2 项**：Y1（三方一致）极小值作簇锚点时，凭其半径把两个确定根间接合并（r5 引入；`(Abs(x)-1)/1e20` 丢 +1）；Y4 预算用尽时的 `(lower+upper)/2` 回退点落在最终区间外却按最终宽度给半径，重复报根（r4 引入）。
  - 既有、影响常见用法：Y2 p≤16 极小值用 SciPy 默认 xatol=1e-5 精化，半径却取 4·eps·|x|，默认精度下二重根常被报两次（main 同）。
  - 测试缺陷 Y5（超时分支未容许线程自行超时的合法路径）、Y6（性能测试测不出二次回退）、Y7（随机测试避开 p=16 重根）；台账 Y3（求值消去产生的伪零点，main 同）、Y8（文字）。
  - 用户授权的第 5 轮已用完 → 交用户决定。
- **用户决定（2026-12-18）**：授权第 6 轮，改为两阶段去重：先只用绝对容差把确定根分组，再把每个极小值至多归入一个在其半径内的确定根组，归不进去的极小值自行分组（Y1）；区间外备选点按初始区间宽度给半径（Y4）；默认精度极小值精化按目标精度设停止容差并记录实际宽度（Y2）；修 Y5、Y6、Y7，随机测试加入 p=16 重根并新增通用不变式检查。Codex gpt-6.3-astra 实现，三方复审。
- **第 6 轮设计补充（协调者）**：Codex 实测 2.6e39 例（p=40，根只隔 2–3 个分辨率单位）只靠 c0 规则无法区分。决定：半径判据另要求两者的取证区间相交（极小值的根必在其三点搜索区间内，确定根必在其变号区间或采样点上；不相交则不可能同根，由采样几何保证）；绝对容差内的合并不受此约束。
- **补修第 6 轮验收与合并**（基于 cbb9284）：
  - misc（协调者，Y5）614bc6b：插桩确认工作线程自行发现超期时报 `unavailable`（含超时文字），旧断言误判；超时分支接受两条路径并检查用户可见文字，新测试强制该路径；合并 7ede273。
  - root（Codex gpt-6.3-astra xhigh；首个任务停下提问后按协调者决定续跑）Y1/Y2/Y4/Y6/Y7：协调者复验 `rr5/probe_r5.py` 全部为期望值、2.6e39 例三根（修复前一根）、r3/r4 探针结果不变、精度 13/13、病态缩放 1.19e-81。Y7 排除 5 个随机样本（p16 四例、p20 一例），报告逐例给出 main 上同样失败的证据（SciPy 括号不收敛、强缩放残差超限、Anderson 验证失败）。验收 841 passed；a2f1011，合并 5ff3e59。fr6-* 已删。
- **第 6 轮合并后全量**（5ff3e59 + 台账）：**5589 passed / 9 skipped / 0 failed**；ruff、mypy 97、wheel 冒烟通过。
- **复审 r6 启动**：范围 `cbb9284..810c215`；Codex gpt-6.3-astra max、Antigravity gemini-4-hydrogen-xhigh、CodeRabbit CLI（committed，base cbb9284）。
- **复审 r6 结果**（范围 cbb9284..9f6dafa；证据 `_fd-tools/final/rr6/findings_r6.md`，探针 `rr6/probe_r6.py`，在 HEAD、cbb9284、main 上对照）：
  - 审查方：Codex gpt-6.3-astra max（patch is incorrect 0.99；精度 135/135 与历史反例通过；Y1、Y7 关闭）；Antigravity gemini-4-hydrogen-xhigh（patch is incorrect 0.95；Y4、Y6、Y7 关闭，“极小值同时覆盖两个确定根”三类构型通过）；CodeRabbit CLI（committed，base cbb9284，`review_completed`，1 条 major，为测试语言断言）。
  - **阻断**：Z1、Z2（r6 引入）：p=2500、仅 3–4 个采样点时，闭区间端点接触被当作相交，加上区间外回退点取整个初始宽度，宽极小值把相邻区间的二重根并掉且不警告。Z3：p=16 小尺度（区间 < 1e-5）上 SciPy 绝对 xatol=1e-5 几乎不精化，r6 的半径覆盖整个小区间；n=2 构造例相对 cbb9284 回归，默认采样下各版本都丢二重根（main 同）。
  - 同批：Z4 告警窗口舍入少覆盖一步（单元级）、Z5/Z6 测试缺口、Z7 测试语言断言加固（CodeRabbit 关切按证据驳回：超时文字为中英双语）。台账：Z8。
  - 用户授权的第 6 轮已用完 → 交用户决定。
- **用户决定（2026-12-18）**：授权第 7 轮：修 Z1–Z3（取证区间改为开区间、SciPy 停止容差按搜索区间缩放、半径不超过搜索区间宽度）及 Z4–Z7；并在送复审前加**差分模糊测试**：随机解析根多项式覆盖 2–4 个采样点、p=16/40/2500、极小与极大尺度、重根与诱饵极小值，在 main、上一版、新版上各跑一遍，新版比 main 和上一版都差的例子必须为零才送复审。
- **差分模糊测试发现的分支回归（Z9）**：随机解析根多项式中 55 例 main 返回结果而分支报错，几乎都含三重根；42 例在 e628846 正常、自第 1 轮修复 cc07d4f 起报错（归一化 Anderson、tol=100·eps 在奇数重根上卡住，整次扫描报错）。main 在其中多为漏根或多报根，仅 2 例完全正确。协调者决定并入第 7 轮：括号求根失败时在变号区间上二分兜底，不让单个括号失败导致整次扫描报错。
- **差分模糊测试闸门**（`_fd-tools/fuzz/fuzz_scan.py`，种子 20261218，1000 例：随机 600、p=2500 160、A 组 120“p=2500 少采样点 + 贴采样点的根 + 诱饵极小值”、B 组 120“p=16 微小区间二重根”；对照解析根评分）：G1（新版比上一版差）=0 且 G2（main 完全正确而新版不正确）=0 才送复审。第 6 轮版本相对第 5 轮为 G1=4、G2=4（794、825、834、901 号，即 Z1–Z3 类），证明工具能抓到这类回归；前两版生成器（纯随机）抓不到，已记录。
- **第 7 轮求根任务**交 Codex gpt-6.3-astra xhigh：开区间取证（Z1、Z2）、SciPy xatol 按搜索区间缩放且半径不超过区间宽（Z3）、告警窗口放宽（Z4）、括号求根失败时二分兜底（Z9）、Z6 计数测试；以模糊测试闸门为硬验收。
- **补修第 7 轮验收与合并**（基于 0649159）：
  - misc（协调者，Z5、Z7）ffaf6f1：线程自报超时路径测试固定（停 GUI 定时器、断言恰一次 `unavailable` 含超时文字；关掉线程超时判断即失败）；超时文字断言接受任一语言。合并 653878c。
  - root（Codex gpt-6.3-astra xhigh）Z1/Z2/Z3/Z4/Z6/Z9：协调者独立重跑差分模糊闸门（1000 例）**G1=0、G2=0**，报错 283→64，改善 297 例，完全正确 344→474；`rr3`–`rr6` 探针与上一版相同或更好；精度 13/13；R5 随机测试恢复 2 个原排除样本。验收 864 passed；c14c4ea，合并 7cc1db6。fr7-* 已删。
- **第 7 轮合并后全量的间歇失败（main 既有，已修）**：`test_pdf_preview_raster_backend.py::test_raster_backend_ui_updates_on_main_thread` 在三次全量中都失败于同一工作进程。根因：pytest-qt 测试结束时对窗口 `close()`、`deleteLater()` 后只调 `processEvents()`（不处理延迟删除），一个工作进程里积压约 300 个隐藏主窗口、约 35 万控件，后续第一次转事件循环耗时 7–8 s，超过该测试 5 s 的等待。main 506b9c3 按同一顺序复现。修复：`tests/conftest.py` 自动 fixture 在每个测试后处理延迟删除（新增回归测试先红后绿）；该顺序回放 2/2 通过。另：单进程回放脚本早期缺 `__main__` 保护，曾造成误导性的 output_inversion 失败与错误的二分结论，已更正并在进度中记录。
- **第 7 轮合并后全量**（091abba + 台账）：**5614 passed / 9 skipped / 0 failed**；ruff、mypy 97、wheel 冒烟通过（4 进程 279 s，较修复前快约 50 s）。
- **复审 r7 启动**：范围 `0649159..027b980`（含 conftest 延迟删除修复 Q1）；Codex gpt-6.3-astra max、Antigravity gemini-4-hydrogen-xhigh、CodeRabbit CLI（committed，base 0649159）。
- **复审 r7 结果**（范围 `0649159..2d70dee`；证据 `_fd-tools/final/rr7/findings_r7.md`，探针 `rr7/probe_r7.py`）：
  - 审查方：Codex gpt-6.3-astra max（patch is incorrect 0.98；Z1/Z2/Z4/Z5/Z7 关闭，Z3/Z6/Z9/Q1 部分）；Antigravity gemini-4-hydrogen-xhigh（patch is incorrect 0.95；Z1–Z7 关闭，Z9/Q1 部分）；CodeRabbit CLI（committed，base 0649159，`review_completed`，1 条 minor）。
  - **阻断 8 项**（协调者均在 HEAD、r6、main 独立复现）：W1 brentq 未随极小值同步缩放 `xtol` 致重复根/挤掉真根（r7）；W2 二分命中偶重根提前返回静默丢弃变号奇重根（r7）；W3 二分把缩放后的极点误报为收敛根且括号未走 `scan_candidate_tolerance`（r7）；W4 二分预算按初始尺度计算导致小根提前截断（r7）；W5 `slack` 下限 `1` 在极小尺度退化为 $O(N\cdot M)$（r7）；W6 `xatol` 在 `[0,1e-321]` 下溢为零中断扫描丢精确根（r7）；W7 二分未检查端点零值与异号前提（r7）；W8 `test_qt_deferred_delete_hygiene.py` 跨测试全局耦合（r7）。
  - **同批修 2 项**：W9 `scan_refinement_warning` 英文回退阈值收紧至 `<= 95`（防 301 字符越界）；W10 收紧 `test_fd_final_r7_root.py` 微小区间精度断言。
  - **驳回 1 项**：D1 诱饵极小值（精确残差均低于默认容差；缩放到 `[0,1]` 后 main/r6/HEAD 返回相同结果）。
  - 信息性注记：`_flush_deferred_qt_deletes` 移至 `_isolate_qt_user_state` 之后并做有界循环以清理链式 `deleteLater()`。
- **第 8 轮启动**：按用户指示继续沿用原工作流（后续复审 Codex 腿改用 `gpt-6.3-astra --effort persistent`；本地三路复审通过后推送分支并开 PR，触发 Greptile / CodeRabbit / Codex 云端审查，三者至少一个完成）。两个隔离 worktree：`fr8-qtflush`（W8 + teardown 顺序/链式清理）与 `fr8-root`（W1–W7、W9–W10，Codex gpt-6.3-astra xhigh 实现，以差分模糊闸门 G1=G2=0 为硬验收）。
- **补修第 8 轮验收与合并**（基于 `aa0733a`）：
  - `fr8-qtflush`（`c0fc968`，合并 `2de2bbd`）：`_flush_deferred_qt_deletes` 改为依赖 `_isolate_qt_user_state`（`--setup-plan` 确认 teardown 顺序：`qtbot` → `_flush_deferred_qt_deletes` → `_isolate_qt_user_state` → `monkeypatch`）并做 3 轮有界 `sendPostedEvents` 清理链式 `deleteLater()`；`test_qt_deferred_delete_hygiene.py` 改为自包含单测试 + 模块级 teardown fixture（无 flush 与单次 flush 负向验证均失败）。
  - `fr8-pyside612`（`8e54b80`，合并 `c7f808e`）：远端 `cinbao-mac`（PySide6 6.12.1）暴露 `app_desktop/formula_preview.py:600` 仅捕获 `ValueError` 而 PySide6 6.12 抛 `TypeError`；改为 `except (TypeError, ValueError):` 并新增 `tests/test_fd_final_r8_pyside612.py`（RED 2 failed → GREEN `128 passed` 含 `test_workspace_controller.py`）。
  - `fr8-root`（`a5f3223`，合并 `5901e22`）：Codex `gpt-6.3-astra xhigh` 实现 W1–W7、W9–W10；协调者补修 `brentq_scan_bracket` 端点残差改善检查（防显式容差下极点误报）、`bisect_scan_bracket` 非有限中点立即报错（防空跑 10000 步，`calls` 10003→3），以及 `cast(mp.mpf, ...)` 适配 `mypy 2.5.0`。`solver.py` 1115 行（≤1116）、`residuals.py` 361 行。独立 1000 例差分模糊闸门（`r8.jsonl`）：`main` 1173/353/323/263、`r7` 633/16/142/64、`r8` 602/16/35/46、`improvements vs prev=18`、**G1=0、G2=0**；7 个探针与 13/13 精度通过；远端 `cinbao-mac` 求根/L3 454 passed、ruff/mypy 97/守卫 6 passed。三个 `fr8-*` worktree 均已删除。
- **第 8 轮合并后全量（`ssh cinbao-mac`，用户要求远端测试、不在本地测试）**（`5901e22`，arm64 macOS 26.5.2，Python 3.13.18，PySide6 6.12.1，mypy 2.5.0，ruff 0.17.8，无 TeX）：
  - 全量 pytest（`-n 4 --timeout=300 --timeout-method=thread`）：**5535 passed / 122 skipped / 0 failed**（210.63 s；122 skipped 含无 TeX/Poppler/GS 环境的 E2E 跳过）。
  - `ruff check .` 通过；`mypy shared fitting extrapolation_methods datalab_latex`（97 文件）通过；`uv lock --check` 通过；wheel 隔离安装冒烟（离线复用 uv 缓存 venv，8 必选成员、9 包安装路径、6 Web 路由、CLI `datalab batch`、`import app_desktop.window`）通过。
- **复审 r8 结果**（范围 `aa0733a..620cfcd`；证据 `_fd-tools/final/rr8/findings_r8.md`）：
  - 审查方：Codex `gpt-6.3-astra --effort persistent`（patch is incorrect 0.99；753 s）、Antigravity `gemini-4-hydrogen-xhigh`（patch is incorrect 0.95；550 s）、CodeRabbit CLI（`review_completed`，2 major，11 文件）。W1/W5/W8/W9/W10/P612/M25/D1 全部关闭；p=16–60（135/135 与 270/270）及三个历史反例通过。
  - 在远端 `cinbao-mac` 独立复现确认 10 项（阻断 F1–F7：窄区间无下限 `local_tolerance` 误拒光滑根、偶重根续搜仍接受极点、剩余变号极点异常丢弃已确认精确根、主路径 `brentq`/`anderson` 绕过偶重根延续、端点尺度检查误拒 π、跨零括号空跑 10003 步、1-ULP 括号误报极点；同批 F8–F10：`bisect_scan_bracket` 有限坐标校验、次正规回退后端标记 `mpmath`、float64 `xatol/3` 与函数值下溢准入）。
- **第 9 轮启动**：在隔离 worktree `fr9-root` 直接按第一性原理实现 F1–F10（全部新逻辑放 `root_solving/residuals.py`，`solver.py` 保持 ≤1115 行），全部测试/探针/1000 例差分模糊闸门均在 `ssh cinbao-mac` 上执行。
- **补修第 9 轮验收与合并**（基于 `e80b619`；报告 `reports/final-r9-root.md`）：
  - `fr9-root`（`ca533a5`，合并 `b549f56`）：F1–F10 全部修复并已在 `cinbao-mac` 验证（RED 28/30 failed → GREEN R8+R9 `60 passed`；`p=16..60` 135/135；7 探针全部通过；`solver.py` 降至 **1106 行**，`residuals.py` 536 行）。
  - 差分模糊测试闸门（`cinbao-mac`，`--jobs 6`，393.1 s；拉回 `_fd-tools/fuzz/out/r9.jsonl`）：`main` `1173/353/323/263`、`r8` `602/16/35/46`、`r9` `600/16/35/46`、`improvements vs prev=2`、**G1=0、G2=0**。
  - 全量验证（`ssh cinbao-mac`，`b549f56`，无 TeX）：pytest `-n 4` **5565 passed / 122 skipped / 0 failed**（201.92 s），`ruff check .`、`mypy`（97 文件）、`uv lock --check`、离线缓存隔离 venv wheel 冒烟全部通过。`fr9-root` worktree 已删除。
- **复审 r9 结果**（范围 `e80b619..d6006e6`；证据 `_fd-tools/final/rr9/findings_r9.md`）：
  - 审查方（均 `rc=0`）：Codex `gpt-6.3-astra --effort persistent`（754 s，`patch is incorrect` 0.98，10 条：5×P3、3×P2、2×P1）、Antigravity `gemini-4-hydrogen-xhigh`（458 s，`patch is incorrect` 0.95，8 条：2×P3、4×P2、2×P1 + 1×P0）、CodeRabbit CLI（385 s，`review_completed`，4 major）。
  - 远端 `ssh cinbao-private`（`residuals.py`/`solver.py` SHA-256 与本地 `d6006e6` 一致）逐项复现确认 11 项（R9-1 非对称阶跃漏判并导致 F3 丢根、R9-2 边缘极点/阶跃漏判与 `brentq` 粗宽度误杀陡峭连续根、R9-3 精确零点续搜探针异常丢根、R9-4 F6 跨零预探测在非零/除零时改变二分路径、R9-5 F1 封顶容差传 `None` 跳过二分回退、R9-6 `anderson` 近偶重根提前停机及 `_remaining_sign_change` 非对称/宽括号漏根、R9-7 `_float64_usable` 放行次正规探针进入 `bounded_scan_minimum`、R9-8 连续间断警告/错误文本线性膨胀、R9-9 精确命中后 `_remaining_sign_change` 无独立预算、R9-10 混合路径截断与废弃极小值后端误标及 `_discontinuity_error` 中文段混入英文前缀、R9-11 测试注释与报告措辞）。
- **第 10 轮启动**：在隔离 worktree `fr10-root`（分支 `fd/final-r10-root`）按第一性原理修复 R9-1–R9-11（全部辅助逻辑放 `root_solving/residuals.py`，`solver.py` 保持 ≤1116 行），全部测试/探针/1000 例差分模糊闸门均在 `ssh cinbao-mac`（回退 `cinbao-private`）执行。
- **补修第 10 轮验收与合并**（基于 `fca6bc8`；报告 `reports/final-r10-root.md`）：
  - `fr10-root`（`017ad09`，合并 `7e9b25e`）：R9-1–R9-11 全部修复（RED 28/28 failed → GREEN 135 passed / 2 skipped；`p=16..60` 135/135；7 探针全部通过；`solver.py` **1112 行**，`residuals.py` **789 行**）。`fr10-root` worktree 已删除。
  - 差分模糊测试闸门（`cinbao-mac`，`--jobs 6`，398.4 s；拉回 `_fd-tools/fuzz/out/r10.jsonl`）：`main` `1173/353/323/263`、`r9` `600/16/35/46`、`r10` **`563/8/35/28`**、`improvements vs prev=36`、**G1=0、G2=0**。
  - 合并后首次全量捕获 4 项（`822fb2e` 修复）：`test_phase0_precision_guardrails`（`_micro_bisect_classify` 的 `mp.workdps` 改为 `precision_guard`），及 `test_fd_final_r4_root.py` 3 个旧用例（因 R10 已让 `1e6*(x**2-33)` 在 `p=17` 精确收敛 `residual_norm == 0`，补桩保留 R4 契约验证，并在 R10 新增未打桩精确收敛回归）。同步收紧 `_remaining_sign_change`（亚 ULP / `exhausted` 判定）并在跳过精确零点时更新 `orig_left, orig_right = remaining`。
  - 最终全量验证（`ssh cinbao-mac`，`822fb2e`，`PATH` 含 `/opt/homebrew/bin`，无 TeX）：pytest `-n 4 --timeout=300 --timeout-method=thread` **5593 passed / 124 skipped / 0 failed**（193.13 s），`ruff check .`、`mypy`（97 文件）、`uv lock --check`（84 包）、离线缓存隔离 venv wheel 冒烟（9 包、8 必选成员、6/6 Web 路由 + 文档、CLI `datalab batch`、`import app_desktop.window`）、`probe_root_accuracy.py`（13/13，病态缩放 `1.19e-81`）、`probe_r7.py` 全部通过。
- **复审 r10 结果**（范围 `fca6bc8..42664c7`；证据 `_fd-tools/final/rr10/findings_r10.md`）：
  - Antigravity `gemini-4-hydrogen-xhigh`（859 s，`rc=0`）：**R9-1–R9-11 全部 11 项已关闭**；另提 2 项 P2（其中 `AGY-P2-2` 实测已由除零拒绝）及 2 项 P1。
  - Codex `gpt-6.3-astra --effort persistent`（960 s，`rc=0`）：`patch is incorrect`（0.98），4 项关闭 / 7 项部分，15 条发现（6×P3、4×P2、5×P1，多数为针对探针步长/原点策略构造的白盒对抗表达式；`CX-P2-3` 实测 `0.125 s` 已拒收）。
  - CodeRabbit CLI：连续 2 次遭遇服务端 `TRPCWebSocketClosedError`（3m46s / 1m39s）；未静默豁免，转由 PR 提交后的 GitHub 云端审查兜底。
- **用户决定（2026-12-31，Option 1）与收口补丁**（`981ea83` + mypy 类型修复 `28a08b4`）：
  - 仅修复 4 项轻量确定小问题（不扩新启发式）：① `_micro_bisect_classify` 升精度两端同号返回 `"discontinuity"`；② `solver.py` 增 `bracket_backends` 回退避免仅剩无后端 `exact_sample` 时误标 `scipy`；③ `_remaining_sign_change` 防 `max_steps=1` 除零；④ 对齐 `test_r9_4` 单根表达式、补 3 项单测、修正 `final-r9-root.md`/`final-r10-root.md` 措辞与行数统计。`residuals.py` **790 行**（≤800），`solver.py` **1115 行**（≤1116）。
  - 远端 `cinbao-mac` 验证：`981ea83` 全量 pytest **5596 passed / 124 skipped / 0 failed**（187.51 s），定向测试 160 passed / 2 skipped，`probe_root_accuracy.py` 13/13（病态缩放 `1.19e-81`）、`probe_r7.py` 通过；`28a08b4`（`returned_backends` 补 `str(...)`）后 `ruff check .`、`mypy`（97 文件 0 错误）、`uv lock --check`（84 包）及 R10/严格类型/行数守卫（37 passed / 2 skipped）全部通过。
  - **PR 阶段**：推送 `fix/full-debug-20261011` 至 `origin`（不动 `main`）并开非草稿 PR，触发 Greptile / CodeRabbit / Codex 云端审查及 GitHub Actions CI。
