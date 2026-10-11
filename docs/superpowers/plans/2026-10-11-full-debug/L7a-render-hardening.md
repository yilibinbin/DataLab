# L7a · 公式渲染与 LaTeX 编译加固

**目标：** 公式 → LaTeX 的转换不再经过任何动态求值；白名单特殊函数有正确的 LaTeX 写法；LaTeX 编译使用固定文件名并以最严格的 kpathsea 文件访问模式运行（同时修复基线唯一失败的测试）。

**测试纪律：** 只使用良性输入与测试自己创建的临时文件。不要编写或运行任何尝试读取系统文件、执行命令或绕过限制的演示代码；用“监视调用”和“检查子进程参数/环境”的方式验证加固是否生效。

## 文件所有权

- `datalab_latex/formula_render_service.py`、`datalab_latex/expression_engine.py`（导出部分）、`shared/formula_latex_export.py`
- 审计后确需修改的、对用户字符串调用 `sympify(` / `parse_expr(` / `eval(` / `exec(` 的生产代码位置（每处列入报告）
- `app_web/latex_security.py`
- 测试：`tests/test_fd_l7a_*.py`；基线失败测试 `tests/test_latex_compile_e2e.py` 必须在**不修改测试**的情况下通过

---

## 条目

### L7a-1 · P0-6 公式 LaTeX 格式化依赖动态求值（High）

- **现状：** `datalab_latex/formula_render_service.py` 约 207–213、616–689 行：先做一次 AST 预检（对调用目标与字符串常量没有限制），再把用户字符串交给 SymPy `parse_expr`，而 `parse_expr` 本质上是 Python `eval`，且其 globals 没有清空 `__builtins__`。该函数经 `datalab_latex/expression_engine.py` 约 71–73 行公开导出（`format_formula_latex`），误差传递 LaTeX 生成路径也直接调用它。
- **期望：**
  - 公式 → LaTeX 改为**纯语法树转换**，不调用 `eval`/`exec`/`compile`/`parse_expr`/`sympify(str)`。优先复用仓库已有的纯 AST → LaTeX 转换（例如桌面预览使用的 `_source_to_latex` 一类函数）；如需补充能力，在同一转换器中扩展，不要写第二套解析器。
  - 只接受白名单语法：数字、标识符、算术/幂运算、一元正负、对白名单函数（与 `shared/expression_engine.py` 计算白名单一致）的调用、Mathematica 风格 `Sin[x]` 等仓库已支持的写法。字符串字面量、属性访问、下标、lambda、推导式、关键字参数、非白名单函数名等一律以双语 `ValueError` 拒绝。
  - 正常公式的 LaTeX 输出质量不倒退（已有渲染/导出测试保持通过；若个别输出在等价意义下改变，逐条说明）。
  - **审计：** 列出全仓生产代码中对用户可控字符串调用 `sympify(` / `parse_expr(` / `eval(` / `exec(` 的每一处（file:line、输入来源、是否经过白名单、处理决定）。需要修改的就改为白名单 AST 解析或显式传入空 `__builtins__` 与白名单命名空间。
- **测试：**
  - 用 monkeypatch 包装 `builtins.eval`、`builtins.exec`、`builtins.compile`（计数后转调原函数），对一组正常公式调用 `format_formula_latex`，断言计数为 0。
  - 上述每类非白名单语法各一个良性例子（如 `foo(x)`、`"text"`、`a.b`、`a[0]`、`lambda x: x`），断言抛出双语 `ValueError`。
  - 代表性正常公式（含 `Sin[x]`、`x^2`、`Sqrt[a]/b`、特殊函数）输出与修复前一致或按 L7a-2 改进。

### L7a-2 · S15 白名单特殊函数没有 LaTeX 映射（Medium）

- **现状：** 计算白名单（`shared/expression_engine.py` 约 40–74 行）接受 Erf、Zeta、Gamma、BesselJ、BesselY、Airy、PolyLog、Hyp0f1/1f1/2f1、Log10、Power 等；渲染服务 `_FUNCTION_NAMES`（`formula_render_service.py` 约 55–73 行）只认三角/双曲/log/exp/sqrt/abs，其余按标识符原样输出，例如 `Erf\left(x\right)`、`BesselJ\left(0, x\right)`、`Log10\left(x\right)`。`shared/formula_latex_export.py` 约 31–47 行的 `_FUNCTION_COMMANDS` 更小。
- **期望：** 用**一张表**驱动两处映射（键来自表达式引擎白名单，例如 `list_allowed_functions()`）：Erf → `\operatorname{erf}`、Zeta → `\zeta`、Gamma → `\Gamma`、BesselJ[n, x] → `J_{n}(x)`、BesselY → `Y_{n}(x)`、PolyLog[s, z] → `\operatorname{Li}_{s}(z)`、Hyp2f1 → `{}_2F_1(...)`、Log10 → `\log_{10}`、Power[a, b] → `a^{b}` 等。
- **测试：** 一致性测试：白名单中每个函数都有映射（或明确列出允许回退的例外及理由）；代表性函数输出符合上述写法；两处映射来自同一张表。

### L7a-3 · 基线失败 + SEC-LATEX-001 LaTeX 编译加固（Medium）

- **现状：**
  - 基线唯一失败：`tests/test_latex_compile_e2e.py::test_statistics_latex_options_compile_with_all_discovered_local_engines`。`app_web/latex_security.py` 约 137 行用 `label` 直接拼文件名（`f"{label}.tex"`），label 含空格时 XeTeX 写不出 PDF（日志 `I can't write on file "...caption.pd f"`）；label 含路径分隔符时文件也可能落到临时目录之外。
  - `-no-shell-escape` 只禁止外部命令，不限制 TeX 读取文件；本机 kpathsea 的 `openin_any` 为 `a`（任意），内容过滤（约 51–56 行）也只覆盖 `\write18`/`\openout`/`\input{|`。编译失败时，返回给调用者的摘要包含 `!` 行之后的若干行原始日志。
- **期望：**
  - 临时目录内使用**固定文件名**（如 `document.tex`），label 只用于消息文本。
  - 子进程环境设置 `openin_any=p`、`openout_any=p`、`shell_escape=f`（kpathsea paranoid 模式：只允许访问工作目录及 TeX 发行版目录），并移除会放宽限制的变量（如 `TEXMFOUTPUT`）；保留 `-no-shell-escape`。在报告中说明 MiKTeX（Windows）的差异与剩余限制。
  - 失败摘要只包含以 `!` 开头的错误行（截断到合理长度），不再附带后续日志行。
  - 确认桌面端的 LaTeX 编译路径（`app_desktop/window_latex_compile_mixin.py` 或其调用的函数）是否复用该函数；如不复用，在报告中说明其现状，不在本 lane 修改桌面代码。
- **测试：**
  - 基线失败测试通过（不改测试）。
  - label 含空格、含 `../x` 时编译成功，且临时目录之外没有新文件（无 TeX 引擎时 skip）。
  - 单元测试（monkeypatch `subprocess.run` 捕获参数）：命令行包含 `-no-shell-escape` 与固定文件名；`env` 中 `openin_any == "p"`、`openout_any == "p"`、`shell_escape == "f"`，且不含 `TEXMFOUTPUT`。
  - 错误摘要只含 `!` 行。

---

## 完成定义

3 个条目均有结论；动态求值调用审计表完整；基线失败测试通过；第 6 节验证全部执行（含 mypy）；报告已提交（报告路径 `reports/l7a.md`）。
