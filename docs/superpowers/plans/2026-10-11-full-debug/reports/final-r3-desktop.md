# 终审修复第 3 轮 · desktop

状态：DONE（本轮四项均 FIXED；验收测试 0 failed）

工作区：`fr3-desktop`；分支：`fd/final-r3-desktop`；起点：`100b03e`。改动留在工作区，未 commit / push / 切分支 / stash / reset / clean / merge。

## 条目（根因 | RED 证据 | 修复 | GREEN 证据）

| 项目 | 根因 | RED 证据 | 修复 | GREEN 证据 |
|---|---|---|---|---|
| I1 诊断传递 | attach 无条件覆盖顶层 diagnostic_warnings，隐式 observed_linear 的重加权警告丢失。 | 新测试真实执行 FitRunner.fit 后调用 attach：已有 bilingual reweight warning，但返回空 tuple，包含关系断言失败。 | 将上游警告与当前诊断稳定去重合并并返回；在 diagnostics 内记录本函数生成的警告，重复 attach 时替换自身过期警告，保留旧调用者的 stale-warning 清理行为。 | 新端到端测试覆盖原警告、当前计算警告、去重、重复调用及当前警告清除；原 tests/test_fit_diagnostics.py 完全未改且通过。 |
| I2 文本规范化 | selectedText 与 toPlainText 的分隔符及 NBSP 语义不同。 | 真实编辑器插入 U+2028 后，预览含 U+2028 而计算文本为换行；插入 NBSP 后，预览含 NBSP 而计算文本为空格，两项字符串相等断言失败。 | 有界 QTextCursor 提取后将 U+2029/U+2028 规范化为换行、NBSP 为普通空格。 | QPlainTextEdit / QTextEdit 两类真实编辑器 × 两种字符，预览文本及方程行均与 toPlainText().splitlines() 一致。 |
| minor 3 截断与复制 | 单公式路径丢失截断信息；多方程仅有一个混合截断标记；工作台本地化覆盖提示；放大框复制已截断文本。 | 单行长公式没有字符截断标记；同时超行数/字符数时只有“前 20 个方程”而无字符提示，测试失败。补充清空预览 RED：旧截断属性和 tooltip 残留。 | 有界文本与方程序列携带字符/行数截断状态及延迟复制来源；单公式同样限长；inline 成功/回退与放大框分别显示准确的双语提示；工作台保留提示，清空时清除；复制时才调用编辑器全文读取。 | 覆盖单行超长、多行超长、单公式/多方程、中文/英文、按钮/点击 inline 的两种放大入口、成功渲染/回退，以及清空旧提示；同时确认预览不调用编辑器全文读取，点击 Copy 后才读取。 |
| minor 4 暂存标记 | marker.read_bytes 无长度限制；不存在的 marker 被外层异常分支记录 WARNING 堆栈。 | 超大 marker 触发“marker read despite size”；无 marker 的旧 0700 目录产生 WARNING，静默断言失败。 | lstat 先检查固定 marker 长度，不等即跳过；读取最多固定长度 + 1 字节以拒绝检查后增长的文件；marker lstat 的 FileNotFoundError 只记 DEBUG，其他异常仍 WARNING。 | 超大 marker 不允许 open/read；有效 marker 读取大小始终有界且可删除目录；无 marker 无 WARNING；PermissionError 仍 WARNING 且带异常信息。 |

RED 命令（代码修复前，修正夹具后的完整本轮新测试）：`QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 /Users/fanghao/miniconda3/bin/python -m pytest -q -p no:cacheprovider --timeout=600 -n 0 tests/test_fd_final_r3_desktop.py` → **7 failed**，失败分别对应上述四项。额外的清空旧截断状态用例在修复前单跑 → **1 failed**。

## 调用者核对

`rg -n 'attach_fit_diagnostics\(' --glob '*.py' --glob '!tests/**' .` 核对两个生产调用者：

- `shared/fitting_engine.py`：读取返回值并扩展 DirectFitOutput.warnings；原有无上游警告、重复刷新自身诊断的行为保留。
- `app_desktop/workers_core.py`：self_consistent 经 FitRunner 后扩展 warnings；新返回值包含隐式重加权警告，无需改动调用者。

## 改动文件

- `fitting/diagnostics.py`
- `app_desktop/formula_preview.py`
- `app_desktop/update_installer.py`
- `app_desktop/workbench_formula_panel.py`
- `tests/test_fd_final_r3_desktop.py`
- 本报告

未修改 `fitting/implicit_model.py`，未调整行数基线。既有测试最终未修改；无越界修改。helpers / root_solving 入口通过兼容的有界文本/方程序列携带元数据，保持源文件不变。

## 验证

统一环境：`PY=/Users/fanghao/miniconda3/bin/python`、`QT_QPA_PLATFORM=offscreen`、`PYTHONDONTWRITEBYTECODE=1`、`MPLCONFIGDIR=/private/tmp/datalab-fr3-desktop/mpl`。Qt 全部 `-n 0`，未安装依赖。

- `$PY -m pytest -q -p no:cacheprovider --timeout=600 -n 0 tests/test_fd_final_r3_desktop.py tests/test_fit_diagnostics.py tests/test_fd_final_r1_desktop.py tests/test_fd_final_r2_desktop.py tests/test_fd_final_r2_corefit.py tests/test_desktop_workbench_formula_panel.py tests/test_fd_l9_*.py` → **173 passed**。
- `ACCEPT_WORKERS=0 /Users/fanghao/Code/data_extrapolation_gui/DataLab-review/.worktrees/_fd-tools/accept_lane.sh fr3-desktop` → 自动选择 47 个测试文件；最终 **1187 passed, 1 warning，pytest rc=0**（319.83 s）；Ruff **All checks passed，rc=0**；mypy **Success: no issues found in 97 source files**。
- 验收脚本的唯一 pytest warning：`tests/test_workspace_io.py::test_workspace_rejects_duplicate_manifest` 构造重复 zip 条目引起 `Duplicate name: 'manifest.json'`。
- `git diff --check` → 通过。
- `$PY -m pytest -q -p no:cacheprovider --timeout=600 -n 0 tests/test_file_size_ratchet.py` → **3 passed**。
- 未修改 JS，不适用 node --check。

验收脚本的共享日志输出路径 `_fd-tools/out/accept-fr3-desktop.txt` 超出当前沙箱可写根，tee 报 `Operation not permitted`，另有 `/dev/fd/62: Operation not permitted`；脚本实际继续执行并从终端取得上述完整成功结果，没有修改验收脚本或其他 worktree。未遇到本轮已知 XeLaTeX / STHeiti 环境失败。

## 复核与遗留

只读复核发现的自身旧诊断警告残留、清空预览后旧截断提示残留，均已修复并由测试覆盖。诊断复核复验无新阻断项。

无无法复现项；无待定产品问题。

## 协调者验收
`accept_lane.sh fr3-desktop`（原始环境）：47 个测试文件 1187 passed / 0 failed；行数基线与第 2、3 轮 corefit/desktop 回归 36 passed（串行）；ruff、mypy 通过。`attach_fit_diagnostics` 的两个调用者（`app_desktop/workers_core.py:2708`、`shared/fitting_engine.py:122`）都受益于合并上游诊断。
