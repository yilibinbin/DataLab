# L8c 报告

状态：DONE（L8c-1…L8c-4 与审查修复第 2 轮均完成；最终 lane 验收通过）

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

## 审查修复第 1 轮

状态：**DONE**。本轮基于 `fd/l8c-web-collab@728e23c`，审查基准为 `git diff fix/full-debug-20261011...HEAD`；四项 Important 均修复，指定验收 **892 passed / 1 skipped / 0 failed，pytest rc=0**。上文 BLOCKED、初始验收数字和并发语义是初次实现的历史记录；本节及当前双语指南为本轮验收结论。未修改 ratchet 基线或其他 lane 文件。

### 逐项根因、RED、修复与 GREEN

本轮先加入回归测试、在未修复生产代码上确认 **6 failed（0.77 s）**，再实施修复；最初 Node 异步夹具的错误已先纠正，不计入缺陷 RED。测试运行实际 `collab.js`、`collab-ui.js`、`spreadsheet.js`，复用 L5b 的 DOM/冒泡事件模型，不替换 `loadFromText`。后端使用 Flask-SocketIO 测试客户端，不监听端口。

| 问题 | 根因 | RED 证据 | 修复 | GREEN 证据 |
|---|---|---|---|---|
| 1. 并发更新不收敛 | 不回显发送者，消息没有版本，客户端无条件应用补丁；旧回显也可能覆盖更新的本地输入。 | `test_interleaved_updates_echo_versions_and_converge`：快照版本 `None != 0`；`test_transport_interleaving_discards_stale_versions_and_preserves_inflight_edits`：逆序回放最终 `'A' != 'B'`；`test_own_echo_preserves_unsent_input_until_debounce`：旧回显导致 `'A' != 'newer'`。 | registry 锁内原子合并、递增版本并复制快照；HTTP/入房快照含版本；每次接受向所有成员发送该版本完整共享状态，支持跳过旧版本时仍保留其他页面。客户端保留最高版本，用发送序号/回显确认保护后续在途输入，UI dirty 标记保护未发送输入；拒绝响应带受限关联序号，解除等待并恢复已接受状态，重连后重新调度未发送修改。 | 上述测试全部通过；真实双客户端 A/B 数据包回放到两个独立生产 JS 上下文，其中一端逆序接收，最终均为服务器的 B。补测跨页快照与两线程 registry 写入的版本/状态一致性。 |
| 2. 表格拒绝补丁后隐藏值被改 | `applyPatch` 先写隐藏字段，再调用会返回 false 的表格加载方法。 | `test_rejected_sheet_patch_keeps_hidden_and_visible_values_atomic`：51 列被真实加载器拒绝，可见表格不变，隐藏字段却变成 51 个 x。 | 先执行表格校验/加载，仅成功后提交远端隐藏值与 changed 列表；拒绝时保留原表格和隐藏值，使用现有表格 alert。 | 同名测试通过，逐项断言表格序列化、隐藏字段均未改变、changed 为空且提示存在。 |
| 3. 文本视图不触发实时同步 | body 下的文本编辑器只更新隐藏值，main 收不到数据变化事件。 | `test_text_view_input_bubbles_to_collaboration_and_debounces`：真实输入事件之后 main 收到 `0 != 2` 次通知。 | `_onTextViewInput` 更新隐藏值后派发冒泡 input；表格单元格/表头的 150 ms 序列化防抖前也立即通知，以保护期间的本地修改。`spreadsheet.js` 总计仅增加 3 行，保留既有 150 ms 序列化及焦点/粘贴/清空逻辑。 | 同名测试通过：body 挂载的文本编辑器连续两次输入，经隐藏字段冒泡给 main，300 ms 后仅发送一次最新文本。全部 L5b **127 passed**。 |
| 4. 远端更新使单元格失焦 | `loadFromText` 重建表格节点，协作路径没有保存活动单元格。 | `test_remote_sheet_patch_restores_cell_focus_and_clamps_without_stealing`：远端重绘后 activeElement 不再是 cell(1,2)。 | 协作加载前保存打开编辑器内活动的可编辑单元格位置与选区偏移；加载成功后恢复 roving tabindex、焦点和选区，删除行列/缩短文本时夹取；闭合编辑器或外部焦点不抢焦点。 | 同名测试与 `test_remote_sheet_patch_restores_selection_and_clamps_offsets` 通过，覆盖位置夹取、选区 2…5 缩至 2…3、空单元格 0…0、编辑器关闭/外部焦点。 |

补充审查闭环（同属问题 1/3，均先复现 RED 再修复）：

