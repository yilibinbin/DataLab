# L8c · Web 实时协作前端与开关（功能补齐，Wave 2）

**目标：** 协作功能成为一个明确的“可选功能”：默认关闭，由环境变量开启；开启后每个计算页有可用的协作界面（创建/加入会话、参与者列表、表单字段实时同步）；后端补齐前端所需的事件；开发入口在非交互环境下不再崩溃。

**前提：** 基于 Wave 1 合并后的集成分支（L7b 已修复 `leave` 鉴权与建房配额/容量）。L8a、L8b 并行进行，你们都会改 `base.html` 与 `i18n.js`：请把改动集中在协作相关的独立区块。

## 文件所有权

- `app_web/server.py`（开关、工厂、`__main__`）
- `app_web/blueprints/collaborate.py`
- `app_web/static/js/collab.js`；新建 `app_web/static/js/collab-ui.js`（界面逻辑）
- 新建 `app_web/static/vendor/socket.io.min.js`（及许可证文件）
- `app_web/templates/base.html`（协作按钮/面板、按开关加载脚本）
- `app_web/security.py`（仅 CSP 的 `connect-src` 调整）
- `app_web/static/js/i18n.js`（`collab.*` 区段）、`app_web/static/style.css`（协作面板样式）
- `docs/web/` 下新建协作说明（中英文）、`docs/web/deploy.md` / `deploy.en.md` 中协作部署小节
- `pyproject.toml`：仅当 vendor 文件需要额外的 package-data 规则（L1 已加入 `app_web/static/**`，确认即可）
- 测试：`tests/test_fd_l8c_*.py`；更新受影响的已有协作测试（列入报告）

---

## 已知事实（调研结果，以实际代码为准）

- `create_app()` 不注册 `/collab`；`create_app_with_socketio()` 注册并创建 `SocketIO(app, async_mode="threading")`。生产文档使用 `create_app()`。
- `server.py` 的 `__main__` 总是先尝试 SocketIO，仅在 `ModuleNotFoundError` 时回退；传入 `allow_unsafe_werkzeug=debug`。已安装的 flask-socketio 5.6.1 在 stdin 不是 TTY 且该参数为 False 时抛 `RuntimeError`，未被捕获——非交互启动（进程管理器、后台运行）会崩溃。没有任何开关环境变量。
- REST：`POST /collab/session`（CSRF）→ `{session_id, join_token}`；`GET /collab/session/<id>` 接受 `X-Collab-Token` 头**或** `?token=` 查询参数。
- Socket.IO（命名空间 `/collab`）：`join {session_id, join_token|token, participant}` → 向全房间广播 `joined`，**不**向加入者下发当前状态与参与者列表；`state_update {session_id, join_token, patch}` 广播 `{patch}` 给其他人；`disconnect` 时离开所有会话但**不**广播 `left`；最后一个参与者离开时房间立即删除（单人刷新页面会销毁会话）。补丁限制：64 KiB、深度 6、共享状态 512 KiB，只做顶层键覆盖合并。
- `collab.js`：导出 `window.DATALAB_COLLAB`；读取 `meta[name=csrf-token]`（`base.html` 原先没有，协调者已在 Wave 2 前加入）；需要全局 `io`，但仓库里没有 socket.io 客户端库；`leaveSession` 只断开不发 `leave`；忽略他人 `joined`/`left`。没有模板加载它。
- 服务器端版本：flask-socketio 5.6.1、python-socketio 5.16.x、python-engineio 4.13.x → 需要 socket.io JS 客户端 v4。
- CSP：`connect-src 'self'`；`script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net`。

---

## 任务

### L8c-1 · 开关与启动（S38）

