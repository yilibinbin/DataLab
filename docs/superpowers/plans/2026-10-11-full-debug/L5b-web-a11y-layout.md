# L5b · Web 无障碍、输入安全与布局

**目标：** 让键盘与读屏用户能正常使用 Web 端：spreadsheet 对话框、表单可访问名称、状态播报、焦点可见性、移动端导航；并防止超大粘贴冻结页面。

## 文件所有权

- `app_web/static/js/spreadsheet.js`
- `app_web/static/style.css`
- `app_web/templates/{index,error,fit,stats}.html` 中“分组位数 / 标题”输入的标签标记、PDF iframe、复制/PDF 错误显示
- `app_web/templates/base.html` 中导航与 flash 区域
- `app_web/static/js/i18n.js`（新增键，放在相关键旁边）、`app_web/static/js/theme.js`（如焦点颜色令牌在这里）
- 复制/PDF 预览错误处理所在的 JS（先 grep 找到具体位置）
- 测试：`tests/test_fd_l5b_*.py`

注意：L5a 同时在改 `base.html`（脚本加载、页脚、双语分割函数）、`index.html`（Power-law 默认值、CSV 按钮）和 `i18n.js`；L2 在改 `fit.html`（新复选框）。请只改与你条目相关的行。

---

## 条目

### L5b-1 · P1-10 spreadsheet 伪模态形成键盘陷阱（High）

- **证据：** `app_web/static/js/spreadsheet.js` 约 87–115、149–170、178–205、483–515 行：打开后聚焦第一个 contenteditable 单元格；所有 Tab 处理先 `preventDefault()`、忽略 `shiftKey`、只找右/下一格，最后一格没有下一格时也取消默认，因此无法 Tab 到“添加/清空/文本视图/完成/关闭”。实测 Shift+Tab 仍向前；关闭后焦点落到 BODY。容器没有 `role="dialog"`、`aria-modal`、可访问标题；关闭按钮名称只有 “×”；textarea 没有名称。
- **期望：** 标准模态对话框：
  - `role="dialog"`、`aria-modal="true"`、`aria-labelledby` 指向可见标题；关闭按钮有双语可访问名称（如“关闭表格编辑器 / Close spreadsheet editor”）；文本视图 textarea 有标签。
  - 打开时保存触发元素，关闭时把焦点还给它。
  - Tab / Shift+Tab 在对话框内**所有**可聚焦元素之间双向循环（含工具栏按钮与“完成”）。
  - 单元格之间的移动改用方向键（以及 Enter 向下，若已有该约定则保持）；Escape 关闭（全局处理，不依赖焦点在某个单元格）。
- **测试：** 把焦点循环与单元格导航抽成纯函数（如 `nextFocusIndex(current, total, shift)`、`cellNavigationTarget(row, col, key, rows, cols)`），用 node 测试；静态契约测试断言对话框属性、opener 还原、Escape 处理存在；`node --check`。

### L5b-2 · DOS-WEB-PASTE spreadsheet 粘贴无大小上限（Medium）

- **证据：** `spreadsheet.js` 约 271–350、421 行以后：对粘贴文本的字节数、行数、列数都没有限制，同步为每个单元格创建 contenteditable 元素，大粘贴可冻结或撑爆标签页。
- **期望：** 解析前检查字节数、行数、列数上限（取合理默认值，如 2 MB / 10,000 行 / 50 列；若服务器端已有文本大小上限，客户端上限不应高于它——先查 `validate_text_size`），超限时给出双语提示，不渲染。
- **测试：** node 测试上限检查纯函数（边界值 = 上限通过，上限 + 1 拒绝）。

### L5b-3 · spreadsheet “清空”没有确认（Low/Medium）

- **证据：** `spreadsheet.js` 约 409–415 行。
- **期望：** 清空前双语确认（或提供撤销），与 L5b-1 的对话框焦点管理不冲突。
- **测试：** 静态/纯函数测试：确认被拒绝时数据不变。

### L5b-4 · A11Y-WEB-001 四个计算页各有 2 个无名称控件（Medium）

- **证据：** `index.html` 约 143–177、`error.html` 约 131–165、`fit.html` 约 156–190、`stats.html` 约 107–141 行：“分组位数”用普通 `<span class="inline-label">`，标题输入框与“使用标题”复选框并列但没有关联标签。
- **期望：** 分组位数改为 `<label for=...>`；标题输入框有独立、可翻译的标签（可视觉隐藏）或 `aria-labelledby`。
- **测试（重点）：** 用 Flask 测试客户端渲染 `/`、`/error`、`/fit`、`/stats`、`/roots`，用 `html.parser` 断言**每个**非 hidden 的 `input`/`select`/`textarea` 都有可访问名称（`label[for]`、包裹的 `label`、`aria-label`、`aria-labelledby` 之一）。这个测试会覆盖以后的新控件。

### L5b-5 · UX-WEB-MOBILE-001 375px 下六项导航被压成逐字竖排（Medium）

- **证据：** `app_web/static/style.css` 约 122–145、890–900 行：`.nav` 没有折叠方案，窄屏只把 topbar 改成纵向。
- **期望：** 窄屏下导航变为不换字的横向可滚动标签条（`white-space: nowrap; overflow-x: auto`，保证触控目标宽度），或可访问的折叠菜单（按钮带 `aria-expanded`/`aria-controls`）。二选一，说明理由。
- **测试：** CSS 契约测试（相应媒体查询中包含所选方案的关键规则）；若选折叠菜单，渲染测试断言按钮属性。

### L5b-6 · A11Y-WEB-STATUS 状态信息不播报、错误只进 console、iframe 无标题（Medium）

- **证据：** `base.html` 约 53–63 行 flash 区域没有 live region；复制到剪贴板与 PDF 预览失败只 `console` 输出；`index.html` 约 275–280 行 PDF iframe 没有 `title`。
- **期望：** flash 容器 `role="status"`（错误类 `role="alert"`）或 `aria-live`；复制/PDF 失败显示可见的双语提示；所有 iframe 有双语 `title`。
- **测试：** 渲染测试断言属性；静态测试断言失败分支调用了可见提示函数。

### L5b-7 · A11Y-FOCUS 浅色主题焦点指示对比度约 1.66–1.75:1（Medium）

- **证据：** `app_web/static/style.css` 开头与约 328 行的焦点样式。WCAG 2.2 要求非文本指示与相邻颜色对比度 ≥ 3:1。
- **期望：** 定义焦点颜色令牌（浅色与深色主题各一），对比度 ≥ 3:1，所有可聚焦元素使用 `:focus-visible` 样式。
- **测试：** Python 测试从 `style.css` 解析焦点令牌与页面背景色（十六进制），按 WCAG 相对亮度公式计算对比度 ≥ 3.0（浅色与深色都测）。

---

## 完成定义

7 个条目均有结论；第 6 节验证全部执行（含 `node --check`）；报告已提交。
