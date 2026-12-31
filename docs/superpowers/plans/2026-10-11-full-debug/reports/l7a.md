# L7a 报告
状态：BLOCKED（第 2 轮修复及完整公式测试已通过；lane 全绿验收仍被字体、sandbox 缓存写入阻塞，详见第 2 轮）

## 条目
| ID | 结果 | 根因（1–2 句） | 修复摘要 | 新测试（文件::名称） | RED 失败摘要 |
|---|---|---|---|---|---|
| L7a-1 | FIXED | `format_formula_latex` 原先把用户公式交给 SymPy `parse_expr`，该路径会动态解析 Python 表达式。 | 改用 tokenizer 驱动的纯语法树转换器，严格限制数字、标识符、算术/幂运算、一元运算和白名单函数；拒绝字符串、属性、下标、lambda、关键字参数及未知函数，并返回双语 `ValueError`。预览 API 保留既有 CJK/宽字符和模型符号预览行为。 | `tests/test_fd_l7a_render_hardening.py::test_format_formula_latex_uses_no_dynamic_python_evaluation`；`::test_format_formula_latex_rejects_non_whitelisted_syntax_with_bilingual_error` | 初次运行 1 个动态调用测试与 5 个非法语法参数均失败：旧实现输出未映射公式或不抛异常；计数器也会观察到旧动态解析路径。 |
| L7a-2 | FIXED | 渲染服务和轻量导出器各自维护不完整的函数映射，特殊函数会按普通标识符输出。 | 新增由表达式注册表白名单驱动的 `FUNCTION_LATEX_MAP`，渲染服务与导出器共同使用；补齐 Erf/Zeta/Gamma/BesselJ/BesselY/PolyLog/Hyp0f1/1f1/2f1/Log10/Power 等映射，并对 Bessel、PolyLog、Power 做结构化输出。 | `tests/test_fd_l7a_render_hardening.py::test_special_function_mapping_covers_expression_engine_allowlist` | 初次运行因缺少 `FUNCTION_LATEX_MAP` 导入而失败，且特殊函数没有一致映射；修复后白名单覆盖和代表性输出均通过。 |
| L7a-3 | FIXED | 临时 TeX 文件名直接拼接 `label`，空格会破坏引擎输出文件名；进程环境未启用 kpathsea paranoid 模式；错误摘要混入 `!` 后续日志。 | 临时目录固定使用 `document.tex`；设置 `openin_any=p`、`openout_any=p`、`shell_escape=f`，移除 `TEXMFOUTPUT`，并把 LuaTeX 缓存根目录放入隔离临时目录；错误摘要仅返回首个 `!` 行。 | `tests/test_fd_l7a_render_hardening.py::test_compile_latex_safe_uses_fixed_name_and_paranoid_environment`；`::test_compile_latex_safe_labels_stay_metadata_only`；`::test_extract_latex_error_returns_only_error_lines` | 初次运行固定文件名/环境测试失败（未传 `env`），错误摘要测试失败（返回了后续上下文），基线测试也在 lualatex 空格 label 处失败。 |

## 动态求值调用审计

- `datalab_latex/formula_render_service.py`：原 `parse_expr` 已移除；`format_formula_latex` 不调用 `sympify`/`parse_expr`/`eval`/`exec`/`compile`。
- `fitting/constraints.py:333`：输入来自拟合约束字符串；调用前执行 `_validate_constraint_ast`，仅允许 `_SAFE_MATH_FUNCS`，`global_dict` 的 `__builtins__` 为空，保留受限 SymPy 解析。
- `shared/symbolic_math.py:124`：输入来自符号公式；调用前执行 `_validate_symbolic_ast`，使用受限 `SYMPY_GLOBALS`（空 builtins），保留受限 SymPy 解析。
- `fitting/output_inversion.py:433`：输入是内部生成的 SymPy `srepr` 载荷；先执行 `_validate_srepr_ast` 和构造器白名单校验，再以 `eval(payload, {"__builtins__": {}}, ...)` 反序列化，保留并记录为受限内部格式路径。
- 其余 `exec()` 命中为 Qt 事件循环，`compile()` 命中为正则表达式编译，不接收用户公式字符串。

