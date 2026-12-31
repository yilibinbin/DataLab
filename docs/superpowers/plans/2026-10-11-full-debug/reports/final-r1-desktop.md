# Desktop 终审修复第 1 轮报告
状态：DONE_WITH_CONCERNS

## 条目
| ID | 根因 | RED 证据 | 修复 | GREEN 证据 |
|---|---|---|---|---|
| 1 | `_has_running_worker` 同时统计更新检查、下载和验证线程，计算入口和工作区守卫因此误判繁忙。 | `test_update_threads_do_not_count_as_running_calculation` 失败：更新线程运行时返回 `True`。 | 拆分计算线程与更新线程判定；运行和工作区守卫只检查计算；退出确认检查两类线程并调用 `cancel_and_wait`，不终止更新线程。补充覆盖超时后仍存活的旧检查线程。 | 新增运行入口、工作区守卫、退出取消和旧检查线程判定测试通过；关联测试集通过。 |
| 2 | Qt 检查 worker 无条件显示进度框；超时无条件告警，自动检查失败也缺少失败日志。 | 自动检查成功用例观察到进度框；自动超时路径告警，目标测试失败。 | 仅手动检查创建进度框并告警；自动失败/超时记日志并调用 `mark_checked`。 | 手动/自动 × 成功/超时四种组合全部通过；自动检查无进度框、无警告且成功/超时均节流。 |
| 3 | 下载 worker 将取消异常发成通用 `failed`，控制器统一弹出更新失败；下载函数成功返回与取消同时发生时也可能误发完成。 | 取消错误直接进入 `_download_failed`，测试收到“更新失败”警告；补充测试确认取消后成功返回仍应取消。 | 增加独立取消信号和 idle 清理路径，关闭进度框、释放锁、删除 `.part`，真实失败仍告警；worker 在成功返回后再次检查取消标记。 | worker 取消/失败信号区分、成功返回竞争、资源释放和无警告断言通过；更新器关联测试通过。 |
| 4 | 暂存副本在签名/平台/启动异常后遗留，成功启动后也无旧目录回收。 | Popen 失败后仍存在 `datalab-update-*`；回收函数不存在。 | 启动前校验或 Popen 失败均清理暂存；控制器初始化时回收超过 7 天、属于当前 UID 且权限为 0700 的旧暂存目录，并核对专用标记或旧版安装包目录结构。 | 启动失败清理、过期目录回收、控制器启动触发回收及保留非本程序同前缀目录的测试通过。 |
| 5 | `_urlopen` 使用 ≤1 秒读轮询值作为建连/TLS/响应头超时；响应返回后才安装轮询。 | 延迟 1.05 秒、配置超时 3 秒的模拟连接观察到传入超时为 1 秒。 | 建连与响应头使用配置超时和剩余总时限的较小值；收到响应后把真实 socket 读超时设为 ≤1 秒并安装取消/停滞轮询。 | 延迟连接成功；读阶段取消与总时限/停滞回归通过。 |
| 6 | 多方程预览逐式渲染全部输入，无行数和字符边界；下标显示格式不能安全覆盖两位数，且单行超长 fallback 可绕开行集合截断。 | 25 行输入产生 25 个预览式，限制测试失败。补充 RED 覆盖超长单行 fallback 和单行截断元数据丢失。 | 惰性读取并最多预览 20 行、每式最多 1000 字符、总计最多 20000 字符；渲染与 fallback 均使用有界内容，截断状态在对话框显示双语提示；两位及以上下标使用完整花括号，单数字格式兼容原行为。 | 20 行/总长度/双语提示/F_{20}、超长 fallback 边界与单行截断状态断言通过；相关公式渲染旧测试通过。 |
| 7 Minor | 文本粘贴路径无条件标记工作区已修改，即使表格快照未变。 | 相同表格内容粘贴后 `_workspace_dirty` 为 `True`。 | 粘贴前后比较手动表格快照，仅有实际变化才标脏。 | 重复粘贴保持 clean 的回归测试通过；L6a 工作区测试通过。 |

