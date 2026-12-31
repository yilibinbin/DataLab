# L6b · 桌面端运行生命周期与可访问性

**目标：** 高级统计不再冻结界面且可停止；长任务有进度与耗时反馈；工具栏 Run/Stop 正确反映状态；“?” 帮助按钮对读屏与键盘可用。

## 文件所有权

- `app_desktop/window_extrapolation_mixin.py`（统计分发、运行/停止状态；L9 也在改该文件的退出/worker 登记部分，约 112–119、763–782 行，请不要改那两段）
- `app_desktop/window_statistics_mixin.py`
- `app_desktop/workers_core.py`、`app_desktop/workers_qt.py` 中**统计 worker** 相关部分（L2 在改拟合任务构建部分）
- `app_desktop/workbench_toolbar.py`、`app_desktop/workbench_results.py`、`app_desktop/shell_layout.py`
- `app_desktop/views/helpers.py`；各视图中“?”帮助按钮的创建处（`views/extrapolation.py` 约 63–74 行、`panels.py` 约 765–768 行，以及 fitting / root / error 视图里复用的位置）
- 测试：`tests/test_fd_l6b_*.py`

---

## 条目

### L6b-1 · P1-8 / S23 五个高级统计工作流在 Qt 主线程同步运行，冻结界面且无法取消（High）

- **证据：** `app_desktop/window_extrapolation_mixin.py` 约 28–34 行 `_DIRECT_STATISTICS_WORKFLOWS`（bootstrap_confidence_intervals、covariance_correlation、grouped_statistics、hypothesis_tests、time_series_rolling），约 390–395 行内联调用 `self._run_statistics_mode(...)`，绕过 `CalcWorker`/`QThread`；`app_desktop/window_statistics_mixin.py` 约 368、504、607、800、1158、1254 行在 GUI 线程直接 `create_core_session_service().submit(...)`，且都不传 `cancellation_checker`。其他模式（`workers_core.py` 多处）都传 `cancellation_checker=_service_cancel_requested`。
- **期望：** 五个工作流全部走后台 worker（复用现有 `CalcWorker` 模式或新增统计 worker，保持一致），worker 入口进入 `precision_guard`，传入取消检查器，结果经信号回到 GUI 线程渲染；Stop 按钮能取消；运行状态（按钮、徽章、状态栏）与其他模式一致；错误显示路径不变。
- **测试：** 对每个工作流用一个慢速的假 service（`submit` 中循环调用 `check_cancelled()` 或 sleep 分段）：运行期间 GUI 事件循环仍能处理定时器（证明未阻塞）；点击 Stop 后 service 观察到取消且界面回到空闲；正常完成后结果被渲染。

### L6b-2 · S3 长任务除静态 “Running” 外没有进度反馈（Medium）

- **证据：** 运行中只有按钮翻转、`workbench_results.py` 约 284、332 行的“计算中/Running”徽章、`shell_layout.py` 约 37–39 行状态栏文字；没有进度条、忙碌指示或耗时。
- **期望：** 任一计算 worker 运行时，在结果概览或状态栏显示不确定进度指示与耗时标签（`QElapsedTimer` + 1 秒 `QTimer`，格式如 `00:42`）；完成/取消/出错时停止并隐藏。
- **测试：** 启动假 worker → 指示可见、耗时标签随时间更新（可 patch 计时源）；结束 → 隐藏、计时器停止。

### L6b-3 · S4 工具栏 Run/Stop 不反映运行状态，工具栏 Run 会静默停止任务（Medium）

- **证据：** `app_desktop/workbench_toolbar.py` 约 169–192 行两个按钮始终可见、从不切换；`run_calculation()` 在 worker 运行时调用 `_stop_current_worker()`（`window_extrapolation_mixin.py` 约 180–184 行），所以运行中点击工具栏“Run”会无确认地停止任务。工具栏还引用了不存在的方法名 `run_extrapolation` / `stop_calculation`。
- **期望：** 用同一个运行状态驱动工具栏：空闲时 Run 可用、Stop 不可用（或隐藏）；运行中 Run 不可用（或隐藏）、Stop 可用。工具栏 Run 永远不会停止正在运行的任务。删除对不存在方法名的引用。配置栏主按钮已有的 `_set_button_to_stop_mode` / `_set_button_to_run_mode` 是切换点。
- **测试：** 生命周期中工具栏按钮的 enabled/visible 状态；运行中触发工具栏 Run 不会取消任务。

### L6b-4 · A11Y-DESKTOP / S22 “?” 帮助按钮对读屏只暴露 “?”，且部分不可 Tab 聚焦（Medium）

- **证据：** `views/extrapolation.py` 约 63、74 行，`panels.py` 约 765–768 行（`use_file_hint_btn` 设置 `Qt.NoFocus`），`views/helpers.py` 约 74、103 行。工具栏按钮已正确设置 `setAccessibleName/Description`（`workbench_toolbar.py` 约 86–95 行）。
- **期望：** 每个 “?” 按钮有按主题区分的双语 accessibleName/Description（例如“帮助：外推方法 / Help: extrapolation method”），可 Tab 聚焦（去掉 `NoFocus`），切换语言时同步更新。
- **测试：** 遍历所有模式下窗口中文本为 “?” 的按钮：accessibleName 不是 “?”、focusPolicy 不是 `NoFocus`；切换语言后名称改变。

---

## 完成定义

4 个条目均有结论；第 6 节验证全部执行；报告已提交。