## 提交
- 未提交，由协调者提交
- L7a-1：`datalab_latex/formula_render_service.py`、`shared/formula_latex_export.py`、`tests/test_fd_l7a_render_hardening.py`
- L7a-2：`shared/formula_latex_export.py`、`datalab_latex/formula_render_service.py`、`tests/test_fd_l7a_render_hardening.py`
- L7a-3：`app_web/latex_security.py`、`tests/test_fd_l7a_render_hardening.py`

## 验证
- `$PY -m pytest -q -p no:cacheprovider tests/test_fd_l7a_*.py` → `11 passed`
- `rg -l 'formula_render_service|formula_latex_export|latex_security' tests --glob '*.py' | xargs $PY -m pytest -q -p no:cacheprovider -n 2` → `381 passed`
- `$PY -m pytest -q -p no:cacheprovider tests/test_latex_compile_e2e.py` → `3 passed`
- `$PY -m ruff check datalab_latex/formula_render_service.py shared/formula_latex_export.py app_web/latex_security.py tests/test_fd_l7a_render_hardening.py` → `All checks passed`
- `$PY -m mypy shared fitting extrapolation_methods datalab_latex` → `Success: no issues found in 92 source files`
- `git diff --check` → 通过；`git status --short` 仅含本 lane 的 3 个生产文件、1 个测试文件和本 lane 报告。

## 已有测试改动
- 无。

## 越界修改
- 无。

## 风险与遗留
- 桌面端 `app_desktop/window_latex_compile_mixin.py` 使用独立 worker/subprocess 编译路径，不复用 `app_web.latex_security.compile_latex_safe`；本 lane 未修改桌面路径。
- MiKTeX（Windows）对 `openin_any`、`openout_any`、`shell_escape` 的支持和变量语义与 TeX Live/kpathsea 不完全相同；本实现保留 `-no-shell-escape`，但 Windows 端仍需按 MiKTeX 的沙箱策略另行验证。

## 审查修复第 1 轮

本节替代上文第一轮实现中关于 tokenizer/独立解析器的结论。改动只保留在 `fd/l7a-render-hardening` 工作区，不提交；开始时 HEAD 为 `456d7f3`，工作区干净。协调者指定的设计优先于旧计划中的提交要求。

### 问题、修复与 RED

