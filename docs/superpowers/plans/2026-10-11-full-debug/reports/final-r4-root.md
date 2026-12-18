# 终审补修第 4 轮 · root

**DONE**　`fd/final-r4-root`，基线 `9866c88`。四项均已复现并修复。改动保留在工作区，未提交。

## 阻断项

| ID | 根因 | RED 证据 | 修复 | GREEN 证据 |
|---|---|---|---|---|
| T1 | 选出较强代表后，又用代表决定下一点的归属，锚点从 0.1 移到 0.85。 | 直接去重与两种容差的实际求解均只得 1 簇，预期 2 簇。 | 对排序后每簇的首值固定锚点。仅更新代表、标签并集与合并计数。 | 直接测试 6 种排列均得 `[0.85, 1.6]`，计数 `[2, 1]`。两次实际求解的计数均为 `[3, 2]`。 |
| C1 | 大坐标下同根两个候选相差 `2.71051e-20`，大于绝对容差 `1e-20`。 | 单根返回两次。限制根数为 2 时第二个位置偏离 `2.5e21` 约 `1.086e21`。 | 仅去重时取绝对阈值与相对阈值乘两点最大绝对坐标的较大者。相对阈值默认复用默认聚类容差，显式配置时为 `64 * mp.eps`。 | 两条路径均合并为一个 √2 × 10²¹，第二个真根保留。p=16、40 的近邻真根在显式细容差下分开，边界标签未扩大。 |
| C2 | 括号证据优先级高，即使残差不合格也覆盖合格极小值。 | `5.5511151231257827e-11 > 1e-12` 触发 `ValueError`，同簇极小值残差为 0。 | 先按候选自身容差判定合格性，仅 `None` 回退全局值。再按精确采样、括号、极小值排序。全簇失败时保留证据最强者，交给原有逐候选校验。 | 返回 √33，代表证据为 `local_minimum`，合并计数 2，绝对误差 `1.9118656e-18`。无合格候选时双语错误保留实际残差和容差。 |
| C3 | 预计超限时直接返回 NaN，循环后宽度未达标也返回 NaN，极小值被静默剔除。 | p=2500 时带端点只报 `[1]`、`converged` 和零警告，单独二重根报区间无根。强制一轮时同样缺少警告。 | 最多实际做 10,000 次收缩，每轮复用保留点的残差。未达到目标宽度时比较两个内点及初末中点，按最小残差选点，再按自身容差决定是否接受。 | 两例都保留 0.3，各有 1 条双语警告和证据标记。残差超限的极小值仍被拒绝。无根或最终校验失败时，异常内保留各区间的双语诊断。 |

## 三版本实测

历史版本用 `git show` 读取对应的 `root_solving/solver.py` 和 `root_solving/residuals.py`，在独立 Python 进程内加载。其余代码沿用工作区。对比两个提交，`root_solving/` 只有这两份文件有变化，表达式引擎和精度守卫相同。修复前另运行了简报的 `probe_cr1.py HEAD` 和 `probe_codex.py HEAD`。所有端到端用例均走 `solve_root_problem`，模式为 `scan_multiple`。

每格依次列出根列表、异常、警告条数。`—` 表示抛错后没有返回 `RootResult`，无法读取 `warnings`。为便于识别同根重复，令 A = √2 × 10²¹ ≈ `1.41421356237309504880169e21`，B = `2.5e21`。表中根值按解析解简写。

| 用例 | `fdc8c79` | 修复前 `9866c88` | 修复后工作区 |
|---|---|---|---|
| T1，容差 `1` | `[0.1, 1.6]`，无，0 | `[1.6]`，无，0 | `[0.85, 1.6]`，无，0 |
| T1，容差 `0.8` | `[0.1, 1.6]`，无，0 | `[1.6]`，无，0 | `[0.85, 1.6]`，无，0 |
| C1a，单根 | `[A]`，无，0 | `[A, A]`，无，0 | `[A]`，无，0 |
| C1b，`max_roots=2` | `[A, B]`，无，0 | `[A, A]`，无，0 | `[A, B]`，无，0 |
| C2，缩放方程 | `[√33]`，无，0 | 无返回，`ValueError` 残差超限，— | `[√33]`，无，0 |
| C3a，含端点 | `[0.3, 1]`，无，0 | `[1]`，无，0 | `[0.3, 1]`，无，1 |
| C3b，仅二重根 | `[0.3]`，无，0 | 无返回，`ValueError` 区间无根，— | `[0.3]`，无，1 |

