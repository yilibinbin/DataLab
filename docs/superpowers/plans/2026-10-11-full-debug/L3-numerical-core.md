# L3 · 数值核心正确性

**目标：** 修复误差传递同名符号、求根越界、高精度残差容差、小 σ 误判、χ² 自由度、Power-law 定义域、Levin 静默回退、snapshot 文本不一致、子进程预算泄漏。

## 文件所有权

- `shared/error_propagation_engine.py`（**符号表/作用域部分**；文件后半的 Monte Carlo 部分归 L4，请不要改约 500 行以后的 MC 函数）
- `root_solving/solver.py`（及 `root_solving/` 内为实现 bounds 验收所需的最小改动）
- `datalab_core/statistics_compute.py`、`datalab_core/statistics_hypothesis.py`
- `extrapolation_methods/power_law.py`、`extrapolation_methods/accelerators.py`、`shared/extrapolation_engine.py`
- `datalab_core/statistics_helpers.py`、`datalab_core/fitting_comparison.py`、`datalab_core/root_solving.py`、`datalab_core/statistics.py`（仅 snapshot helper 相关行）
- `shared/parallel_backend.py`
- 双语错误/警告需要显示时的最小前端改动（列入越界修改）
- 测试：`tests/test_fd_l3_*.py`

---

## 条目

### L3-1 · P0-4 误差传递中数据列与常数同名，值与不确定度来自不同对象（Critical）

- **证据：** `shared/error_propagation_engine.py` 约 81–102、149–164、370–388 行：作用域后写覆盖，而不确定度索引按另一套规则。复现：数据列 `C = 1 ± 0.1`，常数 `C = 10 ± 0`，公式 `C` → value = 10、uncertainty ≈ 0.1，敏感度还会重复累计。
- **期望：** 在请求边界建立唯一的规范符号表：数据列名、常数名、别名（aliases）、保留名（表达式引擎白名单函数/常量，如 `pi`、`E`）之间的任何冲突（按规范化后的名字比较）都以双语 `ValueError` 拒绝，并列出冲突名。value、sigma、sensitivity 必须引用同一个符号身份。所有入口（桌面、Web、`datalab_core/uncertainty.py` 请求、recipe）都要经过这个检查——优先在共享引擎的入口实现，让所有路径自动获得。
- **测试：** 上述冲突被拒绝；常数与保留名冲突被拒绝；别名冲突被拒绝；无冲突时结果与修复前完全相同；敏感度不重复累计。

### L3-2 · P1-1 mpmath 标量求根不强制 lower/upper 边界（High）

- **证据：** `root_solving/solver.py` 约 184–195、214–230、794–847 行：scalar 路径最终调用无边界保证的 `mp.findroot`，候选验收只查有限性与残差。复现：`(x-2)*(x-3) = 0`，bounds `[0, 1]`，initial 0.5，在 16 与 80 dps 都返回区间外 `x = 2` 且标记收敛。
- **期望：**
  - 给定 bounds 且两端异号时使用保持区间的方法（mpmath 的 bracketing 求解器，如 `anderson`/`illinois`/`pegasus`/`bisect`，以 `(a, b)` 传入）。
  - **统一的候选验收**处对所有路径（scalar、system、scan、SciPy 路径）检查每个分量是否在声明的 lower/upper 内（考虑一个与精度相称的极小容差），越界候选一律拒绝。
  - 区间内无根时返回“未收敛”，给出双语说明，而不是返回区间外的根。
- **测试：** 上述例子 bounds `[0,1]` 不返回收敛根；bounds `[1.5, 2.5]` 返回 2 且收敛；16 与 80 dps 都测；system 模式越界候选被拒绝。

### L3-3 · NUM-ROOT-002 非 scan 残差容差在高 dps 下退化为 1e-10（Medium）

- **证据：** `root_solving/solver.py` 约 850–855 行 `_residual_tolerance` 用 `float(mp.eps)` 与 `math.sqrt` 计算后再与 `1e-10` 取最大；scan 模式（约 862–870 行）用 mpmath 原生精度缩放。
- **期望：** 全程用 mpmath 计算，容差随请求精度与问题尺度缩放（与 scan 路径一致或复用同一函数）；低精度（16 dps）行为基本不变。
- **测试：** 80 dps 下残差约 1e-15（相对尺度）的候选被拒绝（修复前会被接受）；正常高精度根仍被接受。