| 问题 | 修复 | 测试与 RED 摘要 |
|---|---|---|
| 第二套 `_FormulaParser` 违反单引擎规则；格式化器接受集与引擎不同 | 删除 tokenizer parser；`expression_to_latex` 调用引擎公开薄包装 `parse_validated_expression`，复用 `_parse_validated_expression` 返回的 AST 与规范化源码。源码核对发现该入口原先只有语法/复杂度检查，白名单位于运行时，故在引擎入口补静态白名单检查，并共用引擎函数/运算符表。 | `test_review_engine_and_formatter_accept_same_syntax`、`test_review_rejections_are_bilingual`；初始 RED 中 Unicode、下划线、取模、布尔/复数、小写函数、属性/非法节点等用例失败。合法数字基数遵从引擎；True/2j 双语拒绝。 |
| 科学计数法、数字分隔符、长小数语义/精度错误 | `ast.get_source_segment` 从规范化源码恢复数字；小数逐位保留，科学计数法为 `a \\times 10^{b}`，去 `_`；引擎接受的 hex/oct/bin 使用精确整数十进制值。 | `test_review_formula_semantics`；`1e-3*x`、`1_000*x`、`0x10+x` 等 RED；长小数测试原先即通过，保留防回归；另覆盖 `1.2300e+40`、`1e400`。 |
| CJK/下划线标识符拒绝，override 默认值提前求值 | AST Name 的 override 显式优先；默认保留 CJK、希腊字母/数字后缀并支持下划线下标。多级下标迭代构建，已有下标的 base 加组，避免 double-subscript。 | `test_review_identifier_overrides_precede_default_formatting`、`test_review_formatter_handles_long_subscript_identifier`、`test_review_identifier_numeric_suffix_and_subscript_compile_without_double_subscript`；override/CJK 首轮 RED，长名称与 `a1_b` 经独立审查补 RED 后修复。 |
| Power 符号、嵌套幂、复合底数括号错误 | `^`/`**`/Power 方括号/圆括号共用 `_render_power` 与 `_render_function`；复合、负号、已有幂、负数底数统一可见 `\\left(...\\right)`，指数统一 `{}`。 | `test_review_formula_semantics`；`Power(-x,2)`、`Power(x^2,3)`、`Power(a+b,2)` 等 RED。额外修复 `a*(b%c)` 丢 RHS 括号：独立 RED 后 GREEN。 |
| 特殊函数预览函数名消失/阶数错误/嵌套逗号截断 | 保留单一 `FUNCTION_LATEX_MAP`，结构化函数只在共享渲染函数实现；可解析的结构化调用走引擎 AST。预览回退先对源码按括号深度分参，再递归渲染，不再切已生成的 LaTeX。保留 CJK/宽字符、未知模型符号及输入语言边界。 | `test_review_preview_shares_structured_function_renderer`、`test_review_preview_fallback_splits_source_arguments_structurally`；Power、BesselJ 两种括号和嵌套 Log 均 RED。补 `Abs[f[x],2]` 配对与 Python/Mathematica 混合语法 RED 后修复；旧 CJK/宽字符/模型测试保留。 |
| 引擎允许的深 AST 在递归 renderer 栈溢出 | 将既有 `_render_node` 系列改为自底向上渲染已验证 AST，不增加解析器、不改全局递归限制。 | `test_review_formatter_handles_engine_accepted_depth`：350 项乘积引擎成功、formatter RecursionError 的 RED；修复后通过，审查者另验 390 项通过。 |
| 编译边界测试缺少真实父目录断言和污染环境前置条件 | 注入 `TEXMFOUTPUT` 再捕获子进程 env；真实编译临时目录置于测试自建父目录，运行时检查父目录只有工作目录，退出后无新增文件；两种 label 保留 PDF 断言。 | 增强既有 `test_compile_latex_safe_uses_fixed_name_and_paranoid_environment`、`test_compile_latex_safe_labels_stay_metadata_only`；现有生产加固已满足，增强测试直接 GREEN，本轮无需修改 `app_web/latex_security.py`。 |

首次新增/增强测试运行：`46 failed, 30 passed`。独立审查补充 RED：取模/AST 深度 `2 failed`；长下标/Abs 预览 `2 failed, 1 passed`；数字后缀+下标 `1 failed`；混合语言边界 `2 failed`。最终 lane 新测试 `84 passed`。未删测试、未添加 skip/xfail。

### 动态调用计数的必要澄清

用户指定的 `ast.parse` 在 CPython 3.13 内部调用 `builtins.compile(..., PyCF_ONLY_AST)`；因此“调用 ast.parse”与“所有 compile 调用计数都为 0”不可同时字面满足。已在工作中明确告知：测试先清空引擎缓存，单独断言两个 AST-only compile 调用，同时保留 `eval=0 / exec=0 / 可执行代码 compile=0`。没有借预热缓存、隐藏 compile 别名或修改内建函数来伪造零调用。AST-only 只生成语法树，不执行公式。未改动其他既有受限符号计算路径。

一致性测试验证的是本轮指定的语法接受范围，变量均给定且取正常数值；格式化不执行函数，不能也不尝试验证数值域、变量绑定或函数运行时错误（如除零）。

### 已有测试改动（逐项）

