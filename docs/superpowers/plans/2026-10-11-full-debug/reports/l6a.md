# L6a 报告
状态：BLOCKED（审查指出的三项已修复；全验收被缓存写权限与系统字体环境阻塞）

## 条目
| ID | 结果 | 根因（1–2 句） | 修复摘要 | 新测试（文件::名称） | RED 失败摘要 |
|---|---|---|---|---|---|
| L6a-1（P0-1） | FIXED | 数值粘贴曾经过 binary64。 | 沿用 `6977a06` 的十进制文本保真修复，本轮纳入完整验收。 | `tests/test_fd_l6a_paste_fidelity.py` | 沿用原提交，本轮不声称重新执行其 RED。 |
| L6a-2（P1-6） | FIXED | 表结构/批量操作曾缺少 dirty 通知。 | 沿用 `1777daa` 的 dirty 接线，本轮纳入完整验收。 | `tests/test_fd_l6a_workspace_dirty.py` | 沿用原提交，本轮不声称重新执行其 RED。 |
| L6a-3 | FIXED | 构造时冻结的最小高度未随工作台样式/字体/嵌入布局更新，造成真实溢出；旧契约还检查整个表格而非实际 viewport。 | Qt 布局动态传播最小尺寸；表格/文本为 120px viewport 预留表头、边框和滚动条空间。契约检查活动可见视口、编辑器边界及下一卡片。 | `tests/test_fd_l6a_desktop_data.py::test_workbench_constants_viewport_and_card_geometry`、`test_constants_contract_ignores_hidden_inputs_but_detects_real_clipping` | 8 个真实工作台用例失败：表格 viewport=87<120，文本底686>编辑器底624；裁切反例未被旧 viewport 判定抓到。 |
| L6a-4 | FIXED | 上一轮逐行打开模态对话框偏离规格；原多行 mathtext 也仍存在于内联路径。 | 对话框支持多条 `(expression,lhs)`；逐行渲染后用 QPainter 纵向合成透明 PNG；一个对话框/一次 exec。内联复用同一路径；任一行失败整体 `ok=False`，清图并显示错误。 | `tests/test_fd_l6a_desktop_data.py::test_root_system_uses_one_dialog_and_combines_rendered_rows`、`test_root_inline_preview_uses_same_combined_rows_and_error_path` | 有效/无效第二行均产生2个对话框（应为1）；内联 lhs=['F']（应为 F_1/F_2）。 |
| L6a-5 | FIXED | 上一轮把所有表面的墨迹颜色都绑定到应用主题，且遗漏真实主题刷新接线。 | 内联颜色随主题；放大对话框固定浅色表面、深色墨迹。主题切换显式刷新公式面板，不标记 workspace dirty。 | `tests/test_fd_l6a_desktop_data.py::test_formula_surfaces_use_background_appropriate_ink`、`test_theme_switch_rerenders_inline_preview_without_marking_dirty` | 对话框请求颜色 `#f8fafc != #111827`；主题切换后捕获请求为空。 |

## 提交
- 未提交，由协调者提交。
- 已有提交，仅记录：`6977a06 fix(desktop): keep pasted decimals exact instead of rounding to binary64 [P0-1]`；`1777daa fix(desktop): mark workspace dirty on manual-table structure and bulk edits [P1-6]`。
- L6a-3：`app_desktop/constants_editor.py`、`app_desktop/workbench_visual_contract.py`；对应测试在 `tests/test_fd_l6a_desktop_data.py`。
- L6a-4：`app_desktop/formula_preview.py`（多行渲染/合成与对话框 API）、`app_desktop/views/root_solving.py`、`app_desktop/workbench_formula_panel.py`、`tests/test_desktop_root_solving_ui.py`；对应测试在 `tests/test_fd_l6a_desktop_data.py`。
- L6a-5：`app_desktop/theme.py`、`app_desktop/formula_preview.py`（表面配色）、`app_desktop/window.py`（主题刷新）；对应测试在 `tests/test_fd_l6a_desktop_data.py`。
- 报告：`docs/superpowers/plans/2026-10-11-full-debug/reports/l6a.md`。