### L3-4 · P1-2 加权平均把合法的小正 σ 当成精确零（High）

- **证据：** `datalab_core/statistics_compute.py` 约 201–226 行用 `epsilon = 10^-max(8, dps//2)`，`abs(sigma) <= epsilon` 就当作 σ = 0 锚点。复现：16 dps，值 `[1, 2]`，σ `[1e-9, 2e-9]` 被误判为两个冲突的零不确定度并报错。
- **期望：** 只有 `sigma == 0` 才是精确零锚点。
- **测试：** 上述输入得到正常加权平均（≈ 1.2）；σ = `[0, 1]` 仍按锚点处理；结果不随单位缩放（σ 同乘 1e-12）而改变结论。

### L3-5 · NUM-STATS-002 χ² 拟合优度把结构零类别计入自由度（Medium）

- **证据：** `datalab_core/statistics_hypothesis.py` 约 917–970 行。observed `[8, 2, 0]`、expected 概率 `[0.5, 0.5, 0]`、alpha = 0.1 时按 df = 2 得 p ≈ 0.1653（不拒绝）；排除结构零后 df = 1、p ≈ 0.05778，结论反转。
- **期望：** expected = 0 且 observed = 0 的类别从统计量与自由度中排除（并在结果中给出说明）；expected = 0 但 observed > 0 时以双语错误拒绝。
- **测试：** 上述例子 df = 1，χ² = 3.6，p ≈ 0.0577795；expected = 0 且 observed > 0 被拒绝。

### L3-6 · NUM-EXTRAP-001 Power-law 不验证实数定义域，泄漏底层异常（Medium）

- **证据：** `extrapolation_methods/power_law.py` 约 77–103、202–218 行：`x = [0, 1, 2], p = 2` 泄漏 `ZeroDivisionError`；`x = [-1, 2, 3], p = 0.5` 产生 `mpc` 后 `TypeError: cannot create mpf from mpc`。
- **期望：** 在配置/输入边界验证（x 为有限值；对非整数或待求解的幂要求 x > 0；x = 0 时不允许负幂等——以实际公式为准），统一抛双语领域错误。
- **测试：** 两个复现用例得到双语 `ValueError`，且不出现 `ZeroDivisionError`/`TypeError`；合法输入结果不变。

### L3-7 · Levin 失败时静默返回最后一个输入值（Low）

- **证据：** `extrapolation_methods/accelerators.py` 约 173–206 行；`shared/extrapolation_engine.py` 约 335–363 行。
- **期望：** Levin 失败回退时，结果携带双语警告/状态，并传到前端已有的警告显示通道（先找到外推结果现有的 warnings 字段）。
- **测试：** 构造会令 Levin 失败的序列，结果中出现该警告。

### L3-8 · S30 `_snapshot_clean_text` 在 datalab_core 定义 3 次且语义不同（Low）

- **证据：** `datalab_core/fitting_comparison.py` 约 726 行（`0 → "0"`）、`datalab_core/root_solving.py` 约 1037 行（`0 → ""`）、`datalab_core/statistics.py` 约 2733 行（非 str 一律 `""`）。
- **期望：** 先查清三个调用点实际传入的字段类型；统一为 `datalab_core/statistics_helpers.py` 中的一个共享 helper，保证同一逻辑值在三处显示一致，且不丢失合法数值（例如整数 0）。删除三个本地副本。
- **测试：** 用表格化测试固定 helper 对 `None`、`""`、`"  a "`、`0`、`False`、`1.5` 的行为；三处调用点使用同一 helper。

### L3-9 · S17 子进程在 terminate()+kill() 后仍存活时 worker 预算永久泄漏（Medium）

- **证据：** `shared/parallel_backend.py` 约 305–317 行 `_finalize_if_process_dead()` 在 `is_alive()` 为真时提前返回，预算永不释放；停止路径约 277–303 行只 join 两次各 1 秒。
- **期望：** 用 `_budget_released` 标志在 `wait()`/停止路径的 `finally` 中确定性地释放一次预算（不依赖观察到进程已死）；仍存活时记录 ERROR 日志。不得重复释放。
- **测试：** 用一个 `is_alive()` 始终为真的假进程对象，停止后预算恢复；重复调用不会多释放。

---

## 完成定义

9 个条目均有结论；第 6 节验证全部执行（包括 mypy）；报告已提交。