- `tests/test_fd_l7a_render_hardening.py::test_format_formula_latex_uses_no_dynamic_python_evaluation`：冷缓存、区分 AST-only 和可执行编译；编译 env/目录测试按上表增强。
- `tests/test_formula_latex_export.py::test_ast_export_renders_structured_fraction_with_grouped_denominator_and_greek`、`::test_ast_export_preserves_precedence_and_associativity`（两个参数）、`::test_ast_export_accepts_trusted_name_latex_overrides_without_flattening_tree`、`::test_ast_export_handles_unary_nested_powers_common_functions_and_constants`：精确期望更新为本轮要求的可见幂底数括号，数值/结构断言保留。
- `tests/test_formula_render_service.py::test_sympy_formatter_still_renders_ordinary_lowercase_formula` → `::test_sympy_formatter_uses_compute_engine_function_case_rules`：改为双语拒绝小写，并正向断言大写 Sin 输出。
- `tests/test_expression_registry.py::test_latex_engine_is_a_shim_over_the_shared_engine`：成功渲染样例改用引擎合法的 `Sin`；引擎对象同一性和 shared passthrough 断言保留。
- `tests/test_expression_compile_cache.py::test_compiled_evaluator_still_blocks_attribute_access`：拒绝发生在统一解析入口，改为在 `compile_expression` 调用时断言双语 ValueError，而不是等到求值。
- `tests/test_expression_engine_latex_manual_formatter.py::test_manual_latex_formatter_uses_standard_abs_bars`、`::test_latex_formatter_uses_sympy_for_nested_fraction_output`（更名 `uses_ast`）：用合法的 Abs/Sqrt，原绝对值和分式结构断言不变。
- `tests/test_formula_export.py::test_formula_export_dto_canonicalizes_datalab_formula`：更新幂括号精确期望；`::test_formula_export_uses_same_registry_normalization_across_supported_sources`：Python 语法样例使用引擎接受的 Sqrt/Exp；`::test_formula_export_rejects_unsafe_underscore_identifiers_for_literal_fallback` → `::test_formula_export_renders_engine_accepted_underscore_identifiers`：旧拒绝契约与本轮接受所有引擎标识符的设计冲突，改精确检查 `x_{}` / `a_{b_{c}}` 及成功 DTO。
- `tests/test_app_web_fitting_latex.py::test_generate_fitting_latex_adds_canonical_formula_and_keeps_model_label`：更新幂括号；`::test_generate_fitting_latex_uses_safe_literal_formula_fallback`（更名 `uses_safe_formula_output`）：仅 a_b_c 期望改为结构化下标，仍禁止原始双下标；`::test_generate_fitting_latex_literal_fallback_with_invalid_subscripts_compiles`（更名 `structured_subscripts_compile`）：更新该期望，保留真实 PDF 编译断言。
- `tests/test_app_web_extrapolation_latex.py::test_render_extrapolation_latex_adds_custom_formula_summary`：更新幂括号精确期望。
- `tests/test_latex_compile_e2e.py`、`tests/test_latex_option_matrix.py` 未修改。

### 越界修改与审查

- `shared/expression_engine.py`：按本轮明确授权新增公开薄包装；为真正实现“返回经白名单校验的 AST”，在唯一引擎解析入口补静态校验，函数/运算符集合复用现有表。求值阶段的既有防御保留。
- 上列非 `test_fd_l7a_*` 测试：仅修正与本轮明确设计冲突的断言，未削弱安全/PDF 断言。
- Python 审查与最终 code review 串行执行；所有采纳发现均由主代理复现、补 RED、修复。最终只读审查 APPROVE；测试验收由主代理独立执行。

### 验证与环境限制

- 环境：`PY=/Users/fanghao/miniconda3/bin/python`，`QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1`；所有 pytest 使用 `-p no:cacheprovider`，并行命令均 `-n 2`。
- `tests/test_fd_l7a_render_hardening.py` → **84 passed**。
- 单独执行 `tests/test_latex_compile_e2e.py` → **3 passed in 94.69s**，原测试未修改；包括所有已发现本地引擎的统计编译回归。
- 额外广泛检查：`rg --files tests | rg '(formula|latex|expression|uncertainty)' | xargs env QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 $PY -m pytest -q -p no:cacheprovider -n 2` → **642 passed / 6 failed in 270.89s**。失败全部属于 `tests/test_latex_option_matrix.py::test_gui_generated_latex_options_compile`：`caption=中文标题, module=root_solving, group_size ∈ {0,3,4}, use_dcolumn ∈ {False,True}` 六种组合。共同错误为 `Package fontspec Error: The font "STHeiti" cannot be found`，日志定位用户 TeX 树的 `ctex-fontset-macold.def`。这是额外桌面编译矩阵的环境限制，不能报告为全绿；未修改矩阵测试、root writer、TeX/font 配置，也未安装字体。
- 最终修改 Python 文件 ruff → **All checks passed**；mypy → **Success: no issues found in 92 source files**；`git diff --check` → 通过。
- lane 验收脚本的日志 tee 使用 `/dev/fd/62`，当前 sandbox 报 `Operation not permitted`。脚本继续执行测试/静态检查；必须以实际 pytest 摘要/rc 为准，不能以脚本末尾 git status 的退出 0 冒充测试通过。一次长运行返回 pytest rc=1 但无诊断摘要（期间发送过中断），因此不计作通过，已重新执行原脚本。

