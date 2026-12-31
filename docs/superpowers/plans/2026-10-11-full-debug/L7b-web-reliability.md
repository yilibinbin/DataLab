# L7b · Web 协作、SSE 与工作区数据完整性

**目标：** workspace 归档成员与 manifest 精确一致；协作会话的离开事件只作用于发出者自己的成员关系；会话创建有速率限制、容量满时不移除在线会话；SSE 截止时间真正生效。

**测试纪律：** 只使用良性输入；Web 与 Socket.IO 一律用 Flask / flask-socketio 测试客户端，不监听端口。

## 文件所有权

- `shared/workspace_io.py`（及其直接依赖的归档校验，如需要）
- `app_web/blueprints/collaborate.py`
- `app_web/blueprints/sse.py`（截止时间/取消部分；`_parse_precision` 归 L4，请不要改该函数）
- `datalab_core/session.py`（仅当取消机制需要）
- `fitting/hp_fitter.py`：**仅**在迭代循环中加入取消检查点（协方差部分归 L2，不要重排循环结构）
- `docs/web/deploy.md`、`docs/web/deploy.en.md`（新增配置项写在单独小节，L4 也在改这两个文件）
- 测试：`tests/test_fd_l7b_*.py`

---

## 条目

### L7b-1 · P1-12 `.datalab` 读取器接受 manifest 之外的成员，再次保存时静默丢弃（Medium）

- **现状：** `shared/workspace_io.py` 约 86–109 行；更严格的参考实现见 `datalab_core/report_bundle.py` 约 517–535 行。向合法 archive 添加一个 manifest 未声明的成员（如 `attachments/sources/unlisted.bin`）后读取仍成功，返回对象不含该成员，重新保存后它被删除。
- **期望：** archive 成员集合必须与 manifest 声明（加 manifest 本身及格式规定的固定成员）精确一致，多余成员以双语错误拒绝；复用 report bundle 的已有逻辑，不再写一份。
- **测试：** 多余成员被拒绝；正常 workspace 保存→读取往返不变；缺少声明成员时保持现有行为（或已有的拒绝）。

### L7b-2 · P1-7 协作 `leave` 事件未检查发出连接的成员关系（High）

- **现状：** `app_web/blueprints/collaborate.py` 约 712–747 行的 `leave` handler 直接使用事件数据中的 `session_id` 与 `participant`，不检查发出事件的连接（sid）是否加入了该会话、是否就是该参与者。结果：一个从未加入会话的连接发送 `leave` 也能让会话中的参与者被移除、单人会话被删除。
- **期望：** 身份只从服务器端的 sid → 成员关系映射（`_sid_to_joined` 或等价结构）推导；一个连接只能结束它自己实际加入的成员关系；事件数据中的参与者名不能影响其他参与者。无效的 `leave` 返回现有的 `error` 事件（使用已有 `ErrorCode`）或静默忽略——与 `state_update` 的鉴权失败处理保持一致。
- **测试（flask-socketio 测试客户端）：** 未加入会话的连接发送 `leave` → 会话与成员不变；加入会话 A 的连接对会话 B 发送 `leave` → 无效；bob 的连接在事件数据里写 alice → 只移除 bob；正常 `leave` 生效并向其他成员广播 `left`。

### L7b-3 · P1-15 会话创建无速率限制；容量满时移除最旧会话，即使仍有在线参与者（Medium）

- **现状：** `collaborate.py` 约 101–105、274–285、311–323、625–632 行：`POST /collab/session` 没有按客户端的速率限制；会话数达到上限（1000）时 `_evict_oldest_locked` 移除最旧会话，不区分是否仍有在线参与者。
- **期望：**
  - 按客户端（IP；遵循已有的可信代理设置 `DATALAB_TRUST_PROXY_HEADERS` / ProxyFix）限速，超限返回 429 与双语错误；参数提供合理默认值，可用环境变量调整，并写进部署文档（单独小节）。可复用 `sse.py` 中已有的滑动窗口限速实现（如能抽成共享 helper 更好，但不要改变 SSE 现有行为）。
  - 容量满时：先回收过期/无在线参与者的会话；仍然满则拒绝新建，返回 503 与双语错误。**绝不移除仍有在线参与者的会话。**
- **测试：** 超过速率 → 429；容量满且全部在线 → 503，最早的会话仍可访问；存在空闲会话时可回收后创建成功；TESTING 模式下限速的处理方式与 SSE 保持一致（并在测试中显式开启限速来验证）。

### L7b-4 · P1-16 SSE 的 90 秒截止时间只在拟合完成后检查（Medium）

- **现状：** `app_web/blueprints/sse.py` 约 367–459 行：`deadline` 在获取 `_MP_SERIAL_LOCK` 之前计算，`service.submit()` 同步完成后才在约 447 行比较；没有传 `cancellation_checker`，客户端断开也不传播。`datalab_core/session.py` 的 `SessionService` 支持 `cancellation_checker`，`check_cancelled()` 在若干核心模块中已有调用，但 `fitting/hp_fitter.py` 的迭代循环中没有。
- **期望：** 截止时间真正生效，二选一并在报告中说明理由：
  - (a) 向核心服务传入 `cancellation_checker`（超过 deadline 或检测到客户端断开即取消），并在拟合迭代循环中加入取消检查点；或
  - (b) 改用可终止的子进程执行（`shared/parallel_backend.py` 已有 killable 机制）。
  超时后在 deadline + 少量余量内发出 `error` 事件（`error: "Timeout"`，沿用现有事件格式）并释放锁。
- **测试：** 用一个慢速的假拟合（或把 deadline monkeypatch 到很小）：事件流在 deadline + 余量内以 Timeout 错误结束；结束后另一个请求可以立即获得锁（带超时断言）。

---

## 完成定义

4 个条目均有结论；第 6 节验证全部执行（改了 `fitting/` 时含 mypy）；报告已提交（报告路径 `reports/l7b.md`）。
