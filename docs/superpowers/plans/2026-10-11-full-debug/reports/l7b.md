# L7b 报告
状态：DONE_WITH_CONCERNS

## 条目
| ID | 结果 | 根因（1–2 句） | 修复摘要 | 新测试（文件::名称） | RED 失败摘要 |
|---|---|---|---|---|---|
| L7b-1 | FIXED | workspace/report bundle 读取器只校验 manifest 声明的成员，未拒绝 archive 中的额外成员，导致读写循环可能静默丢失数据。 | 在 `shared.archive_validation` 增加精确成员集合校验；workspace 使用双语错误并复用 helper；report bundle 删除重复实现。 | `tests/test_fd_l7b_archive_exact_members.py`::全部；`tests/test_fd_l7b_workspace_members.py`::全部 | 前手半成品已同时包含实现和测试；接手时 13 个既有半成品测试直接通过，旧实现下的 RED 收据未留存。 |
| L7b-2 | FIXED | `leave` 直接信任事件中的 session/participant，未验证发送 sid 的实际成员关系。 | 从 sid→成员映射推导身份；未加入、跨会话或伪造 participant 的 leave 返回 `NOT_JOINED`；正常 leave 仍广播 `left`。 | `tests/test_fd_l7b_collaboration_and_sse.py`::`test_leave_from_unjoined_socket_does_not_remove_participant`、`test_leave_only_removes_own_membership_and_broadcasts`、`test_leave_cannot_target_a_different_session`、`test_normal_leave_removes_sender_and_broadcasts` | 未加入连接可移除 alice；bob 伪报 alice 时没有按 bob 广播/移除。 |
| L7b-3 | FIXED | 会话达到上限时无条件淘汰最旧会话，创建接口也没有按 IP 限速。 | 增加按 IP 滑动窗口限速（TESTING 默认保持与 SSE 一致，可用环境变量显式开启）；容量满时只回收空会话，在线会话保留，否则返回 503 双语错误；新增部署配置。 | `tests/test_fd_l7b_collaboration_and_sse.py`::`test_collab_create_rate_limit_is_enabled_explicitly_in_testing`、`test_collab_capacity_refuses_to_evict_online_session`、`test_collab_capacity_reclaims_empty_sessions` | 原实现无 `COLLAB_RATE_MAX_REQUESTS`，容量满仍返回 200 并淘汰在线会话。 |
| L7b-4 | FIXED | SSE deadline 只在同步拟合结束后检查，锁等待、findroot 单次迭代和客户端断开均未触发取消。 | deadline 前分段获取 mpmath 锁；核心服务接收 cancellation checker；梯度函数每次求值检查取消；SSE 流使用 `stream_with_context` 保留请求上下文并读取 WSGI 输入关闭信号；超时统一发 `Timeout` 并释放锁。选择规格方案 (a)，复用现有 `SessionService` 协作取消机制。 | `tests/test_fd_l7b_collaboration_and_sse.py`::`test_sse_deadline_cancels_submit_and_releases_lock`、`test_sse_deadline_covers_lock_wait`、`test_sse_client_disconnect_signal_is_available`、`test_fitter_gradient_checks_cancellation` | 慢速假服务先返回普通 `ValueError`；锁等待和 findroot 取消测试在修复前分别未返回 Timeout/未抛出 `CoreJobCancelled`。 |

## 提交
- 未提交，由协调者提交
- L7b-1：`shared/archive_validation.py`、`shared/workspace_io.py`、`datalab_core/report_bundle.py`、`tests/test_fd_l7b_archive_exact_members.py`、`tests/test_fd_l7b_workspace_members.py`
- L7b-2/L7b-3：`app_web/blueprints/collaborate.py`、`tests/test_fd_l7b_collaboration_and_sse.py`
- L7b-4：`app_web/blueprints/sse.py`、`fitting/hp_fitter.py`、`tests/test_fd_l7b_collaboration_and_sse.py`
- 配置文档：`docs/web/deploy.md`、`docs/web/deploy.en.md`

## 验证
- `$PY -m pytest -q -p no:cacheprovider tests/test_fd_l7b_*.py` → `24 passed`
- 相关模块测试（45 个文件，`-n 2`）→ `872 passed, 2 skipped, 1 warning`
- `$PY -m ruff check ...`（全部改动 Python 文件）→ `All checks passed`
- `$PY -m mypy shared fitting extrapolation_methods datalab_latex` → `Success: no issues found in 92 source files`
- `git diff --check` → 通过
- `git status --short` → 仅包含本 lane 改动，未提交

## 已有测试改动
- 无。仅新增 `tests/test_fd_l7b_*.py` 回归测试。

## 越界修改
- 无。`datalab_core/report_bundle.py` 和 `shared/archive_validation.py` 属于 L7b-1 半成品及其直接归档依赖；其余修改均在规格所有权范围内。

## 风险与遗留
- 客户端断开检测采用 WSGI `wsgi.input.closed` 的 best-effort 信号；不同生产 WSGI/反向代理实现可能不暴露该状态。deadline、锁等待、请求上下文保留和核心迭代取消均有测试覆盖。
- L7b-1 半成品未保留 RED 执行记录；实现根因可从旧读取路径确认，当前 archive/workspace/report bundle 回归测试均通过。
- 相关测试中的 duplicate ZIP manifest 警告来自既有测试构造，未改变测试结果。
