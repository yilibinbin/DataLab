# 终审修复第 2 轮：corestat

状态：DONE_WITH_CONCERNS

## 条目

| 条目 | 根因 | RED 证据 | 修复 | GREEN 证据 |
|---|---|---|---|---|
| 1 求根判据一致 | 局部候选阈值随邻域残差无上限放大，最终校验却使用基础阈值；伪极小值导致整个扫描结果失败。 | 新测试抛出残差 `0.50000166` 超限，阈值仅 `1e-20`。 | 限制缩放残差阈值只在小函数尺度时收紧；将实际候选阈值保存并供最终校验复用。 | 新测试返回唯一根 `0.25`；第 1 轮缩放根测试通过。 |
| 2 窄区间极小值 | 黄金分割以绝对尺度 1 作为终止尺度，窄区间尚未精化便停止。 | 新测试扫描 `[0,1e-20]` 报“扫描区间内未找到根”。 | 终止条件改为 `mp.eps` 乘边界/区间变量尺度。 | 新测试找到解析根 `1.414213562373095e-21` 附近，误差小于 `1e-32`。 |
| 3 Bootstrap 种子 | Web 复用限制 19 位数值的通用整数解析器。 | 19 位种子 `9223372036854775807` 触发解析错误；巨大科学计数输入只得到通用整数错误。 | 增加仅供 Bootstrap 种子的非负十进制整数解析，错误保持双语；精度/位数继续使用既有解析器。 | Web 选项构造接受 19 位种子；`1e100000000` 被拒绝并返回双语 seed 错误。 |
| 4 workflow 输入 | 校验命令直接把 `${{ inputs.version }}` 插入 shell 脚本。 | 回归断言在 Verify 步骤的 `run:` 块发现 GitHub 输入表达式。 | 通过步骤 `env:` 传入版本，并在双引号路径中展开变量。 | 静态 workflow 回归测试通过。 |
| 5 Bootstrap 次数 | 上下限检查只在显式 `raw` 分支执行，默认值和空值直接返回。 | `None` 配 `maximum=1000`、空串配 `maximum=1000`、默认值 `100001` 均未抛错。 | 对解析后的生效次数统一检查全局下限、全局上限和调用方 `maximum`。 | 三种回归输入均按预期抛出双语 `ValueError`。 |
| 6 外推警告 | 已双语的定义域错误被整条复制进中英文警告参数。 | RED 断言发现英文段包含中文“幂律定义域错误”。 | 用 `_split_dual` 分开异常，再构造逐行双语警告。 | 回归测试确认中英文段各自只含对应语言。 |

## 历史对照

使用 `git show e628846:root_solving/solver.py` 与 `git show main:root_solving/solver.py` 加载历史求解器源码并执行同一组三个输入。`e628846` 的高尺度反例返回唯一 `0.25`，窄区间例返回约 `1.4e-21`，但病态缩放方程额外返回错误候选约 `1.409090909`；`main` 的高尺度与窄区间反例分别返回单根 `0.25` 和约 `1.4e-21`，病态缩放方程返回两个近重复的 `sqrt(2)`。当前版本的高尺度和窄区间回归均通过，第 1 轮 `1e-100*(x^2-2)` 测试也通过并返回 `sqrt(2)`。

## 改动文件

- `.github/workflows/update-manifest.yml`
- `app_web/logic/common.py`
- `app_web/logic/statistics_advanced.py`
- `root_solving/residuals.py`
- `root_solving/solver.py`（1116 行，未超过基线）
- `shared/extrapolation_engine.py`
- `shared/statistics_workflow_specs.py`
- `tests/test_fd_final_r2_corestat.py`
- `docs/superpowers/plans/2026-10-11-full-debug/reports/final-r2-corestat.md`

## 验收

- 新增与第 1 轮回归及指定 root/L3/L8a 测试：`536 passed`，命令为 `pytest -q -p no:cacheprovider --timeout=600 -n 2 tests/test_fd_final_r2_corestat.py tests/test_fd_final_r1_corestat.py tests/test_root*.py tests/test_fd_l3_*.py tests/test_fd_l8a_*.py`。
- `ruff check` 所有改动 Python 文件：通过。
- `mypy shared fitting extrapolation_methods datalab_latex`：97 个源码文件通过。
- `git diff --check`：通过。
- `solver.py` 行数：1116。
- `accept_lane.sh fr2-corestat`：未完成。脚本无法访问 `/dev/fd/62`，也无法写入 `_fd-tools/out/accept-fr2-corestat.txt`；其自动收集的 63 个测试长时间没有摘要输出，人工中断后脚本报告 `pytest rc=1`，没有可用的失败列表。lane 脚本后续 ruff、mypy 步骤通过。定向 536 项验收已独立通过。

## 已有测试改动

- 无。

## 越界修改

- 无；测试和本报告在任务要求的交付范围内。

## 风险与遗留

- `accept_lane.sh` 的自动收集测试结果无法确认；需在可访问其日志目标、且能观察 pytest 输出的环境中重跑该脚本。

## 协调者验收发现的回归与修正
- 实现者的验收“63 个测试文件长时间无摘要”。协调者复跑同样卡住：一个 xdist worker 满 CPU 运行 54 分钟，pytest 600 s 超时无法打断；`sample` 栈为 `mpd_qexport_u`/`_mpd_shortdiv_b`/`long_vectorcall`（Decimal→int 展开巨大整数）。
- 根因：本轮为“默认次数也检查上限”重写 `parse_bootstrap_resample_count` 时，把 `int(parsed)` 移到了上下限比较之前，重新引入第 1 轮已修复的 B24（`1e1000000000` 展开为十亿位整数）。第 1 轮回归测试 `test_bootstrap_count_compares_decimal_before_integer_conversion` 正是卡住的那个。
- 修正（协调者）：显式输入与默认值都以 `Decimal` 比较上下限与 `maximum`，最后才 `int()`。第 1 轮 webback + 第 1、2 轮 corestat 测试 62 passed / 2.1 s。
- 同类排查：Web 输入边界上其余 `int()`（`_parse_int` 先判量级；新 `_parse_bootstrap_seed` 只接受纯数字文本，受 Python 4300 位上限保护）无此问题。
- 另：结束了第 1 轮 Codex 任务遗留的 5 个孤儿 pytest 进程（所在 worktree 已删除，其中 2 个持续满 CPU 约 5 小时）。