- 完整 `accept_lane.sh l7a` 已按用户指定命令实际运行；为排除默认 60 s 的已知基础设施超时，重跑仅通过 `PYTEST_ADDOPTS='-o timeout=300'` 提高 pytest-timeout 上限，不改项目配置。结果：**526 passed / 1 failed in 332.02s**；唯一失败仍为 `tests/test_release_import_hygiene.py::test_release_import_hygiene_current_tracked_python_imports_are_clean`，其 `git cat-file --batch` 子进程在 xdist 下超过 300 s。该测试独立执行 **1 passed in 3.00s**。lane 测试本身、ruff、mypy 均已完成；验收脚本因此不能达到 0 failed，报告状态保留 `DONE_WITH_CONCERNS`。

## 审查修复第 2 轮

本轮起点为 `fd/l7a-render-hardening@395f0bd`（第 1 轮提交 `3067f2c` / `395f0bd`），工作区初始干净。保留已确认的单引擎 `parse_validated_expression` → AST renderer 设计。遵照本轮要求，不提交、不 stash/reset/clean/切换分支。

### 修复、测试与 RED

以下测试均位于 `tests/test_fd_l7a_render_hardening.py`。

| 问题 | 修复与结果 | 测试名 | RED 摘要 |
|---|---|---|---|
| Important：错误元数被格式化/编译接受 | 在引擎 `_validate_expression_ast` 按显式 `_FUNCTION_ARITIES` 校验位置参数数目，错误统一为双语 `ValueError`；计算、编译和严格格式化共用此入口。表与实际 mpmath 可调用对象一致，包含 Log/Ln 1–2、Zeta 1–4、BesselJ/Y 2–3、Airy 1–2；PolyLog/BesselY 的包装签名为 `*args`，已核对底层函数定义。 | `test_round2_wrong_arity_is_rejected_before_evaluation`；`test_round2_all_function_arity_boundaries_are_bilingual`；`test_round2_all_function_arities_preserve_evaluation` | **73 failed / 29 passed**：求值泄漏 `TypeError`，编译/格式化未抛错。指定 5 个例子分别覆盖 3 个入口；另遍历全部 29 个白名单函数，检查两侧非法边界和全部 37 种合法位置参数数目。合法用例逐项与真实 callable 计算结果精确比较。修复后 **102 passed**。 |
| Important：预览依赖特殊函数正则门槛 | 在 `_source_to_latex` 的 DataLab 顶层源码入口先尝试共享引擎解析和渲染，失败再进入原字符串转换。其他输入语言和回退片段沿用原流程。 | `test_round2_preview_matches_strict_formatter` | **2 failed / 2 passed**：`1e-3*x` 得到 `1e-3\cdot x`；`x^2^3` 得到 `x^{2}^{3}`；添加 BesselJ 的两个对照原先即通过。修复后四例均与严格格式化的精确期望一致；既有预览测试全部通过。 |
| Minor：双参数 Log 记号错误 | 实测 `safe_eval("Log[8,2]", {}) == 3`；在共享 `_render_function` 中将 Log/Ln 的第二个参数作底，输出 `\log_{2}\left(8\right)`，同时作用于 AST 和回退预览。 | `test_round2_two_argument_log_uses_engine_base_order`；既有 `test_review_preview_shares_structured_function_renderer`、`test_review_preview_fallback_splits_source_arguments_structurally` | **7 failed / 5 passed**：Log/Ln 两种括号和嵌套/回退预览仍显示错误的 `\ln(8,2)`。先改正旧期望并确认失败，再修改生产代码。 |

首次将 AST 尝试扩展到递归字符串转换器时，2 个其他语言的既有输出测试失败；据此将改动收窄至 DataLab 顶层入口，未修改这些测试。最终定向测试 `tests/test_fd_l7a_render_hardening.py tests/test_formula_render_service.py`：**242 passed in 12.59s**。

