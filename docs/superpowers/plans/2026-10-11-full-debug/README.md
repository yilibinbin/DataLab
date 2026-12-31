# DataLab 全项目调试与缺陷修复 · 实施计划索引（2026-10-11）

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan lane-by-lane. Each lane worker reads `00-common.md` plus its own lane file only.

**Goal：** 修复 2026-07-29 全项目审阅确认的 47 个缺陷、基线失败测试与 SWARM 遗留缺陷，并补齐 Web 高级统计与 SSE/协作前端；每项都有 TDD 回归测试。

**Architecture：** 一个集成分支 `fix/full-debug-20261011`（基于 `main@506b9c3`）。Wave 1 的 10 个 lane 各自在独立 worktree/分支中并行实现，按文件所有权划分以减少冲突；协调者逐个审查（规格符合性 → 代码质量）并合并到集成分支。Wave 2（L8 功能补齐）在 Wave 1 合并后基于集成分支进行。

**Tech Stack：** Python 3.13、mpmath、PySide6、Flask/flask-socketio、pytest/pytest-qt、原生 JS（node 用于纯函数测试）。

## 用户决策

| 问题 | 决定 |
|---|---|
| 加权拟合参数误差口径 | 默认绝对 σ（不乘 χ²/dof），另提供“按 √χ²_red 缩放”选项 |
| Web 资源上限 | 精度 2000 位、MC 200,000 样本；环境变量 `DATALAB_WEB_MAX_DPS`、`DATALAB_WEB_MAX_MC_SAMPLES` 可调；核心硬上限 1,000,000 位 |
| 两项产品范围争议 | 按功能补齐（Wave 2 / L8） |

## Lane 一览（Wave 1）

| Lane | 规格文件 | 分支 | Worktree（`DataLab-review/.worktrees/` 下） |
|---|---|---|---|
| L1 发布/CLI/导出 | `L1-release-cli-export.md` | `fd/l1-release-cli` | `fd-l1` |
| L2 拟合统计语义 | `L2-fitting-statistics.md` | `fd/l2-fit-stats` | `fd-l2` |
| L3 数值核心 | `L3-numerical-core.md` | `fd/l3-numeric-core` | `fd-l3` |
| L4 并发与预算 | `L4-concurrency-budget.md` | `fd/l4-concurrency-budget` | `fd-l4` |
| L5a Web 主流程 | `L5a-web-flows.md` | `fd/l5a-web-flows` | `fd-l5a` |
| L5b Web 无障碍 | `L5b-web-a11y-layout.md` | `fd/l5b-web-a11y` | `fd-l5b` |
| L6a 桌面数据 | `L6a-desktop-data.md` | `fd/l6a-desktop-data` | `fd-l6a` |
| L6b 桌面运行 | `L6b-desktop-run-lifecycle.md` | `fd/l6b-desktop-run` | `fd-l6b` |
| L7a 渲染与编译加固 | `L7a-render-hardening.md` | `fd/l7a-render-hardening` | `fd-l7a` |
| L7b Web 可靠性与完整性 | `L7b-web-reliability.md` | `fd/l7b-web-reliability` | `fd-l7b` |
| L9 更新器 | `L9-desktop-updater.md` | `fd/l9-updater` | `fd-l9` |

## Wave 2（Wave 1 全部合并后，基于集成分支）

| Lane | 规格文件 | 内容 |
|---|---|---|
| L8a | `L8a-web-advanced-stats.md` | Web 五个高级统计工作流；共享表格解析/请求构建/规格常量 |
| L8b | `L8b-web-streaming-progress.md` | 五个计算页的流式进度与取消；双语错误显示修复 |
| L8c | `L8c-web-collaboration.md` | 协作开关、后端补齐、协作前端、文档 |

Wave 2 前协调者预备工作：在 `base.html` 加入 `<meta name="csrf-token">`（L8b、L8c 共用）。能力矩阵文档由协调者在最后统一撰写。

## 协调者集成任务（Wave 1 合并后）

1. 合并顺序：L3 → L4 → L2 → L7a → L7b → L1 → L9 → L6a → L6b → L5a → L5b（核心先、前端后），每次合并后跑该 lane 的相关测试。
2. 已知跨 lane 衔接：L5a 求根 MC 样本数接入 L4 的 Web 上限；模板中精度/样本数输入加服务器下发的 `max`；L5a 与 L5b 若各写了焦点陷阱工具函数则去重；L7b 在 `hp_fitter.py` 加的取消检查点与 L2 的协方差改动共存；L4 与 L7b 都改 `sse.py` 与部署文档。
3. 原 L7 因单个子代理任务过大而拆分为 L7a / L7b（规格改为以加固与可靠性为中心的表述）。
3. 全量 pytest、ruff、mypy、`tools/wheel_smoke.py`。
4. 统一撰写 `CHANGELOG.md`。

## 不纳入本次修复（仅记录）

性能项（有限差分梯度、重复系统误差拟合、bootstrap 过算、逐点 Jacobian、seed pickle、矩阵重复计算、gmpy2）、架构债（上帝构造函数、mixin 契约、busy-guard 死代码、sampling_parallel 死代码、单进程串行上限文档）、功能请求（鲁棒拟合、更多加速器、BIC 选模）、体验改进（Run 按钮位置、模态错误改内联、空态引导）。
