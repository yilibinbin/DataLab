# Web 前端终审修复第 2 轮报告

状态：DONE_WITH_CONCERNS

## 条目

| 项目 | 根因 | RED 证据 | 修复 | GREEN 证据 |
|---|---|---|---|---|
| B3：queued 后 error 重复提交 | 收到 `queued` 后服务端已启动计算，但 error 事件仍无条件调用普通提交回退。 | `tests/test_fd_final_r2_webfront.py::test_queued_error_does_not_fallback_to_duplicate_submission` 失败：普通提交计数为 1，期望 0。 | 接受后 error 改走中断提示与显式重新提交；queued 前 error 保留原自动回退。 | r2 测试通过；L8B 测试仍验证 queued 前 error 自动回退。 |
| bfcache 协作恢复 | `pagehide` 永久移除协作监听并断开观察器，恢复时没有注册或重连；普通 enter 还会丢弃未发送草稿。 | `test_collaboration_rejoins_after_bfcache_restore_and_syncs_edits` 失败：恢复后 join 次数仍为 1；扩展草稿断言失败，恢复快照覆盖草稿。 | 区分 bfcache 暂停与永久 teardown；恢复时重挂五个协作监听、观察器并重连原会话，保留 dirty 草稿。流式替换仍调用永久 teardown。 | r2 恢复/草稿/编辑同步测试通过；`test_fd_l8c_*` 及验收脚本相关测试通过。 |
| 语言 URL 同步 | `setLang` 只更新语言状态，不修改当前 URL 的 `lang` 查询参数。 | `test_language_switch_updates_url_lang_and_preserves_query` 失败：`history.replaceState` 未调用。 | `setLang` 使用 `history.replaceState` 更新 `lang`，同时保留其余查询参数及 hash。 | r2 语言测试通过，断言 `/stats?lang=zh&view=full`。 |
| modal 表格宽度 | modal 打开时跳过尺寸整理；较宽数据行不会扩充表头，导致网格列与序列化不一致。 | `test_modal_spreadsheet_load_expands_to_widest_data_row` 失败：表头只有 `x,y`，数据行为 `1,2,3`。 | 加载时按最宽数据行补充表头并补齐网格；modal 仍不强制添加默认空列。 | r2 测试与两条受影响的 L5B modal 用例通过；完整指定测试组通过。 |

## 改动文件

- `app_web/static/js/stream-submit.js`
- `app_web/static/js/collab-ui.js`
- `app_web/static/js/i18n.js`
- `app_web/static/js/spreadsheet.js`
- `tests/test_fd_final_r2_webfront.py`
- `docs/superpowers/plans/2026-10-11-full-debug/reports/final-r2-webfront.md`

## 验收

- RED：新增 r2 测试首次运行 4 failed；分别命中 queued error 重复提交、bfcache 未重连、语言 URL 未更新、modal 表头少列。草稿保留扩展断言也先失败，确认快照覆盖本地草稿。
- `tests/test_fd_final_r2_webfront.py` → 4 passed。
- 简报指定测试组：`tests/test_fd_final_r1_webfront.py tests/test_fd_l8b_*.py tests/test_fd_l8c_*.py tests/test_fd_l5a_*.py tests/test_fd_l5b_*.py` → 452 passed, 1 warning。
- `/Users/fanghao/Code/data_extrapolation_gui/DataLab-review/.worktrees/_fd-tools/accept_lane.sh fr2-webfront` → rc=0；567 passed；ruff 全通过；4 个改动 JS `node --check` 全通过。
- `git diff --check` → 通过。
- 独立只读代码审阅 → 未发现有证据支持的问题。

## 验收限制

验收脚本的 `tee` 目标 `/Users/fanghao/Code/data_extrapolation_gui/DataLab-review/.worktrees/_fd-tools/out/accept-fr2-webfront.txt` 位于本工作区可写范围之外，日志写入报 `Operation not permitted`；脚本仍继续完成全部测试和静态检查并返回 0。

## 遗留

无代码遗留。工作区改动按要求保留，未提交、推送或切换分支。

## 协调者验收
`accept_lane.sh fr2-webfront`（原始环境）：40 个测试文件 567 passed / 0 failed；ruff 与 4 个 JS `node --check` 通过。阅读：`queued` 后的 `error` 走 `interrupted()`；`pagehide{persisted}` 挂起、`pageshow{persisted}` 重新挂接并以保留草稿方式重新加入，文档替换路径仍彻底拆除。