- `test_rejected_submission_does_not_block_later_remote_updates`：拒绝后仍等待自己的回显，后续远端状态永久积压；RED 后增加错误关联序号与待确认提交处理，GREEN。
- `test_reconnect_sends_unsent_input_after_snapshot`：重连后发送记录为 undefined，未恢复防抖；RED 后恢复 dirty 调度，GREEN。
- `test_real_grid_input_is_protected_during_spreadsheet_debounce`：真实单元格输入与 150 ms 同步之间接收补丁，`'old-peer' != 'new-local'`；RED 后立即发出待同步通知，GREEN。
- 这些补充回归与后端/焦点测试最终合计 **19 passed（2.13 s）**。新增选区测试的初始 Range 夹具及并发测试对 `create()` 活对象的误用已纠正，不把测试夹具失败记为生产缺陷。

### 最终验证

环境统一使用 `/Users/fanghao/miniconda3/bin/python`，`QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1`；pytest 加 `-p no:cacheprovider --timeout=300`，并行最多 `-n 2`。

- 指定命令：`PYTEST_ADDOPTS=--timeout=300 ACCEPT_WORKERS=2 /private/var/folders/p6/mbyd_p7d1md2wcqhq2g07tw00000gn/T/opencode/datalab-debug/accept_lane.sh l8c` → **54 个测试文件，892 passed / 1 skipped / 0 failed / 1 warning（32.98 s），pytest rc=0；ruff rc=0；所有脚本列出的 JS 检查成功**。警告为既有 debug 启动策略用例的预期 RuntimeWarning，无高负载偶发失败或重跑项。
- 脚本第 15 行 `tee` 进程替换写 `/dev/fd/62` 被沙箱拒绝；测试、ruff、node 和状态检查仍完整运行，以上结果来自工具捕获的实际输出，未把外层退出码单独当作测试通过证据，未声称既定 tee 文件已更新。
- `pytest tests/test_fd_l8c_*.py` → **48 passed / 0 failed（5.29 s）**，1 个预期 debug 警告。
- `pytest tests/test_fd_l5b_*.py` → **127 passed（8.93 s）**，焦点/粘贴/清空回归全部通过。
- 修改 Python 的 `ruff check` → **All checks passed**。
- 三个本轮修改 JS 分别 `node --check` → 全部退出 0；验收另包含 `i18n.js` 与 vendor 的语法检查。
- `collaborate.py` **864 行 ≤ 870**；保留最外层 `ordered_events`、`_sid_lock` → registry 锁顺序、Flask 授权与 sid 当前成员双重检查；大小上限与错误码不变。
- `git diff --check` → 通过。Python、JavaScript 与测试/协议文档只读复核均无剩余可操作发现；最终验收由主代理独立执行。
- 没有安装依赖、启动真实服务或监听端口；未做真实浏览器验收，不将 Node DOM 模型等同于真实浏览器。

### 已有测试改动

- `tests/test_fd_l8c_backend.py::test_joiner_receives_snapshot_only_itself`：完整快照新增版本断言，保留只向加入者发送快照的断言。
- `tests/test_fd_l8c_frontend.py::test_socket_client_events_csrf_and_leave`：Socket.IO 夹具补齐快照/更新版本，CSRF、通知、leave 和取消断言不变。
- `tests/test_collab_integration.py::test_state_update_broadcasts_to_other_participants` 重命名为 `test_state_update_broadcasts_to_all_participants`：原“不回显发送者”正是本轮待修复契约；现在断言两端收到完全相同的带版本数据。

### 本轮改动文件

- `app_web/blueprints/collaborate.py`
- `app_web/static/js/collab.js`
- `app_web/static/js/collab-ui.js`
- `app_web/static/js/spreadsheet.js`
- `tests/test_fd_l8c_backend.py`
- `tests/test_fd_l8c_frontend.py`
- 新增 `tests/test_fd_l8c_review.py`
- `tests/test_collab_integration.py`
- `docs/web/collaboration.zh.md`
- `docs/web/collaboration.en.md`
- 本报告 `docs/superpowers/plans/2026-10-11-full-debug/reports/l8c.md`

无越界修改。未执行 commit、push、切分支、stash、reset、clean 或 merge，改动留在工作区供协调者验收提交。

## 审查修复第 2 轮

状态：**DONE**。本轮基于 `be533e2`，未提交或修改分支。

### 逐项根因、RED、修复与 GREEN

