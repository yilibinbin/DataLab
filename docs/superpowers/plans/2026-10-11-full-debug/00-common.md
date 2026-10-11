# DataLab 全项目修复计划 · 公共规则（所有 lane 必读）

> **For agentic workers:** REQUIRED SUB-SKILLS: superpowers:test-driven-development、superpowers:systematic-debugging、superpowers:verification-before-completion。先读本文件，再读你自己的 lane 文件。不要读其他 lane 文件。

**总目标：** 修复 2026-07-29 全项目审阅确认的缺陷（报告：`docs/FULL_PROJECT_READ_ONLY_REVIEW_2026-07-29.md` 不在本仓库，相关证据已复制进各 lane 文件），每个缺陷都有先失败、后通过的回归测试。

**基线：** `main@506b9c3`。基线全量测试 3833 passed / 9 skipped / 1 failed（失败项归 L7）。

---

## 1. 项目速览

先完整阅读仓库根目录的 `CLAUDE.md`。要点：

- 一个 Python 核心，两个前端：PySide6 桌面端（`app_desktop/`）与 Flask Web 端（`app_web/`）。
- 分层只能向下依赖：计算包（`extrapolation_methods/`、`fitting/`、`root_solving/`、`statistics_utils.py`）→ `datalab_core/`（UI 无关服务层，**禁止**导入 Qt 或任何前端）→ 前端。`shared/` 是横切工具层。
- **精度纪律：** `mp.dps` 是进程全局状态。所有数值路径必须在 `with precision_guard(dps):` 内工作，禁止直接赋值 `mp.dps`。
- **唯一表达式引擎：** 公式一律走 `shared/expression_engine.py` 的白名单安全求值器，禁止写第二个解析器。
- **双语消息：** 面向用户的字符串用 `_dual_msg(zh, en)`，格式为 `"中文 / English"`（`shared/bilingual.py`）。新代码路径禁止返回单语字符串。
- **双端同步：** 用户可见的参数改动要改 `shared/ui_specs.py` / `shared/help_specs.json`，让两个前端同时生效。
- **`FitResult` 误差拆分：** `param_errors_stat`（统计）与 `param_errors_sys`（系统）必须保持分离。

## 2. 隔离规则（违反即失败）

1. 只在**你的 lane worktree** 里工作（路径见派发消息）。所有命令先 `cd` 到该路径。
2. 只提交到**你的 lane 分支**。禁止：`git push`、`git merge`、`git rebase`、`git checkout <其他分支>`、`git worktree ...`、修改 `main`。
3. 绝对不要访问或修改用户的主工作目录 `/Users/fanghao/Code/data_extrapolation_gui/DataLab-claude-dev`，也不要动其他 lane 的 worktree。
4. 不要向共享解释器 `pip install` 任何东西。缺依赖就在报告里说明。
5. 不要编辑 `CHANGELOG.md`（协调者最后统一写）。不要运行 `graphify`。

## 3. 环境

```bash
cd <你的 worktree>
export PY=/Users/fanghao/miniconda3/bin/python   # Python 3.13；含 PySide6、Flask、flask-socketio、emcee、pytest、pytest-xdist、ruff、mypy
# 缺：pint、nbformat、playwright、build（相关测试会 skip）
export QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1
$PY -m pytest -q -p no:cacheprovider tests/test_xxx.py::test_name     # 单个测试
```

- 必须从 worktree 根目录运行，导入才会走 worktree 源码（共享解释器里有一个指向已删除路径的旧 editable 安装，不影响从根目录运行）。
- Node：`/opt/homebrew/bin/node`（v26）。可用 `node --check file.js` 做语法检查；JS 纯函数可由 Python 测试通过 `subprocess` 调 node 执行（`shutil.which("node")` 为空时 `pytest.skip`）。禁止引入 npm 依赖。
- 没有浏览器自动化工具。DOM 行为用两种方式测：(a) Flask 测试客户端渲染 HTML，再用 `html.parser` 断言结构/属性；(b) 把逻辑抽成纯函数，用 node 执行。
- 全量测试单进程要 17 分钟，**你不需要跑全量**，协调者会在合并后跑。你要跑的是“相关测试”（见第 6 节）。
- **这台机器同时运行 10 个 lane（12 核 / 24 GB）。** pytest 并行最多 `-n 2`；不要启动常驻服务器或长时间后台进程；Web 测试一律用 Flask 测试客户端，不要监听端口。
- **路径纪律：** 你的会话默认工作目录可能是协调者的集成 worktree（`.worktrees/full-debug-20261011`），**不是**你的 lane worktree。读/写/编辑文件一律使用以你的 lane worktree 开头的**绝对路径**；shell 命令一律设置工作目录为你的 lane worktree（或 `cd` 进去）；git 命令用 `git -C <你的 worktree>`。绝不修改 `full-debug-20261011` 或其他 `fd-*` 目录下的文件。

