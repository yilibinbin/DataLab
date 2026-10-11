# L6a · 桌面端数据保真与工作区

**目标：** 桌面粘贴不再改写高精度数据；表格结构变化正确标记“未保存”；常数编辑器在 1440×900 可用；方程组预览语义正确；暗色模式公式预览可读。

## 文件所有权

- `shared/parsing.py`
- `app_desktop/panels.py` 中粘贴与表格结构操作部分（约 1567–1737、2130–2168 行；L6b 也在改该文件约 765 行的帮助按钮）
- `app_desktop/window.py` 中 workspace dirty 接线（约 764–778、884–903 行）与主题切换刷新路径（`_apply_desktop_theme`）
- `app_desktop/constants_editor.py`、`app_desktop/workbench_layout.py`（仅当配置栏布局需要）、`app_desktop/workbench_visual_contract.py`
- `app_desktop/views/root_solving.py`（方程组预览）
- `app_desktop/formula_preview.py`、`app_desktop/workbench_formula_panel.py`、`app_desktop/theme.py`
- 测试：`tests/test_fd_l6a_*.py`

**不要修改** `datalab_latex/formula_render_service.py`（归 L7）。方程组预览在桌面侧逐行渲染再组合。

---

## 条目

### L6a-1 · P0-1 桌面多行粘贴把高精度十进制降为 binary64（Critical）

- **证据：** `shared/parsing.py` 约 97–101、230–259、355–453 行：解析器保留了 `raw_rows`，但 UI（`app_desktop/panels.py` 约 1673–1733、2150–2168 行）对“能成功解析为数字”的单元格写 `repr(float)` / `int(float)`，只对解析失败的单元格保留原文。实测：`0.123456789012345678901234567890123456789` → `0.12345678901234568`；`9007199254740993` → `9007199254740992.0`；`1.000000000000000000000000000000000000001` → `1`。
- **期望：** 单元格写入**规范化后的十进制文本**（只做 locale 规范化，例如小数逗号 → 点、去千分位；保留全部有效数字；整数不变成 `.0`）。不确定度写法（如 `1.23(4)`、`1.23±0.04`）保持原有处理。`mp.mpf` 只在计算的 `precision_guard` 内构造。
- **测试：** 粘贴上述三个值后单元格文本与输入（规范化后）完全一致；文本视图显示一致；workspace 保存→加载往返一致；构建出的计算请求中值的字符串完整；带小数逗号的 locale 用例被正确规范化。

### L6a-2 · P1-6 手工表结构变化/清空/批量载入不标记 dirty（High）

- **证据：** `app_desktop/window.py` 约 764–778、884–903 行只连接了 `manual_table.itemChanged`；`app_desktop/panels.py` 约 1567–1616、1673–1737、2130–2147 行的增删行列、清空、批量载入没有调用 `_mark_workspace_dirty`，clear/load 还屏蔽了表格信号。关闭检查在 `_workspace_dirty = False` 时直接放行。
- **期望：** 所有用户触发的结构/批量变化在成功后显式标记 dirty；workspace 恢复路径用已有的 `_workspace_restoring` 抑制，不误标。
- **测试：** 增行、删行、增列、删列、清空、粘贴、批量载入后 `_workspace_dirty` 为真；恢复 workspace 后为假；dirty 时关闭窗口会弹出保存确认（mock `QMessageBox`）。

### L6a-3 · P1-11 常数编辑器在 1440×900 被压缩、被下一张卡片覆盖（High）

- **证据：** `app_desktop/constants_editor.py` 约 67–74、93–130 行：编辑器自身 `minimumHeight(52)`，内部表格/文本 `minimumHeight(120)`。实测编辑器几何 (10,267,435,76)、`minimumSizeHint = 236`、`sizeHint = 268`；映射后编辑器底 526、表格底 626、Options 卡顶 559，表格后 67px 被覆盖。中英文的自定义拟合与方程组求根都复现。`app_desktop/panels.py` 约 898–901 行。
- **期望：** 配置栏内容按 sizeHint 自然增长并纵向滚动（或让编辑器最小高度与其真实 minimumSizeHint 一致），绝不通过压缩有最小高度的子控件来保持同屏。在 `workbench_visual_contract.py` 增加子控件几何检查（可见编辑器的表格/文本视口 ≥ 120px，且不越过编辑器与后续卡片）。
- **测试：** offscreen 下窗口 1440×900，分别切到自定义拟合与方程组求根（中文与英文）：表格视口高度 ≥ 120；表格底 ≤ 编辑器底 ≤ 下一卡片顶（映射到同一父坐标系）。

### L6a-4 · UX-DESKTOP-002 方程组预览把多行塞进一个 mathtext，`$` 被画出来（Medium）

- **证据：** `app_desktop/views/root_solving.py` 约 246–261 行把多条方程 `"\n".join(lines)` 后以 lhs `F_i` 交给通用渲染器，生成 `mathtext='$F_i = x + y - 3\nx - y - 1$'`，返回 `ok=True`，图上却显示首尾 `$`，第二行也没有 lhs。
- **期望：** 每条方程单独渲染为 `F_1 = ...`、`F_2 = ...`，再纵向组合成一张预览；任何一行渲染失败时 `ok=False` 并走已有的错误显示。
- **测试：** 两行方程组：每行元数据的 lhs 分别为 `F_1`、`F_2`，latex 中不含裸 `$`；组合后的 pixmap 高度大于单行；一行语法错误时显示错误。

### L6a-5 · S14 暗色模式公式预览几乎不可见（Medium）

- **证据：** `app_desktop/theme.py` 约 253–258 行暗色背景 `#20242b`，但 `app_desktop/formula_preview.py` 约 218、258 行构建 `RenderRequest` 时不传颜色，`RenderRequest.color` 默认 `#111827`（近黑）。主题切换（`window.py` 约 2135 行 `_apply_desktop_theme`）不刷新公式预览。
- **期望：** 把主题前景色传入 `RenderRequest`（暗色用浅色，例如主题令牌中的前景色）；主题切换时刷新所有公式预览。缓存以颜色为键，无需手动失效。
- **测试：** 暗色主题下构建的 `RenderRequest.color` 为浅色；切换主题触发预览重新渲染（可 spy 渲染函数）。

---

## 完成定义

5 个条目均有结论；第 6 节验证全部执行（含 mypy，因为改了 `shared/parsing.py`）；报告已提交。