完整验收进一步发现两类预览兼容问题，均保留原测试并完成 RED→GREEN：

- `tests/test_app_web_formula_resources_baseline.py::test_web_formula_preview_api_stays_metadata_only_and_qt_free_in_clean_process`：小写 `sqrt(x)` 被引擎拒绝前加载了 mpmath，违反该回退入口的轻量导入约定。单独 RED **1 failed**；复用 `shared.expression_registry.detect_lowercase_allowed_function_calls` 识别引擎已确定拒绝的其他语法调用，保留原回退路径。修复后原测试通过；合法 DataLab 公式仍统一交给引擎。
- `tests/test_formula_preview_rendering.py` 中 `test_power_conversion_stops_before_following_addition_terms`、`test_caret_power_conversion_stops_before_following_addition_terms`、`test_signed_power_conversion_stops_before_following_symbol_terms`：AST 输出插入的空格改变了既有 mathtext 字符串。保留三项旧测试，在 mathtext 的非 text-span 区域恢复紧凑加减号间距，`latex` 字段仍与严格 AST 格式化完全一致。新增 `test_round2_mathtext_compacts_operators_without_changing_text_spans` 防止误改 `\\text{...}` 内有意义的空格；合计 RED **4 failed**。
- 最终定向验证四个文件（lane、formula_render_service、formula_preview_rendering、app_web_formula_resources_baseline）：**269 passed in 12.24s**。对应日志：`/private/tmp/l7a-round2-final-focused.log`；额外 RED：`/private/tmp/l7a-round2-import-red.log`、`/private/tmp/l7a-round2-mathtext-red.log`。

RED 原始输出保存在 `/private/tmp/l7a-round2-arity-red.log`、`/private/tmp/l7a-round2-preview-red.log`、`/private/tmp/l7a-round2-log-red.log`；最终定向输出为 `/private/tmp/l7a-round2-focused-green.log`（均为本机临时证据，不纳入 Git）。

### 已有测试改动

- `test_review_preview_shares_structured_function_renderer`：嵌套 `BesselJ[Log[8,2],x]` 期望由 `\ln(8,2)` 改为以 2 为底的对数。
- `test_review_preview_fallback_splits_source_arguments_structurally`：两个未知模型函数回退样例的对数期望同步修正。分参、配对和结构断言保留。
- 其余已有测试未修改；未删除测试或添加 skip/xfail。

### 验证

- 环境：`PY=/Users/fanghao/miniconda3/bin/python`；`QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1`；pytest 均 `-p no:cacheprovider --timeout=300`，并行最多 `-n 2`。
- 最终定向测试：**269 passed**。
- 完整 mypy（`shared fitting extrapolation_methods datalab_latex`）：**Success: no issues found in 92 source files**；最终四个 Python 文件 ruff：**All checks passed**；`git diff --check` 通过。
- 原命令 `accept_lane.sh l7a`（`PYTEST_ADDOPTS=--timeout=300`）实际执行：默认比较分支选出 **233 个测试文件**，结果 **18 failed / 3386 passed / 7 skipped / 3 warnings in 880.40s**，`pytest rc=1`。脚本随后 ruff/mypy 均通过，末尾自身退出 0 不代表验收通过。sandbox 拒绝脚本 tee 的 `/dev/fd/62`，外层完整保留输出于 `/private/tmp/l7a-round2-accept.log`。本次验收发生在上述两个兼容补丁之前；四个相关失败已用未修改的原测试复验通过，但不得据此将整套 lane 结果改写成 0 failed。
- 指定全部公式相关测试首轮：**5 failed / 1193 passed / 1 skipped in 181.39s**（108 个文件）。其中 4 个为上述已修复的预览兼容问题；`tests/test_implicit_model.py::test_runner_recomputes_output_inversion_candidates_for_systematic_refits` 在并行运行中策略返回 `general` 而非带 inversion seed 的策略，单独重跑通过（与 Web 导入回归合跑 **2 passed in 1.04s**）。日志 `/private/tmp/l7a-round2-formulas.log`、`/private/tmp/l7a-round2-import-implicit.log`。
- **最终完整公式测试：1198 passed / 1 skipped / 2 warnings in 172.35s，退出码 0**；隐式拟合策略测试也在这次完整重跑中通过。日志 `/private/tmp/l7a-round2-formulas-final.log`。执行命令（bash）：`ls tests/test_*.py | grep -iE "fit|error_prop|uncert|extrap|root|formula|expression|model|symbolic|derivative|implicit|constraint|recipe|example" | xargs $PY -m pytest -q -p no:cacheprovider -n 2 --timeout=300`。两条 warning 均来自既有绘图测试对 log-scaled axis 的非正 xlim 警告。

