# L8c 报告

状态：BLOCKED（L8c-1…L8c-4 实现完成；最终 lane 验收因继承基线的行数冻结失败，尚未满足“0 failed”）

## 条目

| ID | 结果 | 根因（1–2 句） | 修复摘要 | 新测试（文件::名称） | RED 失败摘要 |
|---|---|---|---|---|---|
| L8c-1 / S38 | FIXED | Socket.IO 工厂无开关；非交互开发入口的 Werkzeug 安全策略没有按绑定地址处理。 | `DATALAB_ENABLE_COLLAB=1/true/yes` 显式启用；关闭返回 `(app, None)`，无路由/界面/脚本。可测试 `main()` 关闭时走 Flask；开启时 debug/回环允许开发启动，其余返回双语部署提示。 | `tests/test_fd_l8c_switch.py::test_default_factory_disables_collab`、`test_enabled_factory_registers_collab`、`test_main_startup_policy` | 默认仍注册协作，且缺少可测试 `main()`；首次测试也发现并纠正 Blueprint 名称笔误。 |
| L8c-2 | FIXED | 加入无快照、断开无广播、空房立即删除、HTTP 接受查询令牌。并发加入还可能发送过时快照。 | 加入者单独收到状态；disconnect 广播 left；主动 leave 退出 Socket.IO 房间；空房保留到 TTL；GET 仅接受请求头；辅助模块串行化四类事件的修改与发送，防止快照乱序。 | `tests/test_fd_l8c_backend.py::test_joiner_receives_snapshot_only_itself`、`test_disconnect_broadcasts_left`、`test_empty_room_survives_refresh_then_expires`、`test_query_token_is_rejected`、`test_voluntary_leaver_no_longer_receives_room_patches`、`test_join_snapshot_is_ordered_with_concurrent_updates`（两种交错） | 最初四例全部失败；主动离开仍收到更新；并发加入回放得到 `{}` 而非最新值，入房前/后两种交错均复现。 |
| L8c-3 | FIXED | 客户端未加载，没有协作 UI/状态事件/表单同步；表格隐藏数据修改不发事件。 | 本地 vendor、条件脚本/CSP、片段邀请与地址清除、创建/加入/复制/离开、参与者与常驻 aria-live；模态焦点循环/Escape/还原/背景 inert；300 ms 防抖、过滤字段、远端无回发、精确 UTF-8 大小检查、动态参数与表格同步、延迟字段缓存、过时异步请求与离页取消。 | `tests/test_fd_l8c_frontend.py::test_rendered_controls_and_csp`、`test_vendor_integrity_and_license`、`test_fragment_patch_and_debounce`、`test_socket_client_events_csrf_and_leave`、`test_spreadsheet_data_field_bridge`、`test_dialog_invitation_sync_focus_and_leave`、`test_csp_does_not_interpolate_host_directives`、`test_pagehide_cancels_pending_entry`、`test_delayed_dynamic_fields_receive_snapshot_once` | 开启后缺少控件/脚本、vendor 缺失、客户端缺少事件。补测复现了动态参数重置、CSV 逗号被误算、旧房间列表覆盖新房间、未变表格重绘、离页后 busy 卡住/迟到创建重连、延迟参数丢失、Host 注入 CSP。 |
| L8c-4 | FIXED | 缺少协作启用、使用和部署限制说明。 | 新增中英文协作指南，补两种部署文档；明确单进程内存注册表、共享注册表与粘性会话/消息队列的边界、片段令牌、TTL、容量与大小限制、并发覆盖语义。 | 文档逐项读回；package-data 已有 `static/**`，无需修改 pyproject.toml。 | 文档项不执行行为 RED；新增说明覆盖规格所列限制。 |

## 提交

按派发要求未 commit / push / 切分支 / stash / reset / clean；改动全部留在当前工作区。按任务列出文件：

- L8c-1：`app_web/server.py`、`tests/test_fd_l8c_switch.py`；协作已有测试工厂启用设置见下节。
- L8c-2：`app_web/blueprints/collaborate.py`、新增 `app_web/blueprints/collab_events.py`、`tests/test_fd_l8c_backend.py`；受影响已有测试见下节。
- L8c-3：`app_web/static/js/collab.js`、新增 `collab-ui.js`、`i18n.js`、`spreadsheet.js`、`app_web/static/style.css`、`app_web/templates/base.html`、`app_web/security.py`、新增 `app_web/static/vendor/socket.io.min.js` 与 `socket.io.LICENSE`、`tests/test_fd_l8c_frontend.py`。
- L8c-4：新增 `docs/web/collaboration.zh.md`、`collaboration.en.md`；修改 `docs/web/deploy.md`、`deploy.en.md`；本报告。

## 验证

所有 pytest 均在本 worktree 根目录使用 `/Users/fanghao/miniconda3/bin/python`，设置 `QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1`，参数 `-q -p no:cacheprovider --timeout=300`；并行最多 `-n 2`。全部 Web/Socket.IO 验证使用测试客户端，未启动服务器或监听端口，未联网或安装依赖。

