# L7a 报告
状态：DONE_WITH_CONCERNS（审查修复代码已完成；额外编译矩阵存在本机字体阻塞，详见第 1 轮）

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
