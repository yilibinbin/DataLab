# L5a · Web 主流程

**目标：** 修复 Web 端“控件存在但无效”与双端漂移：加载共享 `ui_specs.js`、统一 Power-law 默认值、CSV 默认导出原始精度、完整接入求根不确定常数、英文缺键、版本号、双语分割、帮助占位符、帮助弹窗无障碍。

## 文件所有权

- `app_web/templates/base.html`（脚本加载、页脚版本、双语分割函数）
- `app_web/templates/index.html`（Power-law 默认值、CSV 按钮、结果表头键）
- `app_web/templates/roots.html`（不确定常数、MC 样本数、种子）
- `app_web/templates/stats.html`、`app_web/templates/error.html`（仅 CSV 导出相关）
- `app_web/static/ui_specs.js`、`app_web/static/js/i18n.js`、`app_web/static/js/number_format.js`
- `app_web/logic/extrapolation.py`（Power-law 默认值来源）、`app_web/logic/root_solving.py`（常数接入）
- `app_web/blueprints/api.py`（帮助占位符）、`app_web/blueprints/pages.py`（向模板传默认值/版本）、`app_web/server.py`（context processor）
- `formula_help.py`（共享占位符替换入口）
- `app_desktop/views/extrapolation.py` 中**仅** Power-law 默认值那一处（约 154 行 `(10, 20, 40)`；L6b 也在改该文件的帮助按钮部分）
- 测试：`tests/test_fd_l5a_*.py`

注意：L5b 同时在改 `base.html`（导航、flash 区域）、`index.html` 等模板的“分组位数/标题”标签和 `i18n.js`。请只改与你条目相关的行；在 `i18n.js` 中把新键放在相关键旁边。

---

## 条目

### L5a-1 · P1-4 Web 没有加载 `ui_specs.js`，方法切换、Levin 参数、函数帮助全部失效（High）

- **证据：** 模板树加载了 `ui_specs.css`，但没有任何页面加载 `app_web/static/ui_specs.js`；方法 `change` 绑定、共享参数渲染、`window.uiSpecsModule` 都在这个脚本里（约 186–259、768 行）。真实浏览器中从 power_law 切到 custom 后 custom 区块仍 `display:none`、power-law 区块仍显示；`typeof window.uiSpecsModule === "undefined"`。帮助按钮的 onclick 因短路无响应，Levin variant 控件不会生成。
- **期望：** 在需要它的页面加载该脚本（注意与 `defer`/内联脚本的执行顺序）；初始化失败时**显式**报错（页面上可见的双语提示 + console.error），不要静默。不要复制一份客户端 fallback 规格（违反单一数据源）。
- **测试：** (1) 渲染每个含方法选择器的页面，断言存在指向 `ui_specs.js` 的 script 标签且顺序正确；(2) 把“根据所选方法计算各区块可见性”的逻辑抽成纯函数（或复用已有函数），用 node 执行，断言 custom / power_law / levin 等每种方法的可见区块正确、Levin variant 字段存在；(3) `node --check`。

### L5a-2 · P1-3 Power-law 默认值双端不一致（High）

- **证据：** `shared/ui_specs.py` 约 243–269 行 `POWER_LAW_PARAMS` 默认 x1/x2/x3 = 10/20/40；桌面 `app_desktop/views/extrapolation.py` 约 154 行硬编码 `(10, 20, 40)`；Web 模板 `index.html` 约 97–105 行与后端 `app_web/logic/extrapolation.py` 约 106–109 行 fallback 是 `1/2/3`。同一数据桌面得到 limit = 1、p = 2，Web 得到 limit ≈ 0.998374449、p ≈ 1.49464。
- **期望：** Web 模板默认值、Web 后端 fallback、桌面默认值全部从 `POWER_LAW_PARAMS` 派生（单一数据源）。
- **测试：** 契约测试：三处默认值都等于 `ui_specs` 中的默认值；Web 后端在表单缺省 x1–x3 时使用 10/20/40；渲染的 `index.html` 中输入框默认值为 10/20/40。

### L5a-3 · P1-5 Web CSV 从显示格式重建，默认丢到 10 位（High）

- **证据：** `app_web/templates/index.html` 约 254–358 行只调用 `tableToCsv(...digits=10)`；`stats.html` 约 377–413 行即使已有 `serverStatsCsvData`，表格存在时仍优先用 DOM 显示格式；`data-raw` 被 `formatNumber` 重新量化。
- **期望：** 默认“下载 CSV”导出原始全精度（`data-raw` 或服务器 CSV）；另设明确命名的“按显示格式导出 / Export as displayed”按钮。外推、误差传递、统计页行为一致（误差传递页若有同类导出一并处理）。
- **测试：** 用 node 执行 CSV 构建纯函数：60 位 `data-raw` 原样出现在默认导出中；“按显示导出”按显示位数输出；渲染的页面包含两个按钮及 i18n 键；统计页优先使用服务器 CSV。

