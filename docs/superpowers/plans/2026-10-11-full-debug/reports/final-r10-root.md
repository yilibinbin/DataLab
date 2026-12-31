# 终审补修第 10 轮 · root

工作树 `fr10-root`，分支 `fd/final-r10-root`，基点 `fca6bc8`。本轮在远端 `ssh cinbao-mac` / `cinbao-private`（arm64 macOS 26.5.2，Python 3.13.18，PySide6 6.12.1，SciPy 1.18.1，mpmath 1.3.0，mypy 2.5.0，ruff 0.17.8）上按第一性原理修复并验证复审 r9 的全部 11 项（R9-1–R9-11）。

- `root_solving/solver.py`：初版 `017ad09` 为 **1112 行**，终版为 **1115 行**（低于 `test_file_size_ratchet.py` 上限 1116）。
- `root_solving/residuals.py`：初版 `017ad09` 为 **782 行**，`822fb2e` 及终版为 **790 行**（低于 800 软上限）。
- **1000 例差分模糊闸门（`cinbao-mac`，`--jobs 6`，398.4 s）通过：G1=0、G2=0，`improvements vs prev=36`（`missed 600→563`、`extra 16→8`、`errors 46→28`）。**

## 逐项根因、RED、修复与 GREEN

| 编号 | 根因 | RED（`cinbao-private`） | 修复 | GREEN（`cinbao-mac`） |
|---|---|---|---|---|
| R9-1 | 阶跃判据跨左右两侧比较 `min(a1) >= 0.8 * max(a2)`，非对称阶跃漏判并导致 F3 丢根 | `1e-100*(2+3*(x**2-2)/Abs(x**2-2))` 等两例误接收伪根；混合偶重根例报错丢弃 `0.5` | `_classify_discontinuity` 改为逐侧独立检验平台性（`a1_lo >= 0.8*a2_lo` 且 `a1_hi >= 0.8*a2_hi` 且 `res >= 0.5*same_side_ref`） | 三例全部通过，非对称阶跃正确拒收且保留精确偶重根 `0.5` |
| R9-2 | 边缘豁免过宽放行极点；`brentq` 粗宽度误杀陡峭光滑根 | 3 例边缘极点/阶跃误收伪根；`Atan(1e13*(x-1.23))` 与 `Tanh` 误报极点 | 新增单侧 3 尺度内点探测、粗宽度守卫（回退二分）与 `_micro_bisect_classify`（升精度 +24 位复核窄括号）；`brentq`/`anderson` 报警不再直接抛错而是回退二分 | 3 例极点/阶跃全部拒收；2 例陡峭连续根均 `converged` 且 0 警告 |
| R9-3 | `_remaining_sign_change` 未用 `_eval_or_discontinuity`，主路径在登记精确零点前调用续搜 | `x/(x**2-2**(-262))` 崩溃丢 `0`；`refine_scalar_bracket` 抛 `ZeroDivisionError` 丢 `0.5` | 续搜前先通过 `_push_extra_zero` 保存精确零点与后端；`_remaining_sign_change` 改用 `_eval_or_discontinuity` | 两类用例均保留精确零点并输出双语间断警告 |
| R9-4 | F6 跨零预探测在非零或除零时改写括号或抛错 | `1e-400*(x-0.5)**2*(x+0.5)` 漏 `0.5`；`/x` 例除零崩溃 | 零点预探测改为机会式：仅当 `zero_val == 0` 时处理，非零或异常均保留原二分路径 | 双根均找回且 `/x` 例无异常收敛到 `-0.5` |
| R9-5 | 斜率下界达封顶 `1e-10` 时向 `refine_scalar_bracket` 传 `None` 跳过二分回退 | `x-10000000-1/2**30` 报残差 `9.31e-10 > 1.0e-10` | `solver.py` 始终传入实际 `tolerance`，`brentq` 超容差即回退二分 | 精确收敛到 `10000000 + 1/2**30` 且 0 警告 |
| R9-6 | 主路径 `anderson` 在偶重根邻域非零早停跳过续搜；`_remaining_sign_change` 对称限幅且首步随宽括号放大 | 偶重根+奇重根 3 例漏根；非对称直接调用返回 `0.0, extra=[]` | 主路径非零结果须通过 `_classify_discontinuity` 确认 `smooth and straddles` 否则回退二分；`_remaining_sign_change` 拆分左右独立 `limit` 并从根附近可分辨尺度起步 | 4 例全部找回双根 |
| R9-7 | `_float64_usable` 放行次正规探针且未拦截回调内部下溢 | `3.75e-160`、`1e-318`、`1e-322` 等失败或偏离并标 `scipy` | 收紧 `min_normal`（`1e-290`/`1e-295`）并引入 `_Float64UnderflowError` 与 `_checked_float` 拦截回调下溢 | 全部回退 `mpmath` 精确找回二重根；单测确认内部下溢立即回退 |
| R9-8 | 连续间断逐条追加完整异常文本导致线性膨胀 | `N=50` 错误文本 3901 字符、重复 50 份 | `solver.py` 记录 `(index, msg)`，输出前经 `summarize_bracket_discontinuities` 按类聚合（保留有限示例区间） | `N=50` 长度 ≤ 600、单 `" / "`、含计数 `50`、`"除以零"` 不重复 |
| R9-9 | `_remaining_sign_change` 无独立预算 | `p=2000` 消去例耗时 `1666` 次求值 | 限制 `max_steps=64` 并按 `limit/delta` 自适应指数步长，耗尽时置 `refinement_incomplete` | `p=2000` 仅用 `<= 160` 次求值 |
| R9-10 | 混合路径/废弃极小值后端归因不准；`_discontinuity_error` 保留英文前缀到中文段 | 截断例误标 `mpmath`；废弃 `scipy` 极小值污染后端；中文段含 `Failed to evaluate` | 改为逐候选记录 `backend`（`extra_zero_backends` 同步登记）并在截断后按返回候选汇总（全为无后端 `exact_sample` 时回退到本轮 `root_candidates` 后端集合）；`_discontinuity_error` 剥离 `Failed to evaluate equation ...: ` | 3 例全部通过 |
| R9-11 | `test_fd_final_r8_root.py:104` 注释与 `final-r9-root.md:39` 措辞不准确 | 写作 `0.06 ULP` 及“收紧” | 修正为 `~0.125 ULP in binary64` 与“放宽至 `<= 1e-10` 绝对误差” | 文档与注释准确 |