- **T1**　`(x-0.1)**2*(x-0.85)*(x-1.6)`，`[0,2]`，p=40，10 等分。`fdc8c79` 第一簇保存了 0.1 的值和 0.85 的括号证据。本轮按固定锚点与合格证据优先的规则，0.1 决定成员资格，0.85 同时提供代表值和括号证据，1.6 单独成簇。直接三候选去重在三个版本依次得到 `[0.1, 1.6]`、`[1.6]`、`[0.85, 1.6]`。
- **C1**　`(x/1e21)**2-2` 及其乘以 `(x/1e21-2.5)` 的形式，`[0,3e21]`，p=40，默认 200 等分。两例修复后 A 的绝对误差均为 `2.8503234e-21`。默认相对阈值在 p≤16 时为 `1e-12`，其余精度直接复用 `_scan_cluster_tolerance` 的默认结果。
- **C2**　`1e6*(x**2-33)`，`[5,6]`，p=17，2 等分。修复后根约为 `5.744562646538028658`。同式区间改为 `[5,5.8]` 时仍按 S3 拒绝，残差 `1.1102230246251565e-10`，容差 `1e-12`。
- **C3**　`(x-0.3)**2*(x-1)` 和 `(x-0.3)**2`，`[0,1]`，p=2500，4 等分。二重根按约一半有效位验收，在 2540 位下检查绝对误差 ≤ `1e-1250`。两例实际误差均为 `1.1985587e-2092`。用 `perf_counter` 单次计时，修复后分别为 0.859 秒、0.554 秒，`fdc8c79` 为 0.796 秒、0.452 秒。

预算耗尽的扫描将 `details["solver_status"]` 设为 `refinement_incomplete`。若该极小值成为代表，`details["scan_root_evidence"][索引]["refinement_incomplete"]` 为 `True`。同簇的合格括号或精确采样仍然优先，且不会继承极小值的未完成标记。若无法返回结果，将警告和已有失败信息按语言合并，保留单个 ` / ` 分隔符。

## 简单根绝对误差

对 `x**2-2` 在 `[0,3]` 以默认扫描参数、精度 p 求解，核对只返回 1 个根。保留原始 `mp.mpf`，进入 `precision_guard(p + 40)` 后重新计算 `mp.sqrt(2)`，再计算 `abs(result.roots[0].value - mp.sqrt(2))`。仅展示时用 `mp.nstr(error, 10)` 舍入，全程没有经由浮点字符串回读。

| p | `fdc8c79` | 修复前 `9866c88` | 修复后工作区 |
|---:|---:|---:|---:|
| 20 | 6.312014987e-22 | 6.312014987e-22 | 6.312014987e-22 |
| 25 | 1.099250968e-26 | 1.099250968e-26 | 1.099250968e-26 |
| 30 | 6.981703456e-32 | 6.981703456e-32 | 6.981703456e-32 |
| 35 | 5.694389641e-37 | 5.694389641e-37 | 5.694389641e-37 |
| 40 | 1.297016332e-41 | 1.297016332e-41 | 1.297016332e-41 |
| 60 | 4.047919636e-62 | 4.047919636e-62 | 4.047919636e-62 |

另做独立的 180 组检查。p 从 16 到 60 逐整数取值，每档计算上述方程、`x**3-x` 在 `[-2,2]`、`(x-1)*(x-2)*(x-3)` 在 `[0,4]`、`x**2-10` 在 `[-4,4]` 的全部实根。以 √2、−1/0/1、1/2/3、±√10 为参照，在 p+40 位比较根数和每个根的绝对误差。180/180 组根数正确、绝对误差 ≤ `10^-(p-3)`，零警告。各组最大绝对误差与限值之比最高约 0.01042。

## 测试与验收

使用 `/Users/fanghao/miniconda3/bin/python`，`QT_QPA_PLATFORM=offscreen`、`PYTHONDONTWRITEBYTECODE=1`。以下 pytest 命令均带 `-q -p no:cacheprovider --timeout=600`，各组有重叠，计数不累加。

