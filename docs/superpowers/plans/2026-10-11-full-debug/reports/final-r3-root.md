# 终审修复第 3 轮：root

状态：DONE_WITH_CONCERNS

## 条目

| ID | 根因 | RED 证据 | 修复 | GREEN 证据 |
|---|---|---|---|---|
| C1 | 黄金分割固定最多 `max(80, 2*p)` 轮，p=20–35 时未收敛却仍返回近似极小值；残差容差放行后，去重选择更强证据却仍保留弱候选值。 | 新回归集对修复前实现运行为 `26 failed, 26 passed`；p=23/25/30/35 的真实 `scan_multiple` 精度断言失败，另有去重代表值和迭代预算测试失败。p=20 的修复前误差由精度表确认，但仍低于该测试的 `10^-(p-3)` 宽松界限。 | 按 `eps*scale` 和黄金收缩率推导迭代预算，封顶 10,000；预算超限或耗尽返回 NaN，使候选校验拒绝。候选合并时依据 exact sample > bracketed sign change > local minimum，值、证据、专属容差都取自同一候选。 | 指定测试 `275 passed`；accept_lane `720 passed, 1 skipped`。精度表见下。 |
| CodeRabbit | 去重前保存的根值会与后来候选的残差容差混用。 | RED 中两种候选输入顺序及 None/显式容差测试失败。 | 去重按证据强度选定完整代表候选；其容差为 None 时再回退全局容差。 | 新增置换及容差断言通过；全部相关测试通过。 |
| M6 | 逐候选校验失败时，错误详情仍打印全局残差范数和全局阈值。 | RED 中双语错误只含全局值，缺少失败候选的 `0.125` 和 `0.0625`。 | 在 `residuals.py` 逐候选检查，并以 `_dual_msg` 输出失败候选序号、实际残差和对应阈值。 | 双语诊断回归及指定测试集通过。 |

## 精度回归表

误差口径：同一脚本按解析解比较 `x**2-2` 在 `[0,3]`、`x**3-x` 在 `[-2,2]` 的全部实根，取各根最大绝对误差。修复前两列分别使用 `git show cc07d4f` 的 solver/residuals 和工作区 `HEAD=100b03e` 的实现，其余文件仍使用本工作区；修复后使用当前工作区。结果以十进制有效位展示。

| 精度 p | cc07d4f | 修复前 | 修复后 |
|---:|---:|---:|---:|
| 16 | 1.0e-15 | 1.0e-15 | 1.0e-15 |
| 17 | 8.7e-19 | 4.7e-19 | 4.7e-19 |
| 20 | 6.3e-22 | 1.5e-19 | 6.3e-22 |
| 23 | 7.6e-25 | 1.5e-19 | 7.6e-25 |
| 25 | 1.1e-26 | 1.5e-19 | 1.1e-26 |
| 30 | 7.0e-32 | 1.5e-19 | 7.0e-32 |
| 35 | 1.5e-19 | 1.5e-19 | 5.7e-37 |
| 40 | 1.3e-41 | 1.3e-41 | 1.3e-41 |
| 50 | 1.4e-51 | 1.4e-51 | 1.4e-51 |
| 60 | 1.6e-61 | 1.6e-61 | 4.0e-62 |

另外，新测试在精度 16、17、20、23、25、30、35、40、50、60 对 `x**2-2`、`x**3-x`、`(x-1)*(x-2)*(x-3)` 与解析根比较，界限为 `10^-(p-3) * max(1, |root|)`。R1 缩放方程及 R2 的两个反例均在指定测试集中验证通过。

## 验证

- RED：`pytest tests/test_fd_final_r3_root.py`，对 HEAD 实现运行新测试，`26 failed, 26 passed`；失败集中于精度、去重代表候选、未收敛拒绝及逐候选诊断。
- GREEN：`PY=/Users/fanghao/miniconda3/bin/python; QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 $PY -m pytest -q -p no:cacheprovider --timeout=600 tests/test_root*.py tests/test_fd_final_r1_corestat.py tests/test_fd_final_r2_corestat.py tests/test_fd_l3_*.py`：`275 passed`。
- `/Users/fanghao/Code/data_extrapolation_gui/DataLab-review/.worktrees/_fd-tools/accept_lane.sh fr3-root`：`720 passed, 1 skipped, 0 failed`；ruff 通过。验收脚本自身的 tee 重定向报告 `/dev/fd` 与日志路径权限提示，但 pytest 和 ruff 阶段均执行并返回 0。
- `$PY -m ruff check root_solving/solver.py root_solving/residuals.py tests/test_fd_final_r3_root.py tests/test_root_solving_solver.py`：通过。
- `git diff --check`：通过；`root_solving/solver.py` 为 1107 行，未超过 1116 行基线。
- 只读代码审查：未发现阻断缺陷；审查提示 10,000 次预算耗尽由测试中的受控 `range` 替身覆盖，精度 20–60 的常规收敛路径由真实求解测试覆盖。
- Python 专项复审：Approve，未发现阻断项；覆盖候选优先级、值/证据/容差一致性、精度门槛与逐候选双语诊断。

## 改动文件

- `root_solving/solver.py`
- `root_solving/residuals.py`
- `tests/test_fd_final_r3_root.py`
- `tests/test_root_solving_solver.py`：更新两处因新候选优先级而改变的代表证据/值断言；保留去重计数断言。
- `docs/superpowers/plans/2026-10-11-full-debug/reports/final-r3-root.md`

## 风险与遗留

- accept_lane 的 tee 输出重定向受当前沙箱文件描述符/写权限限制并打印提示；脚本仍完成全部验收步骤，pytest 与 ruff 返回码为 0。
- 无 commit、push、分支或其他 Git 历史操作；工作区改动留给协调者验收。

## 协调者独立复验
探针 `_fd-tools/probe_root_accuracy.py`（不在仓库内；参照全部为解析解：√2、−1/0/1、1/2/3、±√10、ln 3、π；`scan_multiple`；判据：最大相对误差 ≤ 10^-(p−3) 且根数正确），在三个版本上运行：

| 精度 | 16 | 18 | 20 | 23 | 25 | 28 | 30 | 33 | 35 | 38 | 40 | 50 | 60 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cc07d4f（第 2 轮前） | ✓ | ✓ | ✓ | ✓ | ✗ 1.9e-14 | ✓ | ✓ | ✗ 2.3e-19 | ✗ 1.5e-19 | ✓ | ✓ | ✓ | ✓ |
| fdc8c79（修复前） | ✓ | ✓ | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗（均 1.46e-19） | ✓ | ✓ | ✓ | ✓ |
| 本修复 | ✓ | ✓ | ✓ | ✓ 9.3e-25 | ✓ 1.6e-26 | ✓ 1.2e-29 | ✓ 7.5e-32 | ✓ 8.5e-35 | ✓ 6.4e-37 | ✓ | ✓ | ✓ | ✓ 5.3e-62 |

病态缩放标量用例 `1e-100*(x**2-2)`、p=80：误差 1.19e-81（三个版本一致）。本修复不仅消除第 2 轮的回归，也修好了第 2 轮之前就存在的 p=25/33/35 精度不足。
验收：`accept_lane.sh fr3-root` 35 个文件 720 passed / 1 skipped；行数基线与求根/L3/第 1、2 轮回归 278 passed；`solver.py` 1107 行。合并后的根报告的证据种类按新优先级（精确采样点 > 括号法 > 局部极小值），两个既有测试断言相应更新。