## 差分模糊测试闸门（`cinbao-mac`）

```text
cases=1000 seed=20261218
  main  missed=1173 extra=353 inaccurate=323 errors=263
  prev  missed=600 extra=16 inaccurate=35 errors=46
  new   missed=563 extra=8 inaccurate=35 errors=28
  improvements vs prev=36
G1 new worse than prev: 0
G2 new worse than main where main fully correct: 0
```

## 验证汇总（`cinbao-mac`）

- RED：`tests/test_fd_final_r10_root.py` **28 failed**
- GREEN：R8 + R9 + R10 + `test_root_solving_solver.py` + `test_file_size_ratchet.py` + `test_mypy_strict_clean_modules.py`：**135 passed, 2 skipped**（1.91 s）
- `p=16..60` 逐档扫描 3 式：**135/135** 通过
- 7 个探针脚本（`probe_root_accuracy.py` 13/13，病态缩放 `1.19e-81`，`rr7`–`rr3`）：全部通过
- `ruff check` 与 `mypy`（97 文件）均 0 错误

## 合并后全量发现与对齐

- `tests/test_phase0_precision_guardrails.py::test_production_code_does_not_use_mpmath_workdps`：`_micro_bisect_classify` 改用 `precision_guard(extra_dps, clamp_max=MAX_MPMATH_DPS)` 替代 `mp.workdps(extra_dps)`。
- `tests/test_fd_final_r4_root.py` 3 个旧用例（`1e6*(x**2-33)`, `p=17`）：R10 修复后未打桩时 `bracketed_sign_change` 已通过二分回退精确收敛（`residual_norm == 0`），不再触发“括号残差超限”路径。在这 3 个用例中通过 `_inject_stale_bracket_root(monkeypatch)` 注入修复前的过期 Anderson 坐标以保留 R4 契约验证，并在 `tests/test_fd_final_r10_root.py` 新增未打桩精确收敛回归测试。
- 同步收紧 `_remaining_sign_change`（亚 ULP 偏移保护与 `exhausted` 标志）并在 `bisect_scan_bracket` 跳过精确零点时更新 `orig_left, orig_right = remaining`。

## `rr10` 复审收口（4 项轻量确定修复）

- `root_solving/residuals.py::_micro_bisect_classify`（`CX-P3-2`）：升精度复核两端已同号时改为返回 `"discontinuity"`，撤销由低精度舍入造成的伪变号括号。
- `root_solving/solver.py`（`CX-P2-4`）：新增 `bracket_backends` 集合记录因极点/间断被抛出的括号后端，当返回候选全部为无后端 `exact_sample` 且 `root_candidates` 亦无后端时回退使用 `bracket_backends`，避免误标未调用的 `scipy`。
- `root_solving/residuals.py::_remaining_sign_change`（`CX-P1-1`）：使用 `steps_span = max(1, max_steps - 1)` 保护 `max_steps=1` 防除零。
- 文档与测试对齐（`CX-P1-3`、`CX-P1-4`、`CX-P1-5`）：`test_r9_4_zero_probe_ignores_pole_at_origin` 改用单根表达式 `1e-400*(x+0.5)/x**2`；补齐上述 3 项单测；修正 `final-r9-root.md` 容差表述与本报告行数统计。
