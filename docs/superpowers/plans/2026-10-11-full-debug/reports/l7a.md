# L7a 报告
状态：DONE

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
