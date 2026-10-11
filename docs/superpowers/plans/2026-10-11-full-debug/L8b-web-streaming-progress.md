# L8b · Web 计算进度流与取消（功能补齐，Wave 2）

**目标：** 五个 Web 计算页（外推、误差传递、拟合、统计、求根）在启用 JS 时通过流式接口提交：用户能看到“排队等待计算 / 计算中 / 生成输出”等阶段、已用时间，并能**真正取消**；未启用 JS 或流式失败时自动回退为原来的普通 POST。同时修复 Web 表单把具体双语错误吞成通用提示的问题。这让现有 SSE 能力有了真实的前端使用者（审阅条目 WEB-PROGRESS、ARCH-WEB-001）。

**前提：** 基于 Wave 1 合并后的集成分支（L7b 已让 SSE 截止时间与取消生效；L4 已加 Web 上限；L5a/L5b 已改模板与 JS）。L8a（Web 高级统计）与本 lane 并行：**统计页由 L8a 改造**，本 lane 只在统计页表单上加流式标记属性（一行），其余统计页改动留给 L8a。

## 文件所有权

- `app_web/blueprints/pages.py`（抽取每个页面的“输入提取 / 计算 / 上下文构建”共享函数）
- 新建 `app_web/blueprints/stream.py`（或在 `pages.py` 中新增路由，二选一并说明）；`app_web/server.py`（注册蓝图）
- `app_web/security.py` 中 `mpmath_synchronized`（加阶段回调钩子）
- `app_web/logic/{extrapolation,error_propagation,fitting,statistics,root_solving}.py`：只在阶段边界调用阶段报告函数（一行级改动）
- `datalab_core/session.py`：让 `SessionService.submit` 尊重外层 `external_cancellation_scope`（见下）
- `app_web/static/js/form-submit.js`（或新建 `app_web/static/js/stream-submit.js` 并在 `base.html` 加载）
- `app_web/templates/base.html`（进度区域容器，如需要）、五个页面模板的 `<form>` 标签（加 `data-stream-endpoint`）
- `app_web/static/js/i18n.js`（`stream.*` 区段）、`app_web/static/style.css`（进度面板样式）
- `tests/test_app_web_route_inventory.py`（登记新路由）
- 测试：`tests/test_fd_l8b_*.py`

---

## 设计（必须遵守）

### 服务端协议

- 路由：`POST /api/run/<page>`，`page ∈ {extrapolation, error, fit, stats, roots}`；`@csrf_protect`（前端从 `<meta name="csrf-token">` 读取并放进 `X-CSRF-Token` 头——该 meta 标签由协调者在 Wave 2 前已加入 `base.html`，若不存在则由你添加）；请求体与对应页面表单完全相同（multipart）。
- 响应：`text/event-stream`，用 `stream_with_context`。事件：
  - `queued` `{}`：请求通过校验、计算线程已启动时立即发送。
  - `stage` `{"stage": "computing" | "latex" | "plots" | "pdf" | "rendering"}`：`computing` 在**获得 mpmath 全局锁之后**发送；其余在 `_run_*` 的相应阶段边界发送（某页没有该阶段就不发）。
  - `result` `{"html": "<完整页面 HTML>"}`：与普通 POST 用**同一模板、同一上下文构建函数**渲染出的完整页面（包括 flash 消息与回填的表单值）。
  - `error` `{"message": "<双语消息>"}`：仅用于流式基础设施自身的故障（前端据此回退到普通提交）。
  - 每 10 秒左右发送一行 SSE 注释（`: keep-alive`），用于保活和尽早发现客户端断开。
