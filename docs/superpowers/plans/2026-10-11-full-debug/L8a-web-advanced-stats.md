# L8a · Web 高级统计（功能补齐，Wave 2）

**目标：** Web 统计页提供与桌面一致的五个高级工作流：bootstrap 置信区间、协方差/相关矩阵、分组统计、假设检验、时间序列滚动统计。请求构建、表格解析、参数枚举/默认值/上限只有一份实现，桌面与 Web 共用。

**前提：** 本 lane 基于 Wave 1 全部合并后的集成分支。L4 已提供 Web 精度与工作量上限 helper（见 `app_web/logic/common.py`），L5a 已确立 CSV“默认原始精度 + 按显示导出”的约定与 i18n 键闭包测试。先读这些现状再动手。

## 文件所有权

- 新建 `datalab_core/statistics_table_input.py`（表格解析，UI 无关，禁止导入 Qt/Flask）
- 新建 `datalab_core/statistics_workflow_requests.py`（五个工作流的请求构建）
- `shared/ui_specs.py`（或新建 `shared/statistics_workflow_specs.py`）：五个工作流的枚举、默认值、上下限常量
- 桌面：`app_desktop/window_statistics_mixin.py`、`app_desktop/views/statistics.py`——**只做“改为调用共享实现”的替换**，行为不变
- Web：`app_web/templates/stats.html`、新建 `app_web/templates/partials/stats_results.html`、新建 `app_web/logic/statistics_advanced.py`、`app_web/logic/statistics.py`（分派）、`app_web/blueprints/pages.py` 的 `stats` 路由、`app_web/static/js/i18n.js`（`stats.*` 区段）
- `docs/web/statistics.zh.md`、`docs/web/statistics.en.md`
- 测试：`tests/test_fd_l8a_*.py`

---

## 已知事实（调研结果，行号基于 Wave 1 之前，以实际代码为准）

- 桌面五个工作流：`app_desktop/window_statistics_mixin.py` 中 bootstrap 约 1214–1346、matrix 约 570–669、grouped 约 461–568、hypothesis 约 1076–1212、time-series 约 749–982 行。**没有** request builder，都是内联构造 `ComputeJobRequest(mode=JobMode.STATISTICS, inputs={"workflow_mode": ..., ...}, options=JobOptions(...))`。核心路由 `datalab_core/statistics.py` 约 615 行 `run_statistics`。无 Qt 的完整请求示例：`tests/test_example_workspaces.py` 约 350–600 行。
- 输入类型规则：布尔必须是真 `bool`；数值以字符串传；`resample_count`、`fitted_parameter_count` 必须是 `int`。空 `parallel` 映射表示 AUTO（会启动进程）——**Web 必须显式传 `{"mode": "serial"}`**（`shared/parallel_config.py` 的 `ParallelMode.SERIAL`）。
- 可复用的 UI 无关解码：`build_statistics_result_snapshot(kind, payload, ...)`（statistics.py 约 1104）、`render_statistics_snapshot_outputs(snapshot) -> (text, csv_rows, csv_headers)`（约 1320）。
- LaTeX：bootstrap / hypothesis / time-series 在 `statistics_utils.py`（约 453、711、569 行，写文件并返回路径）；matrix / grouped 在 `datalab_latex/latex_tables_statistics_matrix.py`、`latex_tables_statistics_grouped.py`（返回字符串）。PDF 用 `compile_latex_safe`。
- 绘图：`shared/plotting.py` 中 bootstrap 分布图、相关热图、分组均值概览、时间序列图的 spec/render 函数（调研行号：875/1980、598/1901、1163、546/1225）。
- 需要抽到 UI 无关层的桌面纯函数：保留文本/空单元格的表格解析 `_statistics_raw_table_preserving_cells`（mixin 约 155–192，按表头行选择 tab/逗号/分号，否则按空白分割）、时间序列 token 解析（约 199–240，拒绝内嵌 σ）、列转字符串（约 113–126）、多列 payload 合并（bootstrap 约 1291–1299、time-series 约 910–934）。
- 桌面控件与默认值（`app_desktop/views/statistics.py`）：value 列默认 `"A"`（逗号分隔）；sample 复选框默认不勾选；bootstrap 目标 mean|median|trimmed_mean|std|variance、置信度只读 0.95、重采样 100–100000 默认 2000、种子可空、trim 仅 trimmed_mean 显示；matrix 缺失策略 listwise（默认）|pairwise；grouped 分组列（必填）、σ 列、模式 mean|descriptive|weighted_sigma、加权方差、trim；hypothesis 检验 5 种、第二列默认 `"B"`、零假设参数默认 `"0"`、备择 two_sided|less|greater、alpha 默认 0.05、期望来源 counts|probabilities、拟合参数个数 0–100；time-series 方法 rolling_mean|rolling_median|rolling_std|ewma、时间列、窗口 1–100000 默认 3、min_periods 默认 3、对齐 right|center、分母 sample|population、EWMA 参数 alpha|span 值 0.5、adjust 默认关。
- Web 现状：`/stats` 只有标准统计（mean|descriptive|weighted），没有工作流选择器和列选择；`app_web/logic/statistics.py` 的 `_run_statistics` 被 `@mpmath_synchronized` 包裹；GET 请求不得导入 `app_web.logic.statistics`（`tests/test_app_web_baseline_contracts.py` 约 174–208 有约束）；路由清单测试 `tests/test_app_web_route_inventory.py` 精确匹配（本 lane 不新增路由）。

