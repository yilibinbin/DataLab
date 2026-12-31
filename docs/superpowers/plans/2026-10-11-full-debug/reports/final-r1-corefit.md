# Corefit 终审修复第 1 轮报告
状态：DONE

## 条目

| ID | 结果 | 根因 | RED 证据 | 修复 | GREEN 证据 |
|---|---|---|---|---|---|
| 1 | FIXED | 自定义与 SciPy 协方差路径把 `dof<=0` 替换为 1，导致缩放模式把未定义方差算成 0。 | 新测试中自定义路径两种自由度为零场景得到 0；runner 的 `reduced_chi2` 得到有限误差。 | 两处均传真实 dof；绝对 σ仍按唯一策略返回缩放因子 1，缩放/无权重模式在 dof≤0 时产生 NaN 与协方差警告。 | `tests/test_fd_final_r1_corefit.py` 线性参考、自定义、runner 对照通过；绝对 σ误差有限且一致。 |
| 2 | FIXED | 系统误差重拟合、串行 seed、SciPy 回退和自动选择的宽泛捕获把取消当作拟合失败；进程 worker 还把取消降成普通错误文本。 | RED：系统重拟合未抛出；seed 取消被包装为 `ValueError: Nonlinear solve failed`；worker 缺失取消标记；自动选择不抛取消；临时移除 runner 保护分支时测试报告 `DID NOT RAISE CoreJobCancelled`。 | 在宽泛捕获前传播 `CoreJobCancelled`；seed worker 增加取消标记，父进程恢复为取消异常。模型比较原有异常类型过滤本就会传播取消，测试在修复前已通过，显式保留该路径。 | 新增的系统重拟合、serial/parallel seed、SciPy fallback、自动选择、比较路径测试均通过；完整验收测试 2,105 passed。 |
| 3 | FIXED | `mcmc_seed` 只验证整数类型，未限制 NumPy 支持范围，且 `bool` 会被整数校验拒绝但报错不是双语。 | `-1`、`2**32` 未被拒绝；`True` 抛出单语 `TypeError`，未满足双语边界错误。 | 请求构造和请求反序列化统一限制为整数 `0..2**32-1`，布尔值、负数和上界外值返回双语 `ValueError`。 | 新测试拒绝 `-1`、`2**32`、`True`，接受 `0` 与 `2**32-1`。 |
| 4 | FIXED | 观测隐式快路径在残差空间直接使用目标权重；目标 σ需按 `∂r/∂u` 转到残差权重。 | RED golden reference：`u=a*x+u/2`、`x=[1,2,3]`、单位权重下，被测方差 `1/14`，显式模型解析方差 `1/56`，χ²也不一致。 | 对已知权重按当前参数解迭代使用 `w_r=w_u/(∂r/∂u)^2`，由原线性残差快路径拟合并计算协方差/χ²。 | 新测试对照显式方差 `1/56` 与 χ²；既有隐式性能与策略回归 41 passed，D8 快路径仍满足 1 秒检查。 |
| 5 | 已满足 | 实际采样种子已写入 `details["mcmc_refinement"]["seed"]`，桌面总结器已读取该字段。 | 源码确认：`datalab_core/mcmc_refine.py` 写入 `mcmc_result.seed`；`fitting/report.py` 输出双语种子行。 | 无需改动。 | `tests/test_fd_l2_remaining.py::test_desktop_mcmc_records_actual_generated_seed` 与摘要测试通过。 |

## 改动文件

- `datalab_core/fitting.py`
- `fitting/hp_fitter.py`
- `fitting/implicit_model.py`
- `fitting/model_comparison.py`
- `fitting/model_selector.py`
- `fitting/runner.py`
- `tests/test_fd_final_r1_corefit.py`
- `docs/superpowers/plans/2026-10-11-full-debug/reports/final-r1-corefit.md`

## 验收结果

- `tests/test_fd_final_r1_corefit.py tests/test_fd_l2_*.py tests/test_fd_l7b_*.py tests/test_fitting_scipy_reference.py tests/test_mcmc*.py` → 188 passed, 2 skipped。
- `tests/test_implicit_model.py tests/test_implicit_performance_regression.py tests/test_implicit_d8_runner_regression.py` → 41 passed。
- 最终定向复跑（新增测试、L2 绝对 σ、SciPy reference、L7b cancellation）→ 53 passed。
- `/Users/fanghao/Code/data_extrapolation_gui/DataLab-review/.worktrees/_fd-tools/accept_lane.sh fr1-corefit` → 2,105 passed, 2 skipped, 0 failed；Ruff rc=0；mypy 对 97 个源文件无问题；脚本退出码 0。
- `$PY -m ruff check` 本轮变更的 Python 文件 → 通过。
- `$PY -m mypy shared fitting extrapolation_methods datalab_latex` → 通过。
- `git diff --check` → 通过；`fitting/hp_fitter.py` 930 行，`fitting/implicit_model.py` 990 行，均未超过基线。

## 已有测试改动

- 无。

## 越界修改

- 无。

## 验收说明与遗留

- 验收脚本尝试把日志写入 worktree 外的 `_fd-tools/out/accept-fr1-corefit.txt`，沙箱拒绝该写入；脚本的测试、Ruff、mypy 仍实际运行且退出码为 0，结果保留在本轮命令输出中。
- 验收报告中的 2 个 skip 和 3 个 pytest warning 均为既有测试/环境提示；无失败项。
- 未提交、未推送、未切换分支；仅修改当前 lane 工作区。
