# Webfront 终审修复第 1 轮报告

状态：DONE

## 条目

| ID | 结果 | 根因 | RED 证据 | 修复 | GREEN 证据 |
|---|---|---|---|---|---|
| 1 | FIXED | `document.open()` 保留 Window 全局词法环境；页面二次写入会让顶层 `let/const` 重复声明并阻止脚本执行。 | Chromium 复现：第二次写入报 `SyntaxError: Identifier 'uiSpecs' has already been declared`；新增 Flask/Node 同上下文二次执行测试也覆盖五个页面 GET 与 POST。 | `ui_specs.js` 顶层词法变量改为 `var`；回归测试对模板内联和引用的本地经典脚本逐次执行两遍。 | 新增测试通过；lane 验收相关测试 `535 passed`。 |
| 2 | FIXED | 文档替换不触发 `pagehide`，旧协作 socket、监听、observer 与 debounce 会留在同一 Window。 | Node harness 以已连接协作、待处理 debounce 后触发流式结果，原实现无法满足断开和清理断言。 | 添加 `DATALAB_PAGE_TEARDOWN`，协作 transport 与 UI 清理注册显式钩子；`pagehide` 复用同一清理函数。 | `test_stream_and_collaboration_replacement_lifecycle_and_accepted_disconnect`、L8c teardown 测试通过。 |
| 3 | FIXED | `queued` 后连接故障仍执行普通表单提交，可能重复计算。 | 新 Node 回归覆盖接受前网络失败、接受后断流、服务端 `error` 事件；接受后断流路径在实现前会触发重复提交断言。 | 仅接受前失败与协议 `error` 回退；接受后断流显示双语状态并提供重新提交按钮。 | 新流式测试通过；既有 L8b 测试保持兼容。行为变化是接受后断流改为用户确认重新提交。 |
| 4 | FIXED | 协作框引用未定义的 `--panel`，浅色主题回退深色底色。 | CSS 自定义属性定义/引用静态测试失败。 | 改用已定义的 `--card`、`--text` 与 `--border`。 | CSS 变量检查通过。 |
| 5 | FIXED | 统计选项混排双语；辅助提示没有随工作流隐藏，初始 HTML 与 JS 显隐规则不一致。 | 新增测试检查 zh/en 的服务端选项、样本/值列提示和工作流切换显隐；原模板不满足语言与提示断言。 | 统计下拉项加入双语属性并按首屏语言渲染；标准模式选项恢复 `data-i18n`；提示复用 workflow field 显隐规则；客户端语言初始化遵循服务端 query/cookie，避免 hydration 切回旧语言。 | `test_stats_workflow_labels_and_conditional_hints`、`test_server_language_precedes_stale_local_storage`、显隐和结果页测试通过。 |
| 6 | FIXED | `unauthorized_or_state_too_large` 被误报为大小错误。 | 协作错误映射回归断言在实现前失败。 | 仅 `patch_too_large` 显示大小提示；授权/状态错误使用双语通用失败提示。 | L8c 前端及新回归通过。 |
| 7 | FIXED | 高级统计结果标题直接显示内部 workflow id。 | 统计 POST 回归断言期望双语工作流显示名，原输出是内部标识。 | 结果 partial 复用工作流选项中的双语名称。 | `test_stats_advanced_result_renders_bilingual_workflow_name` 通过。 |
| 8 | FIXED | 表格加载数据时未恢复最小列数。 | 新 Node 表格测试断言加载后保留 `minCols`。 | 数据加载后调用 `_ensureMinSize()`。 | L5b 测试及新测试通过。 |
| 9 | FIXED | CSV 表头未转义，逗号、引号或换行会破坏列结构。 | 新 Node CSV 回归用含特殊字符的表头验证解析。 | 表头和单元格共用 CSV 转义函数。 | 新测试及表格兼容测试通过。 |
| 10 | FIXED | sticky 进度面板置顶位置为 0，会被顶部导航遮挡。 | CSS 回归检查发现原 `top: 0`。 | 增加桌面和窄屏导航偏移变量并应用于进度面板。 | CSS 回归通过，全部相关 Web 测试通过。 |

## 改动文件

- `app_web/static/js/collab-ui.js`
- `app_web/static/js/collab.js`
- `app_web/static/js/i18n.js`
- `app_web/static/js/number_format.js`
- `app_web/static/js/spreadsheet.js`
- `app_web/static/js/stream-submit.js`
- `app_web/static/style.css`
- `app_web/static/ui_specs.js`
- `app_web/templates/base.html`
- `app_web/templates/partials/stats_results.html`
- `app_web/templates/stats.html`
- `tests/test_fd_final_r1_webfront.py`
- `tests/test_fd_l8c_frontend.py`：增加 teardown/debounce 清理回归。

## 验收

- `tests/test_fd_final_r1_webfront.py` 与定向 L8a/L8c 回归：`21 passed`（新回归单独运行）。
- 指定 L5a/L5b/L8a/L8b/L8c 测试集：`692 passed`，1 条既有 DEBUG 模式 RuntimeWarning。
- `accept_lane.sh fr1-webfront`：自动选出的相关测试 `535 passed`；Ruff、7 个 JS `node --check` 全过，pytest rc=0。
- 新回归文件最终单独运行：`21 passed`。基线 `e628846` 映射复跑：`21 failed`，包括重复执行时报 `SyntaxError: Identifier 'uiSpecs' has already been declared` 及各缺陷断言失败。
- `git diff --check` 通过。
- 验收脚本将输出 tee 到 worktree 外 `_fd-tools/out/accept-fr1-webfront.txt` 时被 sandbox 拒绝；脚本仍完成测试和静态检查并返回 0。
- 未运行全量测试；未提交或推送。

## 协调者验收
- `accept_lane.sh fr1-webfront`：38 个测试文件 535 passed / 0 failed；ruff 与 7 个 JS `node --check` 通过。
- 真实浏览器端到端（Chromium，本机 127.0.0.1 开发服务器）：外推页经流式接口提交并整页替换后，控制台 0 错误（修复前同类写法实测报 `Identifier 'uiSpecs' has already been declared`）；替换后的页面与重新加载的页面在方法切换上表现一致（幂律显示 3 个参数输入，Levin 隐藏）。