## 验证
- 上一轮只运行48项测试，验证范围不足，不作为本轮完成依据。
- 本轮聚焦命令：`QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 /Users/fanghao/miniconda3/bin/python -m pytest -q -p no:cacheprovider tests/test_fd_l6a_desktop_data.py tests/test_formula_preview_dialog.py tests/test_formula_preview_rendering.py tests/test_desktop_root_solving_ui.py::test_root_formula_preview_uses_f_left_hand_side` → **51 passed in 24.79s**。
- 最终 `$PY -m pytest -q -p no:cacheprovider tests/test_fd_l6a_*.py` → **42 passed in 25.64s**（含已提交L6a-1/L6a-2回归及本轮全部lane测试）。
- `git diff --check` → exit 0。
- 本轮改动 Python 文件 ruff → All checks passed；`mypy shared fitting extrapolation_methods datalab_latex` → Success: no issues found in 92 source files。
- 额外 `mypy --follow-imports=silent --cache-dir=/private/tmp/l6a-mypy-round1 app_desktop/formula_preview.py` → Success: no issues found in 1 source file。修正局部分支的 `QPixmap | None` 类型声明、QByteArray字节提取的stub兼容性和QLabel子类字段限定，随后聚焦套件再次 **51 passed in 24.90s**。
- 指定 `/private/var/folders/p6/mbyd_p7d1md2wcqhq2g07tw00000gn/T/opencode/datalab-debug/accept_lane.sh l6a`：112个测试文件、`-n 2`，**13 failed, 1917 passed, 6 skipped, 3 warnings in 427.04s (0:07:07)**；`pytest rc=1`，ruff rc=0，mypy 92文件通过。脚本本身最后返回0，但不能把它视为pytest通过。
- `tests/test_update_controller.py::test_qt_window_update_download_runs_in_worker_thread` 单独重跑 → **1 passed in 0.20s**。
- `tests/test_update_controller.py` 整文件串行重跑 → **6 failed, 11 passed in 0.24s**；失败均在真实cache lock写入前被沙箱拒绝。
- `tests/test_latex_option_matrix.py -k root_solving` 串行重跑 → **6 failed, 12 passed, 78 deselected in 8.62s**；失败均为中文标题的STHeiti缺失。

## 已有测试改动
- `tests/test_desktop_root_solving_ui.py::test_root_formula_preview_uses_f_left_hand_side` — 原始断言固化单一多行 `F_i`；现断言只调用一次统一预览 API，传入 `((expr1,F_1),(expr2,F_2))`。没有削弱/删除既有测试，也未增加 skip/xfail。
- 上一轮新测试文件中的简陋实现断言已替换为真实工作台几何、真实渲染请求及对话框集成测试。

## 越界修改
- 无；未改 L7 所有的 `datalab_latex/formula_render_service.py`。未访问其他 lane 规格/工作区，未安装依赖，未提交/推送/切换分支。

## 风险与遗留
- 完整验收尚有12个稳定的环境失败（另1个下载线程偶发失败已单独重跑通过），因此未达到用户要求的0 failed，不声明lane验收完成。
- 缓存路径不在当前可写根内；环境 `approval_policy=never` 不允许扩大权限。也未通过更改HOME、mock掉真实锁、修改测试断言或跳过测试来绕开限制。
- 未安装字体或修改 `~/texmf` / 系统TeX配置。需要协调者在具有该缓存路径写权限、且XeLaTeX中文字体配置正常的环境重跑原验收脚本。

## 审查修复第 1 轮

### 1. 视觉契约：真实溢出，修复布局并保留严格检查

实测不是单纯隐藏控件误报。1440×900 / 中文和英文 / 自定义拟合与方程组求根，上一轮修复下可见 `input_constants_editor` 为 `(x=23,y=451,w=429,h=174)`，但当时 `minimumSizeHint=236`；表格为 `(23,527,429,120)`，实际 viewport 高87，表格底646 > 编辑器底624，Options顶657。文本视图底686还越过Options顶657。构造期间的174px快照没有跟随后续QSS与布局更新。

本轮改为 `QLayout.SetMinimumSize` 动态传播，并为编辑区120px之外预留chrome。契约只检查实际可见的活动表格/文本，检查真实 `viewport().height()`，同时保留 child bottom≤editor bottom 和 editor bottom<Options top 的严格判定。

修复后采样（均为实际1440×900，坐标都映射到主窗口；bottom为包含端点的Qt坐标）：

