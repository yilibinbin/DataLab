# L7 · 后端安全与可靠性

**目标：** 消除公式 LaTeX 格式化器的代码执行原语；补齐特殊函数 LaTeX 映射；加固 LaTeX 编译沙箱（同时修复基线唯一失败的测试）；workspace 附件闭合校验；协作会话的离开鉴权与建房配额；SSE 截止时间真正生效。

## 文件所有权

- `datalab_latex/formula_render_service.py`、`datalab_latex/expression_engine.py`（导出部分）、`shared/formula_latex_export.py`
- 仓库内其他 `sympify(` / `parse_expr(` 处理用户字符串的位置（审计后确需修改的，列入报告）
- `app_web/latex_security.py`
- `shared/workspace_io.py`（及其直接依赖的归档校验，如需要）
- `app_web/blueprints/collaborate.py`
- `app_web/blueprints/sse.py`（截止时间/取消部分；L4 会改其中 `_parse_precision` 的上限来源，请不要改那个函数）
- `datalab_core/session.py`（仅当取消机制需要）；`fitting/hp_fitter.py` 中**仅在迭代循环里加取消检查点**（L2 在改该文件的协方差部分）
- 测试：`tests/test_fd_l7_*.py`；基线失败测试 `tests/test_latex_compile_e2e.py` 应在**不修改测试**的情况下通过

---

## 条目

### L7-1 · P0-6 公开的公式 LaTeX 格式化 API 会执行任意 Python（High）

- **证据：** `datalab_latex/formula_render_service.py` 约 207–213、616–689 行：AST 预检允许任意 Name 调用与字符串常量；SymPy `parse_expr` 的 globals 没有清空 `__builtins__`。公开导出见 `datalab_latex/expression_engine.py` 约 71–73 行。无副作用 PoC：`format_formula_latex('eval("__import__(\'os\').getpid()")')` 返回的 LaTeX 中含有当前进程真实 PID。
- **期望：**
  - 去掉可执行的解析路径：优先复用仓库已有的纯 AST → LaTeX 转换（桌面预览用的 `_source_to_latex` 一类函数）；若必须保留 SymPy，则 `global_dict` 显式 `{"__builtins__": {}}` 加白名单符号/函数、`local_dict` 白名单、`evaluate=False`，并在 AST 预检中拒绝字符串常量、属性访问、lambda、推导式、非白名单函数调用等。
  - 不良输入以双语 `ValueError` 拒绝（或安全地按转义文本输出），**绝不执行**。
  - 审计全仓生产代码中所有对用户可控字符串调用 `sympify(` / `parse_expr(` / `eval(` / `exec(` 的位置（`sympify` 对字符串也是基于 eval 的），在报告中列表说明每一处是否安全、如何处理。
  - 合法公式的 LaTeX 输出质量不倒退（已有测试保持通过）。
- **测试：** 在**子进程**中运行若干 payload（`eval(...)`、`__import__(...)`、`open('<临时哨兵路径>','w')`、`().__class__.__mro__` 等）：断言抛出双语错误或输出不含 PID，且哨兵文件不存在。合法公式（含特殊函数、Mathematica 风格 `Sin[x]`）输出不变。

### L7-2 · S15 白名单特殊函数没有 LaTeX 映射（Medium）

- **证据：** 计算白名单（`shared/expression_engine.py` 约 40–74 行）接受 Erf、Zeta、Gamma、BesselJ、BesselY、Airy、PolyLog、Hyp0f1/1f1/2f1、Log10、Power 等；渲染服务 `_FUNCTION_NAMES`（`formula_render_service.py` 约 55–73 行）只认三角/双曲/log/exp/sqrt/abs，其余走 `_escape_identifier`，得到 `Erf\left(x\right)`、`Zeta\left(s\right)`、`BesselJ\left(0, x\right)`、`Log10\left(x\right)`。`shared/formula_latex_export.py` 约 31–47 行的 `_FUNCTION_COMMANDS` 更小。
- **期望：** 用**一张表**驱动两处映射（键来自表达式引擎的白名单，如 `list_allowed_functions()`），例如 Erf → `\operatorname{erf}`、Zeta → `\zeta`、Gamma → `\Gamma`、BesselJ[n, x] → `J_{n}(x)`、BesselY → `Y_{n}(x)`、PolyLog[s, z] → `\operatorname{Li}_{s}(z)`、Hyp2f1 → `{}_2F_1(...)`、Log10 → `\log_{10}`、Power[a, b] → `a^{b}`。
- **测试：** 一致性测试：白名单中每个函数在两处都有映射（或共享同一张表）；代表性函数的输出符合上面的写法。

### L7-3 · SEC-LATEX-001 + 基线失败：LaTeX “沙箱”可读任意文件；label 含空格时编译失败（Medium）

