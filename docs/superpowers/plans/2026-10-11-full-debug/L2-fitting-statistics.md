# L2 · 拟合统计语义

**目标：** 修正“已知绝对 σ”加权拟合的协方差语义（用户已决定：**绝对 σ 为默认**，另提供“按 √χ²_red 缩放”选项），同步修正 AIC/BIC 口径、参数约束校验、MCMC 可复现性，以及 Web 普通拟合的标题选项。

## 文件所有权

- `fitting/hp_fitter.py`、`fitting/auto_models.py`、`fitting/implicit_model.py`、`fitting/statistics.py`、`fitting/constraints.py`、`fitting/mcmc_fitter.py`、`fitting/model_selector.py`、`fitting/runner.py`、`fitting/model_comparison.py`
- `shared/fitting_uncertainty.py`、`shared/fitting_engine.py`
- `datalab_core/fitting.py`、`datalab_core/mcmc_refine.py`、`datalab_core/recipes.py`（仅拟合选项字段）、`datalab_core/workspace_v2.py`（仅当选项需要持久化）
- 桌面：`app_desktop/views/fitting.py`、`app_desktop/window_fitting_*_mixin.py`、`app_desktop/workers_core.py` 中**构建拟合任务**的部分（L6b 也在改该文件的统计 worker 部分，请只动拟合相关代码块）
- Web：`app_web/logic/fitting.py`、`app_web/templates/fit.html`、`app_web/static/js/i18n.js`（只加你需要的键，放在拟合相关键旁边）
- `shared/ui_specs.py`、`shared/help_specs.json`（新增选项的规格与帮助）
- 报告导出中声明误差口径所需的最小改动：`fitting/report.py`、`app_desktop/fitting_latex_writer.py`
- 测试：`tests/test_fd_l2_*.py`；更新把旧（错误）行为当正确的已有拟合测试

---

## 条目

### L2-1 · P0-3 已知绝对 σ 的协方差被错误乘以 χ²/dof（Critical）

- **证据：** σ 在 `shared/fitting_uncertainty.py` 中变成权重 `1/σ²`；三条协方差路径都无条件乘 reduced χ²：`fitting/hp_fitter.py` 约 352–353 行 `noise = chi2 / dof`、`fitting/auto_models.py` 约 350–370 行、`fitting/implicit_model.py` 约 828–857 行。参考例：完美直线 `y = 2x + 1`，`x = [0, 1, 2, 3]`，每点 σ = 0.1，当前给出全零参数误差。
- **用户决定的语义：**
  - 加权（有 σ）且**未勾选缩放**（默认）：`cov = (JᵀWJ)⁻¹`，不乘 χ²/dof（绝对 σ，SciPy 的 `absolute_sigma=True`，ROOT/Minuit 与 PDG 惯例）。
  - 加权且**勾选“按 √χ²_red 缩放参数误差”**：`cov = (JᵀWJ)⁻¹ · χ²/dof`（相对权重口径）。
  - 不加权：`cov = (JᵀJ)⁻¹ · χ²/dof`（保持现状，用残差估计噪声）。
- **实现要求：**
  - 在请求模型（`datalab_core/fitting.py`）中新增布尔选项，建议命名 `scale_errors_by_reduced_chi2: bool = False`（若仓库已有更贴切的命名约定可调整，但三条路径和两个前端必须一致）。旧的 workspace/recipe 中没有该字段时取默认值。
  - 三条协方差路径共用**一处**策略函数（例如放在 `shared/fitting_uncertainty.py`），不要三处各写一份。
  - `FitResult`（或其元数据）记录本次使用的口径，供报告/界面显示；LaTeX/文本报告在使用缩放时注明 “errors scaled by √χ²_red / 误差已按 √χ²_red 缩放”。
  - `param_errors_stat` 与 `param_errors_sys` 保持分离；系统误差逻辑不因此改变。
  - 桌面与 Web 都加复选框（仅在加权时有效/可用）：中文“按 √χ²_red 缩放参数误差”，英文 “Scale parameter errors by √χ²_red”；规格写进 `shared/ui_specs.py`，帮助写进 `shared/help_specs.json`（说明两种口径的区别与适用场景）。