| 检查 | 结果 |
|---|---|
| 改生产代码前的 R4 与两项 R3 预算测试 | `15 failed, 1 passed`，通过的是无合格候选时应保留双语残差错误的保护测试。随后对状态误报补断言，单测确认 `converged` 失败。 |
| 精化耗尽与异常并存的补测 | 修复途中 `2 failed`，分别漏掉第二区间及 S3 失败时的预算警告。补修后两项均通过。 |
| `tests/test_fd_final_r3_root.py tests/test_fd_final_r4_root.py` | 用内存导入器加载 `git show 9866c88` 两个生产模块回放最终测试，`16 failed, 51 passed`。切回正常进程测试工作区，`67 passed`。 |
| `_fd-tools/accept_lane.sh fr4-root` | 36 个测试文件，`735 passed, 1 skipped, 0 failed, 2 warnings`，104.84 秒。`pytest rc=0`、`ruff rc=0`，脚本退出码 0。 |
| `tests/test_root*.py tests/test_fd_final_r1_corestat.py tests/test_fd_final_r2_corestat.py tests/test_fd_final_r3_root.py tests/test_fd_l3_*.py` | `327 passed`。含 R1 的 `1e-100*(x**2-2)`、R2 的缩放伪极小值和极小区间二重根、R3 精度表、扫描标签和合并计数。 |
| `tests/test_fd_final_r4_root.py tests/test_file_size_ratchet.py` | `18 passed`。`solver.py` 1109 行，上限 1116 行，未改基线。 |
| `$PY -m ruff check root_solving/solver.py root_solving/residuals.py tests/test_fd_final_r3_root.py tests/test_fd_final_r4_root.py` 和 `git diff --check` | 均通过。未改严格类型检查包或 JS。 |

对照 `9866c88` 逐字核对 `_scan_cluster_tolerance`、`_scan_residual_tolerance`、`_scan_candidate_with_boundary_tag`、`_scan_suspected_tangent_or_repeated`，四个函数未改变。相对容差仅用于去重，保持规格 §8.2 第 412 行的分类口径。

## 改动文件

- `root_solving/residuals.py`　容纳扫描候选与去重函数，计算有上限的实际迭代次数，生成和合并双语诊断。
- `root_solving/solver.py`　保留原有候选类型和去重函数的导入入口，传入残差判定回调和去重阈值，回传精化状态、证据和警告。
- `tests/test_fd_final_r4_root.py`　新增 15 项测试，覆盖四个阻断项及交互路径。
- `tests/test_fd_final_r3_root.py`　更新下述两个旧测试与 `RootScanConfig` 导入。
- `docs/superpowers/plans/2026-10-11-full-debug/reports/final-r4-root.md`　本报告。

## 已有测试改动

| 原测试名 | 改动理由与新断言 |
|---|---|
| `tests/test_fd_final_r3_root.py::test_golden_refinement_rejects_precision_exceeding_iteration_cap` | 旧断言将超预算返回 NaN 固定为正确行为。替换为 `test_golden_refinement_warns_about_unconfirmed_minimum_at_iteration_cap`，实际运行 p=2500 的无根极小值和端点根，检查只留下 1，警告含中英文原因和区间。R4 另测两例合格二重根。 |
| `tests/test_fd_final_r3_root.py::test_golden_refinement_rejects_exhausted_budget` | 旧断言只观察内部 NaN。替换为 `test_golden_refinement_warns_about_exhausted_budget`，限定黄金分割只做一轮，避免替换整个求解器的 `range` 干扰采样。检查不合格候选被拒、端点保留、双语警告可见。 |

## 环境与遗留

- 四项均已复现，无越界修改，无待确认的数值问题。按简报只跑相关测试。10,000 次仍为硬上限，超限结果按残差和标记解释，未声称达到全部请求位数。
- `accept_lane.sh` 的 `/dev/fd/62` 和外部日志 `_fd-tools/out/accept-fr4-root.txt` 重定向受沙箱限制，未能写入该日志。上列计数和阶段退出码取自终端输出。
- `tests/test_mcmc_gui_wiring.py:67` 因已安装 emcee 跳过缺包分支。两条绘图警告来自 `tests/test_render_fit_cache.py` 经 `shared/plotting.py:1664` 清理对数坐标轴时的非正横轴范围。未改相关代码或测试。

## 协调者验收补记（2026-12-18）

- 独立复验：`_fd-tools/final/rr3/probe_cr1.py`、`probe_codex.py` 的全部用例与上表一致；`_fd-tools/probe_root_accuracy.py` 13/13 档达标（p=35 为 6.44e-37），病态缩放标量 p=80 误差 1.19e-81。
- 发现并补修一处由本轮引入的误报：p 超过约 2090 位时，简单根旁的局部极小值必然耗尽 10 000 轮预算。原实现对每个这样的极小值都加“精化未完成”警告，并把 `solver_status` 改成 `refinement_incomplete`，即使最终报告的是精确的括号根（`x**2-2`、`(x-1)*(x-2)` 在 p=2500 时复现）。改为 `residuals.scan_refinement_warnings`：未完成但合格的极小值只在它本身成为报告的代表时警告；被拒的极小值只在其区间内没有合格根时警告。新增 3 个测试，修复前失败、修复后通过；C3 两例仍各有 1 条警告。
- 验收：`accept_lane.sh fr4-root` 738 passed / 1 skipped，ruff 通过；`solver.py` 1110 行（上限 1116）。