- **证据：**
  - 基线唯一失败：`tests/test_latex_compile_e2e.py::test_statistics_latex_options_compile_with_all_discovered_local_engines`。`app_web/latex_security.py` 约 137 行直接用 `label` 作文件名（`f"{label}.tex"`），label 含空格时 XeTeX 报 `I can't write on file "...caption.pd f"`。同一处也允许 `../` 之类的路径穿越。
  - `-no-shell-escape` 不阻止普通 TeX 读文件，内容过滤（约 51–56 行）没有覆盖 `\openin`、`\read`、`\readline`；本机 `openin_any=a`，PoC 成功读取 `/private/etc/passwd`，并通过 `\errmessage` 出现在返回的警告里。
- **期望：**
  - 临时目录内使用**固定文件名**（如 `document.tex`），label 只用于消息。
  - 子进程环境设置 kpathsea 变量 `openin_any=p`、`openout_any=p`、`shell_escape=f`，并移除 `TEXMFOUTPUT` 等可能放宽限制的变量；保留 `-no-shell-escape`。在报告中说明 MiKTeX（Windows）的差异与剩余风险。
  - 返回给调用者的错误摘要只包含 `!` 开头的错误行（截断），不回显可能含文件内容的上下文。
- **测试：** 基线失败测试通过（不改测试）；label 含空格与 `../x` 时编译成功且不在临时目录外写文件；PoC 读取一个**临时目录外的哨兵文件**（测试中自己创建）失败，且哨兵内容不出现在 warnings 中（无 TeX 引擎时 skip）。

### L7-4 · P1-12 `.datalab` 读取器接受 manifest 之外的附件，下次保存时静默丢弃（Medium）

- **证据：** `shared/workspace_io.py` 约 86–109 行；更严格的参考实现见 `datalab_core/report_bundle.py` 约 517–535 行。向合法 archive 添加 `attachments/sources/unlisted.bin` 后读取成功，返回对象不含该成员，重新保存时被删除。
- **期望：** archive 成员集合必须与 manifest 声明（加 manifest 本身及规范要求的固定成员）精确闭合，多余成员以双语错误拒绝；复用 report bundle 的已有逻辑，不要再写一份。
- **测试：** 多余成员被拒绝；正常 workspace 往返不变；缺失声明成员的现有行为保持（或已有拒绝）。

### L7-5 · P1-7 未加入房间的 Socket.IO 客户端可伪造 `leave` 删除别人的会话（High）

- **证据：** `app_web/blueprints/collaborate.py` 约 712–747 行信任 payload 中的 `session_id` / `participant`，不校验 token 或当前 sid 的成员关系。实测：owner 以 alice 建单人房后，一个从未 join 的新 socket 发 `leave`，房间被删除，正确 token 查询也变 404。
- **期望：** 身份只从服务器端的 `_sid_to_joined`（或等价结构）推导；一个 socket 只能离开它实际加入的成员关系；payload 中的参与者名不能代表别人。
- **测试（flask-socketio 测试客户端）：** 未 join 的 socket 发 leave → 房间仍在；在 A 房的 socket 试图离开 B 房 → 无效；bob 的 socket 在 payload 写 alice → 只移除 bob；正常 leave 正常工作。

### L7-6 · P1-15 匿名建房无限速/配额，第 1001 个房间会驱逐活跃房间（Medium）

- **证据：** `collaborate.py` 约 101–105、274–285、311–323、625–632 行：同一客户端连续创建 1001 个房间不受限制；容量满时 `_evict_oldest_locked` 不区分是否有活跃参与者。
- **期望：** 按客户端（IP，尊重已有的 ProxyFix/可信代理设置）限速与配额；容量满时返回 429/503（双语错误），**绝不驱逐有活跃参与者的房间**；过期/空闲房间仍可回收。限速参数提供合理默认值并可用环境变量调整（在 `docs/web/deploy*.md` 记录，若该文件由 L4 同时修改，请把你的内容放在单独小节）。
- **测试：** 超过限速 → 429；容量满且全部活跃 → 503，第一个房间仍可访问；有过期空闲房间时可以回收后创建。

### L7-7 · P1-16 SSE 90 秒“硬超时”形同虚设（Medium）

- **证据：** `app_web/blueprints/sse.py` 约 367–459 行：deadline 在进入 `_MP_SERIAL_LOCK` 前计算，`service.submit()` 同步完成后才在约 447 行检查；没有传 `cancellation_checker`，客户端断开也不传播。`datalab_core/session.py` 的 `SessionService` 支持 `cancellation_checker`，`check_cancelled()` 在若干核心模块中有调用，但 `fitting/hp_fitter.py` 的迭代循环里没有。
- **期望：** 截止时间真正生效：要么传入 `cancellation_checker`（超过 deadline 或客户端断开即取消）并在拟合迭代循环中加入取消检查点；要么改用可终止的子进程执行（`shared/parallel_backend.py` 已有 killable 机制）。二选一并说明理由。超时后在 deadline + 少量余量内发出超时事件、释放锁。
- **测试：** 用一个慢速假拟合（或把 deadline monkeypatch 到很小）：事件流在 deadline + 余量内以超时事件结束；之后另一个请求能立即获得锁。

---

## 完成定义

7 个条目均有结论；`sympify/parse_expr/eval/exec` 审计表完整；基线失败测试通过；第 6 节验证全部执行（含 mypy）；报告已提交。
