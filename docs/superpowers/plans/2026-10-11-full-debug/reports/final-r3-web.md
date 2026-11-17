# Web 终审修复第 3 轮报告
状态：DONE_WITH_CONCERNS

## 条目
| ID | 结果 | 根因 | 修复摘要 | 新测试 | RED 失败摘要 |
|---|---|---|---|---|---|
| W3-1 固定表头扩列 | FIXED | 加载器按最宽数据行扩展所有表头，忽略固定表头配置。 | 仅非固定表头执行自动扩列；固定表头仍保留超宽数据行内容。 | `tests/test_fd_final_r3_web.py::test_spreadsheet_expands_only_nonfixed_headers_on_wide_data_rows` | Node 断言实际 `['x','y','C']`，期望 `['x','y']`。 |
| W3-2 Bootstrap 种子符号 | FIXED | Web 解析器只接受 `isdecimal()`，拒绝桌面及核心支持的负整数和显式正号。 | 接受单个前导 `+`/`-` 的十进制整数文本，保留双语错误；核心运行结果与桌面 `int()` 负种子一致。 | `tests/test_fd_final_r3_web.py::test_web_bootstrap_seed_accepts_signed_integer_text_and_is_reproducible`、`::test_web_bootstrap_seed_rejects_non_integer_text` | `-1` 被拒绝并报“非负整数”；指数、小数、内部空白拒绝用例原先通过。 |
| W3-3 流错误帧文案 | FIXED | 错误帧声称会重新提交，和已接受请求后的客户端行为不符。 | 改为双语中性文案“进度连接失败 / Progress connection failed”。 | `tests/test_fd_final_r3_web.py::test_stream_error_frame_describes_connection_failure_without_resubmission` | 收到的帧仍含“正在重新提交 / resubmitting”。 |
| W3-4 次数错误回显 | FIXED | 上限错误将完整的 Decimal 文本写入双语消息，长输入会生成超长回显。 | 回显超过 32 字符时截为前 32 字符并加省略号；短的紧凑科学记数形式不变。 | `tests/test_fd_final_r3_web.py::test_bootstrap_resample_error_truncates_long_user_input`、`::test_bootstrap_resample_error_keeps_compact_decimal_form` | 5000 位输入完整出现在异常消息中。 |

## 改动文件
- `app_web/static/js/spreadsheet.js`
- `app_web/logic/common.py`
- `app_web/blueprints/stream.py`
- `shared/statistics_workflow_specs.py`
- `tests/test_fd_final_r3_web.py`

## 验收结果
- RED：`$PY -m pytest -q -p no:cacheprovider --timeout=600 tests/test_fd_final_r3_web.py` → 4 failed、4 passed；4 个失败均对应上述缺陷。
- 新测试 GREEN：同一命令 → 8 passed。
- 指定回归：`tests/test_fd_final_r2_webfront.py tests/test_fd_final_r2_corestat.py tests/test_fd_final_r1_webback.py tests/test_fd_l8a_*.py tests/test_fd_l8b_*.py tests/test_fd_l5b_*.py` → 610 passed；合并新测试计 618 passed。
- `accept_lane.sh fr3-web` → 内部测试 1304 passed、ruff rc=0、mypy 97 个源文件无问题、`node --check app_web/static/js/spreadsheet.js` 通过。脚本因沙箱限制不能打开 `/dev/fd/62` 或写入 `_fd-tools/out/accept-fr3-web.txt`，因此脚本日志 tee 阶段报错；脚本仍实际完成并报告了以上检查。
- 单独 `$PY -m ruff check app_web/logic/common.py app_web/blueprints/stream.py shared/statistics_workflow_specs.py tests/test_fd_final_r3_web.py` → All checks passed。
- `/opt/homebrew/bin/node --check app_web/static/js/spreadsheet.js` → 通过；`git diff --check` → 无输出。

## 已有测试改动
- 无。

## 越界修改
- 无。

## 风险与遗留
- 验收脚本结果完整，但其重定向日志未能写入脚本约定路径；这是沙箱文件权限限制，不影响脚本中已执行并返回的测试和静态检查结果。
- 无未复现条目。

## 协调者验收
`accept_lane.sh fr3-web`（原始环境）：72 个测试文件 1304 passed / 0 failed；ruff、mypy、`node --check` 通过。
