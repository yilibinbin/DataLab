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

## 审查修复第 1 轮

本轮状态：**DONE**（5 项修复及最终验收通过）。在 `fd/l7b-web-reliability` 完成审查修复；按用户要求保留未提交改动，未执行 commit、stash、reset、clean 或切分支。以下结果取代上一轮对相关行为的宽泛结论。

### 修复与 RED 收据

| 审查项 | 修复 | 回归测试 | RED 摘要 |
|---|---|---|---|
| 1：真实 SSE 路径取消与分层 | 取消令牌、ContextVar、异常、检查函数及外部取消 scope 下沉至 `shared/cancellation.py`；`datalab_core.session` 显式原样重导出，保持对象身份。两个计算模块只从 shared 导入。在真实线性模型逐点构造、拟合值循环、分解前后及协方差行循环检查取消；`_CancellableMatrix` 将检查带入 mpmath QR 的矩阵访问与工作副本，并使用 skinny QR 避免构造完整 Q；系统误差重拟合显式传播取消异常。 | `test_fd_l7b_cancellation.py::test_real_sse_deadline_interrupts_point_loop[polynomial/inverse_power]`、`test_compute_packages_do_not_import_upper_layers`、`test_linear_fit_stops_between_decompositions`、`test_linear_systematic_refit_does_not_swallow_cancellation`；另有 `test_real_sse_deadline_interrupts_qr` 分解内部取消回归与 `test_session_reexports_shared_cancellation_identity` 兼容验证。 | 50 ms deadline 下两个真实 SSE 请求耗时 **2.801 s / 8.137 s**，超过 1 s 上限；AST 检出 hp_fitter 两处 `datalab_core.session` 导入；分解及重拟合取消测试均 `DID NOT RAISE CoreJobCancelled`。独立复核发现完整 QR 的遗漏后，新增进入 QR 才启动 50 ms 预算的测试，RED 耗时 **5.613 s**；GREEN 要求 QR 未正常返回即抛出取消。 |
| 2：TTL 误删在线会话 | `_sweep_locked` 仅删除超过 TTL 且没有参与者的会话；容量满保留在线会话并返回 503。 | `test_fd_l7b_collaboration_and_sse.py::test_expired_online_session_survives_sweep_and_full_capacity` | 时间推进超过 TTL 后，读取在线会话得到 **404 而非 200**。 |
| 3：离开后残留授权 | leave 清除此会话的 Flask 授权；disconnect 清除所有授权；state_update 同时检查当前 sid 成员关系。 | 同文件 `test_leave_revokes_authorization_and_rejects_state_update`、`test_state_update_requires_current_sid_membership`、`test_disconnect_clears_all_session_authorizations` | 前两项未返回 `not_joined` error；disconnect 后仍保留两个授权 ID。GREEN 还验证共享状态不变、无更新广播，以及重新 join 后可恢复更新。 |
| 4：归档双语与固定成员 | shared 默认 unsupported/unlisted 消息使用 `_dual_msg`；workspace 移除专属模板，与 report bundle 共用同一默认模板。`fixed_members` 明确为必需成员并验证存在。 | `test_fd_l7b_workspace_members.py::test_archive_entry_points_use_consistent_bilingual_rejection[False/True]`、`test_fd_l7b_archive_exact_members.py::test_exact_member_helper_requires_fixed_members[fixed0/fixed1]` | 合法目录中未声明成员与未知目录成员分别返回单语 `unlisted attachment` / `unsupported archive path`；缺少 manifest/custom fixed member 均未抛错。 |
| 5：SSE 计时测试受冷导入影响 | 预热实际科学计算依赖；HTTP 响应 `buffered=True` 并在消费完整响应后停止计时；阈值由 0.5 s 改为 0.8 s，保留实际取消和锁获取断言。 | `test_fd_l7b_collaboration_and_sse.py::test_sse_deadline_cancels_submit_and_releases_lock` | 自然单测本次通过；在独立 pytest 进程中为首次 fitting 导入注入 **0.8 s** 延迟，原测试稳定失败：**1.028 s >= 0.5 s**。同样注入下修复后通过；保留原慢服务取消场景。 |

真实 SSE 回归使用 Flask 测试客户端，保留 `run_fitting → execute_direct_fit → fit_linear_model`，只包装内部逐点使用的 `mp.power` 注入延迟。完整消费流后，另一个线程须在 0.2 s 内获取 mpmath 锁，以避免同线程 RLock 重入造成假阳性。

### 本轮验证