## 改动文件
- `app_desktop/window_extrapolation_mixin.py`、`app_desktop/window.py`
- `app_desktop/update_controller.py`、`app_desktop/update_download_worker.py`、`app_desktop/update_installer.py`
- `app_desktop/formula_preview.py`、`app_desktop/panels.py`、`app_desktop/views/root_solving.py`、`shared/update_payload.py`
- `tests/test_fd_final_r1_desktop.py`
- `tests/test_fd_l9_review_round1.py`：把连接超时断言从 1 秒改为配置的默认建连超时；1 秒短轮询已转为响应读取阶段的约束。
- `tests/test_update_payload.py`：把传给 `_urlopen` 的断言从 1 秒改为调用方配置的 7 秒。

## 验收
- RED：`tests/test_fd_final_r1_desktop.py` 初次有效运行中 9 项失败，分别命中更新线程分类、自动进度、取消提示、安装暂存、连接超时、公式上限和重复粘贴等目标缺陷。复审补充测试在最新修复前确认 5 项失败、2 项通过，失败命中成功返回取消竞争、旧检查线程跟踪、fallback 文本上限、单行截断元数据和暂存目录边界等。
- GREEN：`tests/test_fd_final_r1_desktop.py` → `22 passed`。
- 指定集合：`tests/test_fd_l9_*.py tests/test_update_*.py tests/test_fd_l6a_*.py tests/test_fd_l6b_*.py tests/test_fd_final_r1_desktop.py` → `259 passed`。
- `ACCEPT_WORKERS=0 accept_lane.sh fr1-desktop` 选择 141 个测试文件，串行结果：`2396 passed, 1 skipped, 6 failed, 3 warnings in 973.11s`。6 个失败均为 `tests/test_latex_option_matrix.py` 的中文标题 XeLaTeX 参数组合；单项复现输出 `fontspec Error: The font "STHeiti" cannot be found`，属于简报列明的沙箱字体环境项。脚本的外部 tee 写入 `/dev/fd/62` 与 `_fd-tools/out/accept-fr1-desktop.txt` 被沙箱拒绝，但最终 pytest 摘要仍输出到会话。
- `ruff check` 所有修改的 Python 文件 → 通过。
- `mypy shared fitting extrapolation_methods datalab_latex` → `Success: no issues found in 97 source files`。
- 越界修改：`app_desktop/views/root_solving.py` 一行。预览输入恰好只有一行但被字符上限截断时，原单行快捷路径会丢失截断元数据并隐藏双语提示；改为将该情形送入有界多行预览处理。
- 大文件行数：`window.py` 3210/3221、`window_extrapolation_mixin.py` 1172/1172、`panels.py` 2202/2207，均未调高冻结基线。
- `git diff --check` → 通过。改动保留在工作区，未提交。

## 已有测试改动
- `tests/test_fd_l9_review_round1.py::test_blocked_read_cancel_is_observed_within_one_poll_and_cleans_part` — 建连超时不再等于读轮询间隔，改为验证配置默认值；读阶段短轮询由响应 socket 设置。
- `tests/test_update_payload.py::test_download_installer_verifies_size_and_sha` — 建连超时应尊重调用方 `timeout=7`，不应被夹成 1 秒。

## 未决项
- 验收剩余 6 项均由本机缺少 `STHeiti` 字体导致，其他验收项为 `2396 passed, 1 skipped`；这是简报列明的环境限制，未修改相关测试或 LaTeX 安全设置。保留 `DONE_WITH_CONCERNS`。

## 协调者验收
- `accept_lane.sh fr1-desktop`（原始环境）：141 个测试文件 2402 passed / 1 skipped / 0 failed（实现者报告的 6 项 STHeiti 字体失败只出现在其沙箱中）；守卫 147 passed；ruff、mypy、diff-check 通过。
- 阅读：`_has_running_worker` 只看计算任务，新增 `_has_running_update_worker` 与 `_has_running_task`；运行/工作区守卫用前者，退出确认用后者并经 `UpdateController.cancel_and_wait` 处理更新线程。