- 计算在后台线程执行（`threading.Thread` + `queue.Queue` 传递阶段事件与结果）；输入提取（读取表单与上传文件）在请求线程完成后再启动线程；模板渲染回到请求上下文中进行。确认各 `_run_*` 不依赖 Flask 请求全局对象（如依赖，改为显式传参）。
- 阶段报告：在 `app_web/security.py` 或新的小模块中提供基于 `contextvars` 的 `report_stage(name)`（未设置回调时为空操作）；`mpmath_synchronized` 获得锁后调用 `report_stage("computing")` 并在此时检查取消标志（已取消则立即放弃）。
- **取消：** 客户端断开时（生成器收到 `GeneratorExit` 或写入失败）设置 `threading.Event`；计算线程整体运行在 `external_cancellation_scope(lambda: event.is_set())` 内。注意：当前 `SessionService.submit` 会用自己的 token 覆盖外层 scope（`datalab_core/session.py` 约 146–175 行），导致外层取消失效——修改为“外层 scope 的检查器与服务自身的检查器任一为真即取消”，并补核心单元测试。
- 普通 POST 路由与流式路由共用同一套“输入提取 / 计算 / 上下文构建”函数，避免两份逻辑。

### 错误显示修复（顺带完成，两种路径都生效）

- 现状：每个页面路由 `except Exception` 后只 `flash("i18n:" + _error_key_for_exception(exc))`，具体原因（例如“第 3 行的不确定度必须为有限正数 / ...”、Wave 1 新增的各种双语校验错误）被丢弃。
- 期望：`ValueError` 且消息为 `_dual_msg` 格式（含 CJK 与 ` / `）时，flash 该双语消息（截断到 500 字符，模板自动转义），并在 `base.html` 的普通 flash 元素上加 `data-dual-text` 以便按语言显示；其他异常保持通用键并 `logger.exception` 记录。

### 前端

- `form-submit.js`：对带 `data-stream-endpoint` 的表单拦截提交（`preventDefault`），`new FormData(form, event.submitter)`，`fetch` POST，`ReadableStream` 逐帧解析 SSE（自己写一个最小解析器并抽成可被 node 测试的纯函数）。
- 进度面板：`role="status"`、`aria-live="polite"`；显示阶段文字（i18n 键 `stream.stage.*`，中英文）、已用时间 `mm:ss`（每秒更新）、“取消 / Cancel”按钮（`AbortController.abort()`），取消后恢复表单并显示“已取消 / Cancelled”。
- 收到 `result`：用 `document.open(); document.write(html); document.close();` 替换整个文档（与普通 POST 的渲染结果完全一致，页面脚本会重新执行）。
- 收到 `error`、网络错误、非 200、或浏览器不支持 `ReadableStream`：移除拦截后调用 `form.requestSubmit()`/`form.submit()` 回退到普通 POST（避免死循环）。
- 保留现有防重复提交与 bfcache 恢复行为。

---

## 测试

- 服务端（Flask 测试客户端，读取流式响应体并解析事件）：每个页面一个正常用例，事件顺序为 `queued` → `stage(computing)` → … → `result`，`result.html` 与普通 POST 渲染的结果区块一致（比较关键数值/结构即可）；缺数据等校验错误也以 `result` 返回带 flash 的完整页面；新路由需要 CSRF；另一个线程持有 mpmath 锁时，`queued` 先到达而 `computing` 在锁释放后才到达（带超时）。
- 取消：用一个在循环中调用 `check_cancelled()` 的慢速假计算替换某页的 `_run_*`（monkeypatch），模拟客户端断开（关闭响应迭代器），断言计算线程在短时间内结束且锁被释放。
- 核心：`external_cancellation_scope` 包裹 `SessionService.submit` 时外层检查器生效；服务自身检查器仍生效。
- 错误显示：提交会触发双语 `ValueError` 的输入，页面显示该双语消息；触发非 `ValueError` 时显示通用键。
- 前端：node 测试 SSE 帧解析纯函数（多帧、跨块拆分、注释行、`data` 多行）与 `mm:ss` 格式化；渲染测试断言五个表单带 `data-stream-endpoint` 且路径正确；`node --check`。

## 完成定义

全部完成并通过上述测试；第 6 节验证全部执行；报告写到 `reports/l8b.md` 并提交。