- 新环境变量 `DATALAB_ENABLE_COLLAB`（`1/true/yes` 开启，默认关闭）。关闭时：任何入口都不注册 `/collab`、不加载协作脚本、不显示协作界面。开启时：`create_app_with_socketio()` 注册协作；模板上下文提供 `collab_enabled`。
- `__main__`：协作关闭时直接用 `create_app()`；开启时用 SocketIO 运行，`allow_unsafe_werkzeug` 在 debug 或绑定回环地址（127.0.0.1 / localhost / ::1）时为真，其他情况给出清晰的双语启动错误并说明生产部署方式，而不是抛出未处理的 `RuntimeError`。
- 部署文档：说明协作注册表在进程内存中，只支持单进程（或自行配置粘性会话与消息队列），给出启用步骤。
- **测试：** 默认 `create_app_with_socketio()` 不注册 `/collab`（404），设置环境变量后注册；`__main__` 逻辑抽成可测试函数，覆盖“关闭 / 开启+回环 / 开启+非回环”的分支（不真正启动服务器）。

### L8c-2 · 后端补齐

- `join` 成功后向**加入者**发送 `session_state {session_id, participants, shared_state}`；其他人仍收到 `joined`。
- `disconnect` 时对每个离开的会话向其余成员广播 `left`。
- 最后一个参与者离开时不立即删除会话，改为保留到空闲 TTL 到期（与 L7b 的“无在线参与者的会话可回收”规则一致），使单人刷新页面后可以重新加入。
- `GET /collab/session/<id>` 只接受 `X-Collab-Token` 头，不再接受 `?token=` 查询参数（避免令牌进入访问日志/Referer）。
- **测试（flask-socketio 测试客户端）：** 加入者收到 `session_state` 且内容正确；断开时其他成员收到 `left`；最后一人离开后会话仍可用原令牌加入，TTL 到期后不可；查询参数令牌返回 404/401（与现有未授权响应一致）。

### L8c-3 · 前端

- 以 vendor 方式加入 socket.io 客户端 v4 的压缩文件（从官方发布渠道下载，保留版权与 MIT 许可证头部，另附 `LICENSE` 文件；在报告中记录版本与 SHA-256）。只在 `collab_enabled` 时加载。
- 当协作开启时，CSP 的 `connect-src` 额外允许当前主机的 `ws:`/`wss:` 源（按请求主机计算），以兼容不把 `'self'` 视为包含 WebSocket 的浏览器。
- `collab.js`：修复 `leaveSession`（先发 `leave` 再断开）；处理 `joined`、`left`、`session_state`、`state_update`、`error` 事件并通过回调/自定义事件暴露给界面层；CSRF 从 meta 标签读取。
- `collab-ui.js` + `base.html`：顶栏“协作 / Collaborate”按钮打开面板（对话框语义、Escape 关闭、焦点还原，沿用 L5b 的对话框模式）：
  - 创建会话：生成分享链接，令牌放在 URL **片段**中（`#collab=<session_id>.<join_token>`，不发送到服务器），提供复制按钮。
  - 打开带片段的链接时提示输入显示名后加入；片段读取后从地址栏移除。
  - 参与者列表与加入/离开提示（`aria-live`）。
  - 同步当前页面表单：用户修改字段（输入防抖约 300 ms）时发送 `state_update`，补丁形如 `{"<页面>": {"<字段名>": "<值>"}}`；收到补丁时更新本地对应字段（不触发回发循环）；只同步文本/数字/选择/复选框/隐藏的数据字段，不同步文件输入与 CSRF 字段；超过补丁大小限制时提示。
  - 离开按钮；页面卸载时离开。
- **测试：** node 测试纯函数（片段解析/构造、补丁构造与应用、防抖）；渲染测试：开关关闭时页面不含协作脚本与按钮，开启时包含且脚本路径正确；CSP 头在开启时包含 ws/wss 源；vendor 文件存在且含许可证头；`node --check`。

### L8c-4 · 文档

- 新建 `docs/web/collaboration.zh.md`、`collaboration.en.md`：用途、启用方式、使用步骤、隐私与限制（进程内存、单进程、令牌只在链接片段中、会话 TTL）。

---

## 完成定义

四个任务完成；第 6 节验证全部执行；报告写到 `reports/l8c.md` 并提交。