---

## 任务

### L8a-1 · 共享规格、表格解析与请求构建

1. 把五个工作流的枚举、默认值、上下限放到共享规格模块，桌面视图改为引用它们（控件行为不变）。
2. 新建 `datalab_core/statistics_table_input.py`：迁移上面列出的桌面纯函数（保持语义），桌面 mixin 改为导入使用。
3. 新建 `datalab_core/statistics_workflow_requests.py`：每个工作流一个构建函数，输入为解析后的表格 + 一个 frozen dataclass 选项对象，输出 `ComputeJobRequest` 列表（bootstrap 与 time-series 按列拆分请求）以及合并结果所需的信息；多列结果合并也放在这里。桌面 mixin 改为调用这些函数。
- **测试：** 对每个工作流，用 `tests/test_example_workspaces.py` 中的输入构造请求，断言与桌面原内联代码生成的 `inputs` 完全相同（先写这个“等价性”测试并在迁移前通过，迁移后仍通过）；已有桌面统计测试全部通过（`tests/test_desktop_statistics_ui.py` 等）。

### L8a-2 · Web 统计页工作流

1. `stats.html` 增加工作流选择器（standard + 五个高级工作流），按选择显示对应字段（字段集合与桌面一致；枚举/默认值/上下限来自共享规格，通过模板上下文下发，不在模板里硬编码）。无 JS 时所有字段可见但服务器端按所选工作流只读取相关字段。
2. 新建 `app_web/logic/statistics_advanced.py`：解析表格 → 共享 builder → `create_core_session_service().submit(...)`（被 `@mpmath_synchronized` 包裹，精度与工作量上限使用 L4 的 helper；bootstrap 额外检查 `resample_count × 值个数` 不超过 Web MC 工作量上限）→ 快照解码 → 结果表、CSV（默认原始精度 + 按显示导出，遵循 L5a 约定）、LaTeX、可选图、可选 PDF。
3. `pages.stats` 路由按工作流分派（保持懒导入）；标准统计路径行为不变。
4. 把统计结果区块抽成 `app_web/templates/partials/stats_results.html`（标准与高级共用，`stats.html` 用 include 渲染）。
5. 错误：用户输入错误显示具体的双语消息（不要只显示通用键）。
6. i18n：所有新键中英文都有（L5a 的键闭包测试必须通过）。
- **测试（Flask 测试客户端，小数据）：** 每个工作流 POST 一次：结果表存在且关键数值与直接调用核心得到的结果一致；CSV 下载数据为原始精度；LaTeX 文本非空；hypothesis 的 chi_square_gof 与 welch_t 各一例；time-series 的 rolling_mean 与 ewma 各一例；bootstrap 固定种子可复现；非法参数（如 min_periods > window_size、resample_count 超上限）显示双语错误；GET `/stats` 不导入 logic 模块的约束仍然成立；标准统计 POST 结果不变。

### L8a-3 · 文档

- 更新 `docs/web/statistics.zh.md`、`statistics.en.md`：删除“仅桌面可用”的说法，描述五个工作流的 Web 用法与 Web 端上限。

---

## 完成定义

三个任务完成；等价性测试与桌面已有测试全部通过；第 6 节验证全部执行（含 mypy，若改了 `shared/`）；报告写到 `reports/l8a.md` 并提交。