- **测试（金标准，解析解）：**
  - 上述完美直线、σ = 0.1：截距标准误 = √0.007 ≈ 0.0836660027，斜率标准误 = √0.002 ≈ 0.0447213595（`(XᵀX)⁻¹` 对角元 0.7 与 0.2，乘 σ² = 0.01）。三条路径（普通 hp_fitter、auto_models、implicit_model——用等价的隐式写法）都要测。
  - 勾选缩放时：对一组非完美数据，误差 = 绝对口径误差 × √(χ²/dof)。
  - 不加权路径结果不变。
  - 该选项经 workspace/recipe 往返后保持。

### L2-2 · 绝对 σ 下的 AIC/BIC 口径（随 L2-1 一起定义）

- **证据：** `fitting/statistics.py` 约 54–86 行总是用 `n·ln(χ²/n) + 2k` 口径（适用于噪声未知）。σ 已知时应使用基于 χ² 的似然。
- **期望：** σ 已知（加权且未缩放）时 `AIC = χ² + 2k`、`BIC = χ² + k·ln n`（省略与模型无关的常数项，并在 docstring 写明）；噪声未知（不加权或勾选缩放）时保持现有公式。模型比较与 auto-fit 使用同一口径；同一次比较中所有候选模型必须用同一口径（混用时报错或统一）。
- **测试：** 已知 χ²、k、n 时两种口径的数值；auto-fit 选择在新口径下仍然一致。

### L2-3 · NUM-FIT-002 参数约束不校验 min ≤ max，组合结果可越界（Medium）

- **证据：** `fitting/constraints.py` 约 76–92、140–176 行：`initial=5, min=10, max=0` 被接受，`compose()` 返回 `a=0`，违反下界 10。
- **期望：** 构造 `ParameterState`（或等价入口）时校验：边界有限（或明确的 ±inf 表示无界）、`min ≤ max`，违反时双语 `ValueError`；`initial`/`fixed` 在边界外时报错或夹取并给出警告（先看已有测试与 UI 行为再决定，但**任何情况下 `compose()` 都不能返回越界值**）。
- **测试：** `min > max` 被拒绝；`compose()` 结果始终在边界内；已有单边夹取测试保持通过。

### L2-4 · MCMC 没有有效种子，结果不可复现（Low）

- **证据：** `fitting/mcmc_fitter.py` 约 92–101、181–189 行；`datalab_core/mcmc_refine.py` 约 206–215 行没有 seed 接口。
- **期望：** MCMC 接受可选 `seed`；未提供时生成一个随机种子；**实际使用的种子**记录在结果中，并在显示 MCMC 结果的地方展示（桌面与 Web，如果两端都有 MCMC 结果展示）；同一种子两次运行结果完全相同。请求模型/recipe 支持该字段。
- **测试：** 同种子结果一致；不同种子不同；未给种子时结果中有有效种子，用它重跑得到相同结果。（emcee 已安装。）

### L2-5 · UX-WEB-FIT-001 Web 普通拟合读取了标题却始终输出固定英文标题（Low）

- **证据：** `app_web/templates/fit.html` 约 176–190 行有 caption 输入；`app_web/logic/fitting.py` 约 489、763–765 行计算了 `_table_caption`，但三个表固定使用 `Fitted Parameters`、`Goodness of Fit Metrics`、`Fitting Diagnostics`；比较模式正确使用了 caption。
- **期望：** 普通拟合也应用用户标题（与比较模式和桌面端行为一致；先看桌面端如何处理多表标题，保持一致的命名方式，例如“<标题> — Fitted Parameters”）。
- **测试：** 勾选使用标题并填写后，生成的 LaTeX 中包含该标题；未勾选时保持默认标题。

---

## 注意

- 修改协方差默认值会让一些已有加权拟合测试的期望数值变化。逐个确认它们是在断言旧的错误行为，再更新，并全部列入报告。
- 不要改动 SSE 取消相关代码（L7 会在 `hp_fitter.py` 的迭代循环里加取消检查点，请不要重排该循环结构）。

## 完成定义

5 个条目均有结论；第 6 节验证全部执行（包括 mypy）；报告已提交。