## 4. 每个条目的工作流程（TDD + 系统化调试）

对 lane 文件里的每个条目，严格按顺序：

1. **复现（Phase 1 根因调查）：** 读相关代码，按条目给出的证据复现问题。条目里的行号来自 7 月的审阅，可能有偏差，以实际代码为准。
2. **如果无法复现：** 不要“修”。把该条目标为 `REJECTED`，在报告里给出反证（命令 + 输出）。
3. **RED：** 写最小的失败测试，运行它，确认它**因为该缺陷**而失败（不是拼写错误或导入错误）。记录失败信息摘要。
4. **GREEN：** 用最小改动修复根因（不是症状）。
5. **验证：** 新测试通过；该条目相关的已有测试全部通过。
6. **REFACTOR**（可选）：保持测试全绿。
7. **提交：** 一个条目一个（或几个）提交，测试与修复放在同一提交。

修复失败 3 次就停下来，在报告中说明尝试过什么（`BLOCKED`）。

## 5. 代码与测试规范

- **新测试文件命名：** `tests/test_fd_<lane小写>_<主题>.py`（例如 `tests/test_fd_l3_root_bounds.py`），避免与其他 lane 冲突。也可以在已有测试文件里追加测试。
- **修改已有测试：** 只允许修改“把缺陷当成正确行为来断言”的测试，每一处都要在报告“已有测试改动”一节列出文件::测试名和理由。禁止为了通过而削弱断言、删除测试、加 `skip`/`xfail`。
- **最小改动：** 不做与条目无关的重构、格式化或改名。匹配周边代码风格。注释密度与周边一致。
- **类型：** 修改了 `shared/`、`fitting/`、`extrapolation_methods/`、`datalab_latex/` 时必须让 mypy（strict 覆盖这四个包）通过。
- **文件所有权：** 只编辑你 lane 文件“文件所有权”一节列出的文件和你新建的测试/模块。确需越界时改动要尽量小，并在报告“越界修改”一节列出文件与理由（其他 lane 可能也在改同一文件，越界越少，合并越顺）。
- **提交信息：** 英文，沿用仓库风格：`fix(<area>): <summary> [<条目ID>]`，例如 `fix(root): enforce bounds on mpmath scalar roots [P1-1]`。功能用 `feat(...)`，测试/文档用 `test(...)`/`docs(...)`。

## 6. 完成前验证（verification-before-completion）

报告 DONE 之前必须实际运行并在报告里贴出结果摘要：

```bash
# 1) 你新增/修改的测试
$PY -m pytest -q -p no:cacheprovider tests/test_fd_<lane>_*.py
# 2) 相关测试：所有引用了你改动模块的测试文件
grep -lE "<模块名1>|<模块名2>" tests/*.py | xargs $PY -m pytest -q -p no:cacheprovider -n 2
#    （若 xdist 引起 Qt 问题，去掉 -n 2 串行跑）
# 3) 静态检查
$PY -m ruff check <你改动的 .py 文件>
$PY -m mypy shared fitting extrapolation_methods datalab_latex   # 仅当改了这四个包
node --check <你改动的 .js 文件>                                  # 仅当改了 JS
git status --short    # 必须干净（所有改动已提交）
```

## 7. 报告

把报告写入 `docs/superpowers/plans/2026-10-11-full-debug/reports/<lane小写>.md` 并提交，然后在最终回复中给出同样内容。用中文写。格式：

```markdown
# <Lane> 报告
状态：DONE | DONE_WITH_CONCERNS | BLOCKED | NEEDS_CONTEXT

## 条目
| ID | 结果 | 根因（1–2 句） | 修复摘要 | 新测试（文件::名称） | RED 失败摘要 |
|---|---|---|---|---|---|
结果取值：FIXED / REJECTED / PARTIAL / DEFERRED

## 提交
- <hash> <subject>

## 验证
- 命令 → 结果（passed/failed/skipped 数）

## 已有测试改动
- 文件::测试 — 理由

## 越界修改
- 文件 — 理由

## 风险与遗留
- ...
```

状态含义：DONE = 全部完成且验证通过；DONE_WITH_CONCERNS = 完成但有疑虑（写清楚）；BLOCKED = 无法完成（写清楚卡在哪）；NEEDS_CONTEXT = 缺信息（写清楚要什么）。
