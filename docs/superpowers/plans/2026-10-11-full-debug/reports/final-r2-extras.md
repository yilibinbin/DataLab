# 终审修复第 2 轮 · extras（协调者完成）

来源：复审 r1 的会话内替代审查（经用户同意代替缺席的 Antigravity 席位，非独立于会话模型）。各项改动都只有几行，由协调者按 TDD 完成。

| 项目 | 根因 | RED 证据 | 修复 | GREEN 证据 |
|---|---|---|---|---|
| Important：Web 拒绝 7–12 的 LaTeX 分组大小 | 第 1 轮 B25 把分组上限写成 6，表单 `max="12"`、桌面 `setRange(0, 12)` | `tests/test_fd_final_r2_extras.py`：4 个字段的 7、12 均被拒；模板上限与校验常量不一致 | 常量 `WEB_LATEX_GROUP_SIZE_MAX = 12`，测试约束模板与常量一致 | 通过 |
| Minor：显示位数为 0 时由“使用默认值”变为报错 | 位数字段 `minimum=1`；原逻辑 `or 12`/`or 10` 把 0 视为默认 | 4 个字段的 0 被拒 | 位数字段 `minimum=0` | 通过 |
| Minor：错误信息暴露内部字段名 | 消息直接拼接表单 name | `fit_latex_group_size` 出现在消息中 | 字段 → 中英文标签映射 | 通过 |
| Minor：求根 MC 预检口径与核心不同 | Web 用方程行数作乘数；核心按“样本数 × 根数”（方程组每个未知量一项，`root_solving/solver.py:963`，`uncertainty_policy.py:105`） | 超定方程组（3 个方程、2 个未知量）20000 样本被误拒（60000 > 50000） | 乘数改为未知量个数 | 通过；第 1 轮“2×25001 被拒”用例仍通过 |
| Minor：Windows runner 上的 `python3` | 验签作业无 `setup-python`，`python3` 在 Windows 可能是商店别名或不存在 | 静态测试 | 增加固定到提交的 `actions/setup-python` 步骤，改用 `python` | 通过；YAML 解析通过 |
| Minor：重新提交回退使用可被遮蔽的 `form.submit()` | 表单内名为 `submit` 的控件会遮蔽该方法 | 静态测试 | `HTMLFormElement.prototype.submit.call(form)` | 通过；`node --check` |

记入台账、不改：dof=0 时缩放协方差的警告措辞是“病态/奇异”（`fitting/hp_fitter.py:372–386`，文件已到行数上限）；结果正确（NaN），仅措辞。
