# Desktop 终审修复第 2 轮报告
状态：DONE_WITH_CONCERNS

## 条目
| ID | 根因 | RED 证据 | 修复 | GREEN 证据 |
|---|---|---|---|---|
| 1 | 清理器允许无标记目录走旧版文件名兼容分支，可能递归删除用户自建目录；原固定标记也没有随机令牌。 | `test_cleanup_never_deletes_unmarked_same_prefix_installer_directory` 失败：`personal.is_dir()` 为 False；`test_stage_marker_contains_random_validated_token` 失败：标记令牌正则不匹配。 | 删除兼容分支；新暂存标记按字节写入固定魔数和 32 位随机十六进制令牌，清理时严格校验格式。 | 新增两项及现有暂存清理用例通过；新回归集 9 passed。 |
| 2 | 根目录迭代异常发生在循环体外，且 UTF-8 解码错误不属于 `OSError`，会从启动清理中逸出。 | 迭代器抛 `PermissionError` 的测试失败并外溢；长度匹配的非法字节标记测试失败并抛 `UnicodeDecodeError`。 | 把迭代与目录检查放入尽力清理边界，捕获 `OSError`、`UnicodeError`、`ValueError` 并记录日志；标记改按字节读取。 | 两类异常测试通过，损坏目录保留且清理函数不抛出。 |
| 3 | POSIX `getuid` 不存在时所有目录都被跳过，Windows 暂存安装包无法在后续启动回收。 | Windows 模拟用例失败：旧目录仍存在。 | Windows 在用户隔离的 `%TEMP%` 下以有效专用标记判断；POSIX 继续校验当前 UID 和目录 0700 权限。成功启动留下的有效标记目录可在超龄后回收。 | Windows 分支模拟、有效令牌和 POSIX 暂存回收测试通过。 |
| 4 | 公式行处理先对完整输入构造 `StringIO` 并逐行 strip；调用方也先获取完整 `toPlainText()`。 | 10 MB 输入测试观察到传入分行函数长度为 10,000,000；root 编辑器测试也观察到完整 10 MB 被读取。 | 分行前将源文本裁至总预览上限；增加编辑器前缀读取函数，用 `QTextCursor` 只选取上限附近文本，并用于公式弹窗、root 弹窗和工作台预览。 | 两个 10 MB 边界测试通过；结果行数、单行长度和截断状态受限。 |
| 5 | 截断状态在成功渲染分支没有展示；原提示只在渲染失败回退时附加。 | 成功渲染测试中 pixmap 非空但提示不存在；内联预览 tooltip 仍是默认文案。 | 成功渲染后，截断信息显示在内联预览 tooltip；未截断时恢复双语“点击放大”提示。 | 成功渲染且截断的 UI 测试通过，断言实际 pixmap 与截断提示均可见。 |
| 6（Minor） | `_download_cancelled` 先释放缓存锁，再删除共享名称的 `.part`，存在删除另一实例新文件的竞态窗口。 | 顺序记录测试失败：实测事件为 `['release', 'delete']`，期望 `['delete', 'release']`。 | 先删除 `.part` 并清空路径，再释放更新锁。 | 顺序测试通过，资源清理相关测试通过。 |

## 改动文件
- `app_desktop/update_installer.py`
- `app_desktop/update_controller.py`
- `app_desktop/formula_preview.py`
- `app_desktop/views/helpers.py`
- `app_desktop/views/root_solving.py`
- `app_desktop/workbench_formula_panel.py`
- `tests/test_fd_final_r2_desktop.py`
- `tests/test_fd_final_r1_desktop.py`
- `docs/superpowers/plans/2026-10-11-full-debug/reports/final-r2-desktop.md`

## 验收结果
- RED：新回归测试首轮 7 项失败、1 项通过；调整非法 UTF-8 测试为与旧标记长度相同后，单独运行得到目标 `UnicodeDecodeError`。新增 root 编辑器读取和成功渲染提示用例分别失败，均命中目标行为。
- GREEN：`QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 /Users/fanghao/miniconda3/bin/python -m pytest -q -p no:cacheprovider --timeout=600 -n 0 tests/test_fd_final_r2_desktop.py tests/test_fd_final_r1_desktop.py tests/test_fd_l9_*.py tests/test_update_*.py` → `173 passed`。
- lane 验收：`ACCEPT_WORKERS=0 /Users/fanghao/Code/data_extrapolation_gui/DataLab-review/.worktrees/_fd-tools/accept_lane.sh fr2-desktop` → 86 个测试文件，`1840 passed, 6 failed, 1 warning`；6 个失败均为 `tests/test_latex_option_matrix.py` 中文标题 XeLaTeX 用例。单项复现报 `fontspec Error: The font "STHeiti" cannot be found`，属于简报已知沙箱字体环境项。验收脚本汇总退出码为 0；pytest 阶段本身为失败状态。
- 静态检查：`/Users/fanghao/miniconda3/bin/python -m ruff check app_desktop/update_installer.py app_desktop/update_controller.py app_desktop/formula_preview.py app_desktop/views/helpers.py app_desktop/views/root_solving.py app_desktop/workbench_formula_panel.py tests/test_fd_final_r2_desktop.py` → 通过；lane 验收中的 Ruff → 通过。
- 验收脚本尝试写入 `_fd-tools/out/accept-fr2-desktop.txt` 和 `/dev/fd/62` 时被当前沙箱拒绝；pytest 实际运行并给出以上摘要。
- 未提交；改动保留在工作区。

## 已有测试改动
- `tests/test_fd_final_r1_desktop.py::test_cleanup_recovers_legacy_app_staging_directory` 改名为 `test_cleanup_preserves_unmarked_legacy_app_staging_directory`，并断言旧版无标记目录及安装包保留；理由是本轮已明确要求移除无标记兼容删除分支。

## 越界修改
- `app_desktop/views/helpers.py`、`app_desktop/workbench_formula_panel.py`、`app_desktop/views/root_solving.py`：调用方先前会完整读取编辑器文本；为满足公式预览上限的 GUI 线程约束，只将预览专用文本读取改为有界前缀。

## 风险与遗留
- 全 lane 验收的 6 个中文 LaTeX 用例仍受本机缺失 STHeiti 字体影响；没有改动相关测试或 LaTeX 安全设置。
- 验收脚本日志文件因沙箱写权限限制未能落盘，测试摘要来自命令会话输出。

## 协调者验收
`accept_lane.sh fr2-desktop`（原始环境）：86 个测试文件 1846 passed / 0 failed（实现者沙箱中的 6 项 STHeiti 字体失败在原始环境不出现）；ruff 通过。阅读：清理只删除带“固定前缀 + 32 位十六进制令牌”标记的目录，跳过符号链接，POSIX 校验 uid 与 0700，遍历与读取都在异常保护内。