### L5a-4 · P1-9 Web 求根有不确定度方法选择器，却没有不确定常数输入（High）

- **证据：** `app_web/templates/roots.html` 约 61–67 行有“仅当方程含带不确定度常量时生效”的选择器；`app_web/logic/root_solving.py` 约 24–28、101–110、121–146 行不传常数，MC 样本固定 2000，`monte_carlo_seed` 为空。核心 `datalab_core/root_solving.py` 的 `build_root_solving_request` 已支持 `constants_enabled`、`constants_rows`、`constants_view`、`constants_text`。
- **用户决定：** 完整接入（而不是隐藏）。
- **期望：** roots 页面增加不确定常数输入（复用桌面/核心已有的常数文本格式与解析器，先读 `datalab_core/root_solving.py` 的 `_normalize_constants_rows` 与桌面常数编辑器使用的格式，不要写新解析器）、MC 样本数、随机种子；选择了不确定度方法但没有带不确定度的常数时，结果中显示双语警告（不再静默返回 `None`）。样本数上限由 L4 统一实现；你这里只做解析与传递，在报告中注明“集成时接入 L4 的 Web 上限”。
- **测试：** POST 带常数 + Taylor → 根有不确定度；带常数 + Monte Carlo（固定种子，小样本数）→ 有不确定度且可复现；选择方法但无不确定常数 → 显示警告；不选方法 → 行为不变。

### L5a-5 · UX-WEB-I18N-001 英文结果表显示 4 个内部 key（Medium）

- **证据：** `index.html` 约 237–240 行使用 `extrap.tableHeaderIndex/Value/Uncertainty/Latex`，这四个键只存在于中文字典；英文字典用了另一组模板没引用的键。
- **期望：** 补齐英文键（或统一键名），并建立**键闭包测试**防止再犯。
- **测试：** Python 测试解析 `i18n.js` 中 zh 与 en 字典的键集，扫描所有模板的 `data-i18n*="..."` 属性与 JS 中的 `t('...')` 调用，断言每个被引用的键在两种语言中都存在，且两种语言键集一致（允许列出有理由的例外）。

### L5a-6 · UX-WEB-VERSION-001 页脚硬编码 v1.0（Low）

- **证据：** `pyproject.toml` 版本 2.7.10；`app_web/static/js/i18n.js` 约 29、453 行与 `base.html` 约 72 行硬编码 1.0。
- **期望：** 版本号来自单一来源 `shared.update_checker.current_version()`（桌面更新器已在使用；源码运行读 pyproject，wheel 安装读 metadata），通过 Flask context processor 注入模板；i18n 只翻译前缀文字，不含版本号。
- **测试：** 渲染页面的页脚包含 `current_version()` 的值；`i18n.js` 与模板中不再出现硬编码 `1.0` 版本。

### L5a-7 · S31 Web 双语分割截断含 “ / ” 的英文（Low）

- **证据：** `base.html` 约 98 行 `raw.split(' / ')` 无限分割；`shared/bilingual.py` 约 28 行规范为 `split(" / ", 1)`。“比率 / ratio a / ratio b” 在 Web 只显示 “ratio a”。
- **期望：** 只按第一个 “ / ” 分割（`indexOf` + `slice`），与 `shared/bilingual.py` 一致。如可行，把该函数抽到可被 node 测试的位置。
- **测试：** node 执行分割函数：“比率 / ratio a / ratio b” → 英文 “ratio a / ratio b”；无分隔符时原样。

### L5a-8 · S32 帮助占位符替换在桌面与 Web 各实现一份（Low）

- **证据：** `formula_help.py` 约 61–67 行与 `app_web/blueprints/api.py` 约 212–219 行各自实现递归 `_substitute_placeholders`。
- **期望：** Web 的 `api_help_specs` 调用共享 `formula_help` 入口（或把替换函数放到 `shared` 并两处导入）。
- **测试：** `/api/help-specs`（以实际路由为准）返回内容与桌面 facade 返回内容一致，且不含 `{{...}}` 占位符。

### L5a-9 · 帮助弹窗缺少 Escape/焦点生命周期（Low/Medium）

- **证据：** `app_web/static/ui_specs.js` 约 661 行以后的帮助 modal（L5a-1 修复后变得可达）没有 `role="dialog"`、`aria-modal`、标题关联，没有 Escape 关闭，打开时不移入焦点、关闭时不还原焦点。
- **期望：** 补齐 dialog 语义、Escape 关闭、焦点移入与还原、Tab 循环（与 L5b 的 spreadsheet 对话框采用同样的模式；如两边都需要通用 focus-trap 工具函数，在报告中说明，由协调者合并时去重）。
- **测试：** node 测试纯焦点逻辑；静态契约测试断言 modal 创建代码设置了上述属性与键盘处理。

---

## 完成定义

9 个条目均有结论；第 6 节验证全部执行（含 `node --check`）；报告已提交。