### lane 验收阻塞与独立复验

- 字体：`tests/test_latex_option_matrix.py::test_gui_generated_latex_options_compile` 的中文标题 + root_solving + `group_size ∈ {0,3,4}` × `use_dcolumn ∈ {False,True}` 共 **6 项失败**。独立重跑 root_solving/group_size=0/use_dcolumn=False 的三种标题：**1 failed / 2 passed**，中文项明确报告用户 TeX 树 `ctex-fontset-macold.def` 的 `STHeiti` 字体不存在。与第 1 轮问题一致；没有安装字体或改写 TeX 配置。日志 `/private/tmp/l7a-round2-font-rerun.log`。
- 更新控制器：完整 lane 中 **7 项失败**；单独重跑整个文件时 Qt worker 测试通过，但下列 **6 项仍失败**，缓存锁路径 `/Users/fanghao/Library/Caches/DataLab/Updates/.update.lock` 被 sandbox 拒绝写入（`Operation not permitted`）：`test_manual_update_available_runs_download_and_launch`、`test_download_update_payload_error_warns_and_resets_idle`、`test_download_oserror_warns_and_resets_idle`、`test_download_runtime_error_warns_and_resets_idle`、`test_launch_failures_warn_and_reset_idle`、`test_launch_false_resets_idle_without_exit_or_warning`。没有改写 HOME、绕过 sandbox 或修改其他 lane 的测试/生产代码。
- 导入检查：`tests/test_release_import_hygiene.py::test_release_import_hygiene_current_tracked_python_imports_are_clean` 在完整验收和与更新控制器的串行复验中均于 `git cat-file --batch` 的 `subprocess.communicate` 写入阶段超出 **300 s**。该串行复验合计 **7 failed / 11 passed in 300.43s**，日志 `/private/tmp/l7a-round2-unrelated-rerun.log`。待其他测试完成后，以同一环境和 300 s 超时单独执行该节点（终端分配 PTY），结果 **1 passed in 2.52s，退出码 0**，日志 `/private/tmp/l7a-round2-hygiene-standalone.log`。超时复验已通过，具体负载/进程环境诱因未定，不改写此前失败记录。
- 当前不能宣称满足用户要求的两套验证均 0 failed；上述问题没有用 skip/xfail、删测试或换比较基线来规避。

### 最终审查与状态

- code-reviewer 和 Python 专项审查均未发现可操作问题；最后两处预览兼容补丁亦经 code-reviewer 复查，当前 diff 为 APPROVE。审查结论不替代主代理实际验证，也不表示完整 lane 验收通过。
- 本轮三项修复已完成，所有变更保留为未提交状态。完整公式验证为 0 failed；lane 原始验收并非 0 failed，独立复验后仍确认有 6 个字体用例和 6 个 sandbox 缓存锁用例受阻，因此整体状态为 **BLOCKED**。

### 改动文件与范围

- `shared/expression_engine.py`：元数表和验证；本轮用户明确授权的计算引擎改动。
- `datalab_latex/formula_render_service.py`：DataLab 预览优先共用 AST。
- `shared/formula_latex_export.py`：Log/Ln 双参数结构化记号。
- `tests/test_fd_l7a_render_hardening.py`：新增回归和修正错误对数期望。
- `docs/superpowers/plans/2026-10-11-full-debug/reports/l7a.md`：本节报告。
- 既有 Git 忽略的 `task_plan.md`、`findings.md`、`progress.md` 同步记录本轮进度，不纳入提交。
