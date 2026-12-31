# final-r4-desktop 报告
状态：DONE_WITH_CONCERNS

## 条目

| ID | 结果 | 根因 | RED 证据 | 修复 | GREEN 证据 |
|---|---|---|---|---|---|
| C5 | FIXED | 工作台预览由 120 ms 单次定时器刷新；点击放大时直接使用缓存前缀，而复制回调读取编辑器全文，导致显示 `x+1`、复制 `x+2`。预览还没有记录打开时的文档版本。 | `tests/test_fd_final_r4_desktop.py::test_workbench_preview_flushes_pending_refresh_before_open_and_copy_matches` 失败：`assert 'x+1' == 'x+2'`；`test_formula_preview_copy_rejects_editor_revision_changes` 失败：剪贴板得到 `x+2` 而非空。 | `FormulaPreviewLabel` 打开前停止并立即执行待处理刷新；`_PreviewText`/`_FormulaRows` 传递 `QTextDocument.revision()` 与弱引用版本读取器；Copy 发现版本变化时不写剪贴板，显示 `公式已修改，请重新打开预览。 / The formula has changed; reopen the preview.` | 专门回归通过；相关测试集合 `167 passed`；accept_lane `699 passed, 1 warning`。 |
| C6 | FIXED | 带有编辑器绑定 `copy_source` 的 `_PreviewText` 直接作为 `RenderRequest.source`，进入全局 LRU 后缓存间接持有编辑器。 | `tests/test_fd_final_r4_desktop.py::test_formula_renderer_cache_does_not_retain_editor_or_subclass_source` 失败：缓存请求的 `source` 类型为 `app_desktop.formula_preview._PreviewText`，非普通 `str`。 | 所有 desktop 渲染入口及 renderer 缓存边界显式转换为普通 `str`；复制回调仅保留在预览控件/对话框；版本读取器使用 `weakref`。 | 回归验证缓存请求 `type(source) is str` 且释放编辑器后弱引用失效；相关测试集合 `167 passed`；ruff 通过。 |
| T6 | FIXED | `deadline` 在创建 `QProgressDialog` 前计算，冷启动字体加载等开销会消耗检查预算。 | 临时将 deadline 行恢复旧位置后运行 `test_qt_check_deadline_starts_after_progress_dialog_creation`，失败：出现 `检查更新失败 / Update check timed out`；另一个原始计时用例改造前依赖 `time.sleep(0.4)`。 | deadline 移到进度对话框创建完成、worker/thread 启动之前；r1 参数化 4 组合改为事件控制，移除墙钟裕量依赖。 | r1 计时用例 4 组合通过；冷进程连续 10 次均 `4 passed`（每次约 1.39–1.66 s）；专门回归及相关集合通过；accept_lane `699 passed, 1 warning`。 |

## 改动文件

- `app_desktop/formula_preview.py`
- `app_desktop/formula_renderer.py`
- `app_desktop/workbench_formula_panel.py`
- `app_desktop/update_controller.py`
- `tests/test_fd_final_r1_desktop.py`
- `tests/test_fd_final_r4_desktop.py`
- 本报告：`docs/superpowers/plans/2026-10-11-full-debug/reports/final-r4-desktop.md`

## 验证

- `QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 $PY -m pytest -q -p no:cacheprovider --timeout=600 tests/test_fd_final_r4_desktop.py tests/test_fd_final_r1_desktop.py tests/test_fd_final_r2_desktop.py tests/test_fd_final_r3_desktop.py tests/test_formula_preview_dialog.py tests/test_formula_preview_rendering.py tests/test_desktop_workbench_formula_panel.py tests/test_update_controller.py` → `167 passed`。
- `/Users/fanghao/Code/data_extrapolation_gui/DataLab-review/.worktrees/_fd-tools/accept_lane.sh fr4-desktop` → `699 passed, 1 warning`; ruff `All checks passed!`。
- `$PY -m ruff check app_desktop/formula_preview.py app_desktop/workbench_formula_panel.py app_desktop/formula_renderer.py app_desktop/update_controller.py tests/test_fd_final_r4_desktop.py tests/test_fd_final_r1_desktop.py` → `All checks passed!`。
- T6 冷进程 10 次：`for i in $(seq 10); do $PY -m pytest tests/test_fd_final_r1_desktop.py::test_qt_check_progress_and_timeout_are_manual_only -p no:cacheprovider -q; done` → 10/10 成功，每次 4 passed。

## 已有测试改动

- `tests/test_fd_final_r1_desktop.py::test_qt_check_progress_and_timeout_are_manual_only` — 用 `threading.Event` 控制阻塞/放行，保留 manual/timeout 四种参数组合，避免 `time.sleep` 墙钟裕量造成冷启动误判。

## 越界修改

- 无。`views/helpers.py` 与 `views/root_solving.py` 无需修改；渲染边界修复集中在点名的 preview/renderer 文件。

## 风险与遗留

- `accept_lane.sh` 在当前受限沙箱打印 `/dev/fd/62: Operation not permitted` 和输出文件 `tee` 权限提示，但脚本继续完成，pytest/ruff 返回码均为 0。
- 代码审查未发现高危或阻断问题；`_ordinary_str` 在两个窄范围模块各保留一份小助手，属于低风险重复。
- 未提交、未 push、未切分支；改动留在当前工作树供协调者验收。

## 协调者验收补记（2026-12-18）

- 首个任务（gpt-6.1-sol）因本地代理 404 在 12 秒内失败、未改文件；本报告来自改用 gpt-6.1-terra high 的重跑。
- 协调者小修两处：
  - “公式已修改”提示原用 `_dual_msg` 同时显示中英文，改为 `self._tr(...)` 按界面语言显示，与对话框其余提示一致；测试改为英文宿主窗口下断言只显示英文，修改前失败、修改后通过。
  - `formula_renderer.py` 用 `dataclasses.replace(request, source=...)` 代替手工逐字段重建 `RenderRequest`，以免将来新增字段时被遗漏。
- 复验：C5/C6/T6 及相关集合 86 passed；T6 计时用例冷进程连续 5 次均 4 passed；`accept_lane.sh fr4-desktop` 699 passed，ruff 通过。