- `QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 $PY -m pytest -q -p no:cacheprovider tests/test_fd_l7b_*.py` → **39 passed**。
- 协作授权修复与既有集成测试 → **32 passed, 2 deselected**；归档与 report bundle 相关测试 → **71 passed**。
- 冷导入注入复核 → **1 passed**（进程总时间 1.54 s；计时区域已排除冷导入）。
- `$PY -m mypy --cache-dir=/private/tmp/l7b-review-r1/mypy-cache shared fitting extrapolation_methods datalab_latex` → **Success: no issues found in 93 source files**；仅有可选依赖配置 unused-section 提示。
- 本轮全部改动 Python 文件 `ruff check` → **All checks passed**；`git diff --check` → 通过。
- 首次 `accept_lane.sh l7b`（69 文件）→ **1 failed, 1302 passed, 2 skipped**：`test_file_size_ratchet.py::test_god_files_do_not_grow_past_baseline` 检出 collaborate 876 行超过 870 行上限。已精简本次授权逻辑旁的旧注释，使其描述新检查并降至限制以内，未修改基线；与 QR 修复等 23 个聚焦测试一起重跑通过。
- 最终 `/private/var/folders/p6/mbyd_p7d1md2wcqhq2g07tw00000gn/T/opencode/datalab-debug/accept_lane.sh l7b` → **1304 passed, 2 skipped, 0 failed, 3 warnings**（69 文件，217.33 s，`pytest rc=0`）；脚本内 ruff rc=0，mypy **93 文件通过**。没有需要以高负载偶发失败解释或单独豁免的测试。
- 脚本内 `tee` 进程替换因沙箱 `/dev/fd/62: Operation not permitted` 无法写其默认日志，但测试和全部检查继续执行。外层重定向完整保留最终实际输出于 `/private/tmp/l7b-review-r1/accept-final.txt`；已逐项核对 pytest/ruff/mypy 结果，未仅依据脚本退出码判断通过。
- 3 条 warning 来自既有 `test_render_cache_log_scale_normalized`、`test_render_cache_log_scale_xy_same_as_yx` 的对数坐标范围，以及 `test_workspace_rejects_duplicate_manifest` 的重复 ZIP 成员构造。
- 主代理真实 1000 点 polynomial SSE 复核（不注入计算延迟）→ **0.0544 s 返回 Timeout**，确认进入 QR；50 ms 预算下不再出现原先数秒等待。
- 最终 Python 只读复核：**Approve，无 CRITICAL/HIGH 问题**；复核者报告取消测试 **7 passed**、拟合统计/SciPy 参考测试 **12 passed**、60 位精度下 12 组 full/skinny QR 的参数与协方差逐值相等。主代理独立完成上述 lane 验收与静态检查。

### 本轮已有测试改动

- `test_fd_l7b_archive_exact_members.py::test_report_bundle_rejects_member_not_declared_in_manifest` 和 `test_exact_member_helper_reports_extra_before_missing`：原先锚定单语错误，改为要求中文、双语分隔符及原英文错误内容；没有削弱拒绝断言。
- `test_fd_l7b_collaboration_and_sse.py::test_sse_deadline_cancels_submit_and_releases_lock`：用户明确要求修正计时范围与余量；现完整消费流，并保留取消、锁及耗时检查。

### 本轮改动文件

- `shared/cancellation.py`（新增）
- `datalab_core/session.py`
- `fitting/auto_models.py`
- `fitting/hp_fitter.py`
- `app_web/blueprints/collaborate.py`
- `shared/archive_validation.py`
- `shared/workspace_io.py`
- `tests/test_fd_l7b_cancellation.py`（新增）
- `tests/test_fd_l7b_collaboration_and_sse.py`
- `tests/test_fd_l7b_archive_exact_members.py`
- `tests/test_fd_l7b_workspace_members.py`
- `docs/superpowers/plans/2026-10-11-full-debug/reports/l7b.md`

### 范围与限制

- `fitting/auto_models.py` 超出原 lane 文件列表，但已由本轮用户指令明确授权；`shared/cancellation.py` 是同一指令指定的新模块。其余改动在本轮授权范围内。
- 保留 mpmath Householder QR 数学实现；矩阵包装通过公开的访问和 copy 接口把检查带入 QR，测试明确断言取消发生在 QR 正常返回之前。没有采用进程强杀；取消仍在检查点生效，单次标量运算不被抢占。mpmath 没有类型 stub，因此仅在矩阵子类声明处使用局部 `type: ignore[misc]`，其余类型门禁不变。
- 保留上一轮关于 WSGI 客户端断开信号为 best-effort 的限制。
- 临时计划、RED 日志与冷导入复现器位于 `/private/tmp/l7b-review-r1/`，未加入 Git。