- `pytest tests/test_fd_l8c_*.py` → **36 passed**，1 个预期 debug 启动警告。
- 上述测试加 `tests/test_fd_l5a_i18n_closure.py tests/test_fd_l5b_rendered_a11y.py tests/test_app_web_route_inventory.py` → **90 passed**。
- 修复快照顺序后，`tests/test_fd_l8c_backend.py tests/test_collab_integration.py tests/test_fd_l7b_collaboration_and_sse.py` → **44 passed**，包括并发重复 join、授权清除与容量/TTL 回归。
- `/private/var/folders/p6/mbyd_p7d1md2wcqhq2g07tw00000gn/T/opencode/datalab-debug/accept_lane.sh l8c`，通过 `PYTEST_ADDOPTS=--timeout=300` 注入超时 → 最终 **879 passed / 1 skipped / 1 failed**，53 个相关测试文件。内部 `pytest rc=1`；脚本外壳仍退出 0，不能据此外壳退出码宣称通过。唯一失败为 `tests/test_file_size_ratchet.py::test_god_files_do_not_grow_past_baseline`，不是高负载偶发。
- 失败源证据：`git show HEAD:app_desktop/panels.py` 与当前文件均 **2209** 行，上限 `2167+40=2207`；`git show HEAD:fitting/hp_fitter.py` 与当前文件均 **932** 行，上限 `890+40=930`。逐字节比较均与 HEAD 相同。本 lane 未修改两文件或 ratchet 基线。
- `app_web/blueprints/collaborate.py` **854 行 ≤ 870**；辅助逻辑在 21 行的新模块中。固定锁嵌套：事件顺序锁 → `_sid_lock` → registry 锁，registry 不获取外层锁。
- `ruff check` 全部新增/修改 Python → **All checks passed**。未修改四个 strict 包，不要求 mypy；额外复核曾运行非门禁 mypy，产生 70 条诊断（含既有 glue 与测试），不宣称类型检查全绿。
- `node --check`：`collab.js`、`collab-ui.js`、`spreadsheet.js`、`i18n.js`、`vendor/socket.io.min.js` → 全部通过。
- `git diff --check` → 通过；最终 `git status --short` 中仅保留本报告列出的改动，未暂存/提交。
- 只读代码、Python、JavaScript 复核中已确认的问题均已修复并复核通过；JS 最终复核 **19 passed**，Python 快照顺序复核 **2 passed**。无真实浏览器或生产部署验证，不将 Node 假 DOM 测试等同于浏览器验收。

Vendor：使用协调者提供并已核对 npm 官方 tarball integrity 的 **Socket.IO 4.8.4**，原样复制，未下载/修改。SHA-256：`d5d79a35039e860b32bdef4795528b05c2f788d4b2d9dacc913120e2878f7b3f`；文件头保留 `Released under the MIT License`，另附原始许可证。

## 已有测试改动

- `tests/test_collab_integration.py::_app_and_sio` 及 `test_create_app_with_socketio_does_not_eagerly_import_desktop_or_compute_stack` — 显式启用协作，适配默认关闭的新契约，保留原有能力与导入隔离断言。
- `tests/test_collab_integration.py::test_collab_session_get_accepts_token_via_query` → `test_collab_session_get_rejects_token_via_query` — 原查询令牌接受行为正是本任务要删除的行为；改为严格断言 404，仍不回显令牌。
- `tests/test_collaborate_session.py::test_registry_leave_removes_empty_session` → `test_registry_leave_retains_empty_session` — 按空闲 TTL 新契约断言空参与者与保留计数。
- `tests/test_fd_l7b_collaboration_and_sse.py::collab_app` — 仅增加启用环境变量，所有 L7b 回归断言不变。
- `tests/test_phase_c_regressions.py::test_session_registry_multi_session_per_sid_via_join_set`、`test_duplicate_participant_names_counted_separately` — 仅将“空房立即删除”断言改为“保留空房、参与者为空”，保持跨会话隔离与同名 refcount 验证。

## 越界修改

- `app_web/static/js/spreadsheet.js` — **2 行**：隐藏数据字段关联现有表格实例，并在同步时发冒泡 input；协作层据此捕获数据修改、调用现有 `loadFromText` 更新可见表格。Node 无原生 Event 的环境保留兼容；未改 L5b 的焦点/粘贴/清空行为。
- `tests/test_phase_c_regressions.py` — 非专用协作测试文件，仅上节列出的两个受影响协作测试，属于派发允许的已有协作测试更新。

## 风险与遗留

- **验收阻塞：** 继承基线两个非本 lane 文件触发行数冻结，需要协调者处理；未通过增大基线、删除无关源码或跳过测试规避失败，未达到要求的 0 failed，故状态为 BLOCKED。
- 协作按页面发送完整表单快照，顶层覆盖、最后到达者生效；并行编辑可能覆盖，无冲突合并/持久化/编辑锁。单进程内存注册表，重启丢失会话；容量压力可提前回收空会话。这些限制已在双语说明中明确。
- 关闭对话框保持连接；离页会取消未完成加入/创建，恢复页面后可再次加入。刷新时令牌不保存，需使用原分享链接。
- 未进行 commit、安装、真实服务启动或其他 worktree 操作。