| 语言/模式 | 编辑器 y / h | 表格viewport | 文本viewport | child底 / editor底 | Options顶 | 配置栏纵向滚动最大值 |
|---|---|---|---|---|---|---|
| zh/custom | 451 / 235 | 126 | 157 | 685 / 685 | 718 | 159 |
| zh/system | 451 / 235 | 126 | 157 | 685 / 685 | 718 | 159 |
| en/custom | 487 / 235 | 126 | 157 | 721 / 721 | 754 | 195 |
| en/system | 451 / 235 | 126 | 157 | 685 / 685 | 718 | 159 |

以上8次表格/文本采样 `visual_contract_issues=[]`。独立裁切反例将编辑器缩至76px、表格置于y=60且高53px，契约同时检出 `constants_editor_overflow` 与 `constants_editor_viewport_height`；因此没有把原缺陷放宽掉。

### 2. 两种预览表面的配色

RED 实测对话框请求浅色墨迹，主题刷新无渲染请求。GREEN：内联暗色背景请求 `#f8fafc`，浅色主题请求 `#111827`；对话框固定白底并请求 `#111827`，原有 palette-independent high-contrast 测试通过。新增主题切换测试也断言 workspace dirty 保持false。

### 3. 一个对话框中的纵向合成

RED 实测2次exec；GREEN测试捕获两行实际RenderRequest，lhs分别F_1/F_2，行latex没有裸`$`，没有将换行塞进单个mathtext。两行组合图高于单行图。第二行语法错误时整组`ok=False`、不显示部分成功图片，并显示已有错误UI。工作台内联及点击放大也使用同一合成路径。

### 本轮完整验证

指定脚本已实际执行并读到最终结果：13 failed / 1917 passed / 6 skipped；不满足0 failed。协调者反馈的4个扫描失败、原有对话框对比度失败已不再出现；本轮新增测试也未失败。

失败项与复核证据如下（没有把环境失败当成通过）：

1. `tests/test_update_controller.py` 的6个稳定失败：
   - `test_manual_update_available_runs_download_and_launch`
   - `test_download_update_payload_error_warns_and_resets_idle`
   - `test_download_oserror_warns_and_resets_idle`
   - `test_download_runtime_error_warns_and_resets_idle`
   - `test_launch_failures_warn_and_reset_idle`
   - `test_launch_false_resets_idle_without_exit_or_warning`

   错误均为 `[Errno 1] Operation not permitted: '/Users/fanghao/Library/Caches/DataLab/Updates/.update.lock'`，发生在 `shared/update_payload.py::UpdateCacheLock` 创建真实锁时，测试提供的下载/启动hook尚未执行。只读诊断捕获到了该warning；整文件串行重跑仍为6 failed / 11 passed。原验收另有 `test_qt_window_update_download_runs_in_worker_thread` 超时，已按要求单独重跑1 passed。

2. `tests/test_latex_option_matrix.py::test_gui_generated_latex_options_compile` 的6个中文标题/root_solving参数组合：`group_size∈{0,3,4} × use_dcolumn∈{False,True}`。

   失败excerpt：`ctex-fontset-macold.def` → `Package fontspec Error: The font "STHeiti" cannot be found`。使用现有XeTeX/TeX Live 2026，6个对应英文/无标题组合及同文件选中用例正常；专项重跑6 failed / 12 passed。该路径由未修改的 `tools/latex_option_matrix.py` 调用 `root_solving` LaTeX导出，不涉及公式预览UI代码。

`git diff HEAD` 确认 `app_desktop/update_controller.py`、`shared/update_payload.py`、`tools/latex_option_matrix.py`、`root_solving/` 未被本轮修改。失败日志保留在 `/private/tmp/l6a-update-rerun.txt`、`/private/tmp/l6a-latex-rerun.txt`。原脚本的tee重定向还被沙箱以 `/dev/fd/62: Operation not permitted` 拒绝，但脚本继续执行、终端返回了pytest摘要、ruff/mypy结果及git status；上述结果取自实际终端输出。

只读审查：通用code-reviewer未发现阻断问题，并实测动态QSS改变header padding和border后viewport仍为138px；Python专项reviewer指出的类型问题经主agent复核并修复后，最终给出Approve。没有以审查意见代替执行验证。

本轮最后 `git status --short` 仅包含本lane所有权文件、lane测试和报告；无提交、推送、切换分支或安装操作。
