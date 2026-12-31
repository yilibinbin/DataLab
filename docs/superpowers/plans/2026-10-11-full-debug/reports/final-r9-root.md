# 终审补修第 9 轮 · root

工作树 `fr9-root`，分支 `fd/final-r9-root`，基点 `e80b619`。本轮在远端 `ssh cinbao-mac`（arm64 macOS 26.5.2，Python 3.13.18，PySide6 6.12.1，SciPy 1.18.1，mpmath 1.3.0，mypy 2.5.0，ruff 0.17.8）上按第一性原理修复并验证复审 r8 的全部 10 项（F1–F10）。

- `root_solving/solver.py`：**1106 行**（低于 `test_file_size_ratchet.py` 上限 1116）。
- `root_solving/residuals.py`：536 行（低于 800 软上限）。
- **1000 例差分模糊闸门（`cinbao-mac`，`--jobs 6`，393.1 s）通过：G1=0、G2=0，`improvements vs prev=2`。**

## 逐项根因、RED、修复与 GREEN

| 编号 | 根因 | RED（`cinbao-mac`） | 修复 | GREEN（`cinbao-mac`） |
|---|---|---|---|---|
| F1 | 括号候选直接乘 `local_tolerance`，无斜率舍入下限，窄区间光滑根容差低于 `mp.eps * |f'| * |r|` | 5 组 `x**2-2`/`Sin(x)` 窄区间均报残差超限 | 新增 `residuals.scan_bracket_tolerance`，加下界 `64 * mp.eps * max(|l|,|r|,w) * |Δy/Δx|` 并以默认 `tolerance` 封顶 | 5 组均 `converged` 且 0 警告；缩放有限跳跃仍拒绝 |
| F2 | 跳过偶重根后继续二分，极点仍可能通过旧端点尺度检查 | `(x-0.5)**2*((x**2-0.1)**2+1e-70)/(x**2-0.1)` 返回伪根 `√0.1` | 改为局部邻域极点/阶跃探测器 `_is_pole_or_discontinuity`（外移 `|f|` 递减判极点；异号平台判阶跃） | 仅返回 `0.5` 并附双语极点警告（`max_roots=1/2` 均成立） |
| F3 | 剩余变号遇极点抛异常，中断前未登记 `extra_zeros` 与已确认精确根 | `(x-0.5)**2/(x**2-0.7)`、`1e-100*x/(x**2-2)`、`5e399` 例均整次报错 | 引入 `BracketDiscontinuityError(ValueError)`，`solver.py` 捕获后写入 `bracket_warnings` 并在 `finally` 中保留 `extra_zeros`；无任何候选根时仍抛错 | 三例均保留已确认精确根并附双语警告；纯极点 `1e-100/(x**2-2)` 仍报错 |
| F4 | 主路径 `brentq`/`anderson` 命中偶重零点直接返回，绕过剩余变号探测 | `(x-0.5)**2*(x**2-0.5)`（p=16/40）及三次方变体均漏 `1/√2` | 新增 `residuals.refine_scalar_bracket`，主路径命中 `root_val == 0` 同样运行 `_remaining_sign_change` 并续搜剩余子区间 | 三例均返回双根、`converged`、0 警告 |
| F5 | 初始端点尺度检查误拒端点极小但连续过零的合法根 | `Sin(x)*((x-3)**2+1e-40)*((x-4)**2+1e-40)` 误报极点 | 移除 `abs(f(root)) >= endpoint_scale` 检查，统一改用 `_is_pole_or_discontinuity`（并为 `brentq` 传入 `xtol + 8.88e-16*|r|` 宽度） | 返回 π（`converged`、0 警告）；`1e-100/(x**2-2)` 显式容差下仍被拒绝 |
| F6 | 跨零括号普通二分不会命中 0，按当前尺度判停耗尽 10000 步 | `x**3` `[-1,2]` n=2 返回 `-1.253e-3011`、`evals=10003`、`refinement_incomplete` | `bisect_scan_bracket` 对 `left < 0 < right` 优先探测 `mp.zero`（含偶重零点延续检查） | `x**3` 返回精确 `0`、`converged`、0 警告；单元 `evals <= 20` |
| F7 | 1-ULP 括号中点舍入到较大端点时 `abs(mid_val) == endpoint_scale` | 跨 `√3` 的 1-ULP 括号误报极点 | 移除端点尺度检查，并在 `_is_pole_or_discontinuity` 中当 `margin <= 8 * base_step` 时返回 `False` | 返回括号内有限根，无误报 |
| F8 | 入口 `right <= left` 未校验端点有限性 | `[1, +inf]` 返回 `+inf`；`[NaN, 1]` 返回 `nan` | 入口改为 `if not (mp.isfinite(left) and mp.isfinite(right) and left < right):` | 四组非有限端点均抛双语 `ValueError` |
| F9 | 次正规数回退路径未传递实际精化器名称 | `(x/1e-321-0.375)**2` 报 `backend="scipy"` | `_refine_scalar_bracket`/`_refine_abs_minimum` 记录 `used_backends`，全回退 mpmath 时标记 `backend="mpmath"` | 返回 `backend="mpmath"` 且精确找到 `3.75e-322` |
| F10 | 仅检查 `xatol <= 0.0`，未拦截 `xatol/3` 下溢或 `float(|f(x)|)` 下溢为 `0.0` | `6e-319` SciPy 报错；`1e-318` 显式容差错报 `9.9999e-319` | 新增 `_float64_usable(values, tol)`（`tol > 1e-305` 且非零值在 float64 正有限区间内），不满足时回退 mpmath | 四组次正规/极小区间均回退 mpmath 并找回二重根 |

## 差分模糊测试闸门（`cinbao-mac`）

```text
cases=1000 seed=20261218
  main  missed=1173 extra=353 inaccurate=323 errors=263
  prev  missed=602 extra=16 inaccurate=35 errors=46
  new   missed=600 extra=16 inaccurate=35 errors=46
  improvements vs prev=2
G1 new worse than prev: 0
G2 new worse than main where main fully correct: 0
```

## 旧测试调整理由

- `tests/test_fd_final_r8_root.py::test_w3_finite_jump_below_endpoint_scale_still_needs_a_small_residual`：有限跳跃现由间断探测器直接以双语“间断 / discontinuity”拒绝，允许匹配新消息或原 `5.0e-120` 残差消息。
- `tests/test_fd_final_r8_root.py::test_w3_brent_rounding_does_not_lose_a_representable_root`：斜率舍入下限接受 `brentq` 的 `1.455e-11` 残差（相对误差 `1.46e-17`），断言放宽至 `<= 1e-10` 绝对误差（与默认扫描残差容差 `1e-10` 一致；约 0.125 个 binary64 ULP）。

## 验证汇总（`cinbao-mac`）

- `tests/test_fd_final_r8_root.py` + `tests/test_fd_final_r9_root.py`：**60 passed**（1.02 s）
- `p=16..60` 逐档扫描 3 式：**135/135** 通过
- 7 个探针脚本（`rr7`–`rr3` + `probe_root_accuracy.py` 13/13，病态缩放 `1.19e-81`）：全部通过
- `ruff check`、`mypy`（97 文件）、`test_mypy_strict_clean_modules.py` + `test_file_size_ratchet.py`（**6 passed**）全部通过