1. **Important：无效表格文本草稿发布造成永久分歧 — FIXED**
   - 根因：`_onTextViewInput` 未检查表格加载限制就更新隐藏字段并冒泡通知；协作的 64 KiB 检查无法阻止 51 列文本。
   - RED：`test_invalid_text_view_draft_is_not_published_then_valid_text_syncs` 在旧实现上出现 `1 !== 0`（无效输入仍发送一次）。补齐测试后仅临时恢复 HEAD 的 `spreadsheet.js` 再验证，单客户端与双客户端回归均失败（2 failed）；随后恢复本轮修复。
   - 修复：在文本输入写入隐藏字段前调用同一 `DataLabSpreadsheet.checkPasteLimits(text, PASTE_LIMITS)`，沿用 `_pasteNoticeKey` 与现有 alert；拒绝时草稿留在文本编辑器，隐藏字段不变且不派发同步事件。有效输入清除提示并继续原同步路径。最终只需 `spreadsheet.js` 增加 3 行；撤去临时的 UI 层重复校验，`collab-ui.js` 无最终差异。
   - GREEN：单客户端验证无效输入不发包、隐藏字段保持原值、提示存在、修正后发包。`test_text_draft_two_clients_replay_real_server_packets` 使用两个隔离生产 JS 上下文（真实 spreadsheet/transport/UI 与 `loadFromText`），无效输入零发包且两端隐藏值和表格序列化一致；修正后的唯一提交交给真实 Flask-SocketIO 测试客户端，实际广播/确认回放后两端隐藏值一致，发送者切回表格后两端表格序列化一致。

2. **Minor：广播泄露 `sender_sid` — FIXED**
   - 根因：全员广播带发送者连接标识和序号，客户端通过 `socket.id` 判定确认。
   - RED：修订 `test_interleaved_updates_echo_versions_and_converge` 后，在临时恢复 HEAD 的 `collaborate.py` 上运行，严格 `{patch, version}` 键集断言失败（1 failed），验证完恢复本轮代码。早先的回放夹具缺少 ack 不是旧后端缺陷的 RED，不以其作为证据。额外确认乱序用例在未设置版本门槛时得到 `'older peer' != 'local'`，随后修复。
   - 修复：广播仅 `{patch, version}`；同一个 `ordered_events` 临界区中随后向 `to=sid` 发 `{client_sequence, version}` 的 `state_ack`。客户端从独立确认推进 acknowledged，等待其版本对应的状态已到达才释放缓冲；删除 `socket.id` 比较，重连清除确认版本门槛。registry 内递增版本、锁顺序与错误回复关联序号均未改变。
   - GREEN：后端检查每端仅收到自己的确认、确认紧随对应版本广播；真实双端广播与确认回放（含逆序广播）收敛。前端覆盖确认先到、旧确认不覆盖更新在途输入、旧/重复版本、拒绝和重连。

### 验证

所有 pytest 使用 `/Users/fanghao/miniconda3/bin/python`，设置 `QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1`；最终命令均含 `-p no:cacheprovider --timeout=300`，并行不超过 2。

- `pytest tests/test_fd_l8c_*.py tests/test_fd_l5b_*.py` → **178 passed**，1 个既有 debug 警告；L5b 焦点/粘贴/清空测试未修改。
- `PYTEST_ADDOPTS=--timeout=300 ACCEPT_WORKERS=2 /private/var/folders/p6/mbyd_p7d1md2wcqhq2g07tw00000gn/T/opencode/datalab-debug/accept_lane.sh l8c` → **54 个测试文件，895 passed / 1 skipped / 0 failed（31.74 s），pytest rc=0**；1 个既有 debug 警告。
- 指定脚本中的 ruff → **All checks passed，rc=0**；`node --check` 对两个本轮修改 JS 及脚本所列其他 JS 均通过。`git diff --check` 通过。
- 验收脚本第 15 行 tee 的 `/dev/fd/62` 写入被沙箱拒绝，未阻断测试/静态检查；结果取自实际工具输出，不声称 tee 日志已保存。
- 限定范围的独立只读代码复核未发现可操作缺陷；验收由主代理实际执行。
- `collaborate.py` **870 行 ≤ 870**，未修改行数基线。
- 无依赖安装、无真实服务/监听端口；Node DOM 模型与 Socket.IO 测试客户端不等同于真实浏览器验收。

### 已有测试改动

- `test_fd_l8c_backend.py::test_interleaved_updates_echo_versions_and_converge`：删除旧广播身份契约，增加私有确认内容/顺序断言，并回放服务器实际确认。
- `test_fd_l8c_review.py`：`remote` 夹具模拟独立 `state_ack`，保留原收敛、在途输入及拒绝断言；新增草稿限制、确认版本门槛回归。
- `test_fd_l8c_frontend.py::test_socket_client_events_csrf_and_leave`：补充发送与独立确认事件路径，保留原断言。

### 改动文件

- `app_web/blueprints/collaborate.py`
- `app_web/static/js/collab.js`
- `app_web/static/js/spreadsheet.js`
- `tests/test_fd_l8c_backend.py`
- `tests/test_fd_l8c_frontend.py`
- `tests/test_fd_l8c_review.py`
- `docs/web/collaboration.zh.md`
- `docs/web/collaboration.en.md`
- 本报告 `docs/superpowers/plans/2026-10-11-full-debug/reports/l8c.md`

未执行 commit、push、切分支、stash、reset、clean 或 merge；改动留给协调者验收提交。
