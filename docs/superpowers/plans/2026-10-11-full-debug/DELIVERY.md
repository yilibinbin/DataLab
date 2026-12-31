# DataLab 全项目调试与功能补齐 · 交付报告

- 分支：`fix/full-debug-20261011`（worktree `DataLab-review/.worktrees/full-debug-20261011`），基于本地 `main@506b9c3`（较 `origin/main@4aa10ea99c` 多 5 个未推送的文档/WSGI 提交；`main` 未改动，待开 PR 走云端审查与 CI）。
- 规模（相对本地 `main@506b9c3`）：345 个文件，+35 740 / −2 891 行；其中产品代码 143 个文件（+9 688 / −2 706），测试 135 个文件（+21 145 / −98）；232+ 个非合并提交、45 个合并提交（不含本交付报告收尾提交）。
- 每一项修复都有 TDD 回归测试；过程记录见 `review-ledger.md`，各 lane 报告见 `reports/`，终审分诊见 `final-review/` 与 `_fd-tools/final/rr*/`。

## 一、验证结果

| 检查 | 基线（main） | 交付版本（远端 `ssh cinbao-mac`，PySide6 6.12.1 / Python 3.13.18） |
|---|---|---|
| 全量 pytest（`-n 4 --timeout=300 --timeout-method=thread`，无 TeX） | 3833 passed / 1 failed | **5596 passed / 124 skipped / 0 failed**（`981ea83`，187.51 s；`28a08b4` 仅补 2 处 `str(...)` 类型收窄） |
| ruff（全仓 `0.17.8`） | — | 通过（`28a08b4`） |
| mypy（`shared fitting extrapolation_methods datalab_latex`，`2.5.0`，97 个文件） | — | 通过（`28a08b4`） |
| `uv lock --check` | — | 通过（84 包，`28a08b4`） |
| wheel 隔离安装冒烟（离线缓存 venv、9 包、8 必选成员、6/6 Web 路由 + `/docs/`、CLI `datalab batch`、桌面导入） | — | 通过（`822fb2e`） |
| 文件行数棘轮（`tests/test_file_size_ratchet.py`） | — | 通过（`residuals.py` 790/800、`solver.py` 1115/1116） |
| 多根扫描差分模糊测试（1000 个解析根多项式，`seed=20261218`） | `missed=1173, extra=353, inaccurate=323, errors=263` | **`missed=563, extra=8, inaccurate=35, errors=28`**（`r10.jsonl`，相对 `r9` 改善 36 例，**G1=0、G2=0**） |

> 注：本轮及 r8–r10 所有测试、静态检查、探针、模糊测试与 wheel 冒烟均按用户要求在远端 `ssh cinbao-mac` 执行，未在本地跑测试。`124 skipped` 系远端无 TeX / Poppler / Ghostscript 环境的 E2E 跳过；GitHub Actions CI 将另行在 Python 3.11 / 3.12 / 3.13 矩阵运行。

## 二、完成的内容

1. **Wave 1（10 个 lane）**：修复 2026-07-29 审阅确认的缺陷、基线失败测试和 SWARM 遗留缺陷，范围包括数值核心、拟合统计、并发与资源预算、Web 主流程与无障碍、桌面数据与运行生命周期、渲染与编译加固、Web 可靠性、发布与 CLI、自动更新器。
2. **Wave 2（功能补齐）**：
   - Web 高级统计：Bootstrap 置信区间、协方差/相关矩阵、分组统计、假设检验、滚动/EWMA 时间序列。与桌面共用同一套请求构建与表格解析，并以冻结的旧桌面实现为参照校验。
   - Web 流式进度与取消：五个计算页显示阶段与已用时间，可取消；关闭页面即停止计算并释放计算锁；不支持时回退为普通提交。
   - Web 实时协作：默认关闭（`DATALAB_ENABLE_COLLAB=1` 开启），服务器版本号保证各客户端收敛。
   - 能力矩阵文档：桌面 / Web / CLI 对照，中英文。
3. **终审与 10 轮加固（r1–r10 + rr10 确定性收口）**：
   - 两个外部审查席位（Codex、Antigravity）分 5 个领域审查，加 CodeRabbit 按目录审查，分诊出 34 个阻断项。
   - 第 8 轮额外修复远端 PySide6 6.12.1 下 `app_desktop/formula_preview.py:600` 的 `TypeError` 兼容性与 `tests/conftest.py` 延迟删除 teardown 顺序（`_flush_deferred_qt_deletes` 依赖 `_isolate_qt_user_state` 并做 3 轮有界清理）。
   - 第 9–10 轮围绕 `root_solving/residuals.py` 与 `root_solving/solver.py` 完成第一性原理加固：斜率舍入下限容差（始终传入实际容差并在超限时回退二分）、逐侧独立阶跃/单侧 3 尺度极点分类与升精度（`precision_guard` `+24` 位）微二分、机会式跨零探测、`BracketDiscontinuityError` 与已确认精确零点保留、连续间断诊断按类聚合、`_remaining_sign_change` 独立左右限幅与 `max_steps=64` 预算、float64 正规区间与回调下溢拦截、逐候选及空候选回退后端归因。

完整的用户可见变化见 `CHANGELOG.md` 的 `[Unreleased]`。

## 三、会改变结果或行为的变更（请留意）

- 加权拟合默认按**绝对 σ**（不再乘 χ²/dof），另有“按 √χ²_red 缩放参数误差”选项；已知 σ 时 AIC/BIC 用 χ² 形式。
- 求根严格执行上下界；区间内无根时报告“未收敛”。
- 多根扫描（`scan_multiple`）：
  - 精度 20–35 位时的简单根恢复到请求精度。
  - 同一个根的多个候选只保留一个：两个确定根只在绝对聚类容差内合并，不经极小值间接合并；涉及局部极小值的候选按精化区间宽度与开区间内点重叠判断。
  - 变号括号采用斜率舍入下限容差；主路径 `brentq`/`anderson` 超容差或非跨号/疑间断时回退二分；偶重根旁仍保留剩余变号子区间；遇极点/间断时以 `BracketDiscontinuityError` 转为双语警告并保留已确认的精确零点（无候选根时仍报错，多区间同错按类聚合）；升精度复核两端同号时撤销低精度舍入伪变号括号。
  - float64 次正规探针与回调下溢统一回退 mpmath，后端按最终返回候选归因（全回退/全精确采样且触发 mpmath 极点时报告 `mpmath`）。
  - 默认 16 位精度下二重、三重根不再被报两次（`main` 上会）；很小的区间（宽度小于 `1e-5`）上的二重根也能找到。
- 观测隐式线性拟合在自由度为 0 时，未加权或按 √χ²_red 缩放的参数误差为 NaN 并附协方差警告（与显式拟合一致；绝对 σ 不受影响）。
- 误差传递中归一化后重名的数据列/常数被拒绝（不再静默覆盖）。
- Web 精度与 Monte Carlo 有上限（默认 2000 位 / 200 000 样本 / 工作量 2×10⁷），超限在占用计算锁前拒绝；页面未填精度时默认 16 位（幂律、加速方法与拟合为 80 位）。
- Web 五个页面显示具体的双语输入错误；内部错误只显示通用提示并记日志。
- 幂律外推的定义域错误改为逐行跳过并给出警告（原先整批中止）。
- LaTeX 编译的每用户进程数上限（`DATALAB_LATEX_MAX_PROC`）改为默认不设；CPU、内存、文件大小限制与禁用 shell escape 不变。
- `.datalab` 工作区与报告包必须精确列出包含的归档成员。

## 四、终审中按证据驳回或记入台账、需要你知悉的事项

1. **观测隐式模型的加权快路径**（R11）：对“残差斜率依赖参数”的隐式模型（例如 `u = a*u + x`），快路径在残差空间求解，结果不等于等价显式模型在输出空间的加权最优（反例 `a=4/21` vs `3/17`）。`main` 上结果完全相同，属原有设计，不是本次引入。改走通用输出空间路径会使 D8 量子亏损示例的加权拟合从 1 秒以内变为约 225 秒，因此未采纳。
2. **MCMC 精修失败降级**：MCMC 运行异常时返回最小二乘结果并附警告（原有设计）；种子范围已校验。
3. **发布签名门禁**未核对预期的发布者身份（Team ID / 证书指纹），需要你提供身份配置后才能加；`update-manifest.yml` 安装未锁定版本的 `cryptography`（`main` 已存在）。
4. **只能静态验证的项**：Windows 构建脚本、macOS 签名/公证流程（远端无对应环境与证书）；GitHub Actions CI 将在 PR 上实际执行。
5. **审查席位与工具记录**：
   - Antigravity 在第 1、2 轮复审时额度不足（429），经你同意由会话内审查子代理代替；第 3 轮起额度恢复并完成后续全部复审。
   - Codex 席位自第 3 轮起按你决定改用 `gpt-6.3-astra`，自第 8 轮起按你要求使用 `--effort persistent` 模式。
   - `rr10` 中 CodeRabbit CLI 连续 2 次遭遇服务端 `TRPCWebSocketClosedError` 中断；未静默豁免，转由 PR 上的 GitHub 云端 CodeRabbit / Greptile / Codex 审查兜底。
6. **`rr10` 已知残余白盒对抗项（经你确认不扩新启发式，仅记录）**：`CX-P3-1`（`B=2^45` 三段阶跃反向变号）、`CX-P3-3`（根距端点 `10^-30` 的 `1e-400*Tanh(1e17*(x-1-1e-30))`）、`CX-P3-4`（`f(0)` 优先与 `rr9` `CX3` 取舍相反）、`CX-P3-5`（`anderson` 偶重根早停候选未转交极小值）、`CX-P3-6`（`p=300` 精准卡在自适应步长间隙的 `2^-495`）、`CX-P2-1`（一侧探针除零中断另一侧）、`CX-P2-2`（`B=2^55` 精准命中 `lo_limit` 提前返回）、`CX-P1-2`（内部暂存重复间断字符串）。`CX-P2-3`（`1e-400/x`）与 `AGY-P2-2` 在 `cinbao-mac` 实测已正常快拒。

## 五、复审状态（r1–r10）

| 轮次 | 范围 | 三路结果与处置 |
|---|---|---|
| r1–r3 | `e628846..e01a7c5`（全仓分域 + 3 轮修复） | 修复 34 阻断项中的绝大部分；r3 发现 6 阻断项（T1–T3、C1–C3）及 6 同批项；Antigravity r3 恢复并完成整体复审 |
| r4 | `9866c88..59483e8`（T1–T3、C1–C3 等） | 关闭 T1–T6 等；发现 X1–X3（极小值位置不确定半径缺失）→ r5 |
| r5 | `0c4fe85..b91dc2e`（位置不确定半径与警告） | 关闭 X3–X8、A1–A2；发现 Y1/Y4（极小值锚点间接合并、区间外回退点半径）→ r6 |
| r6 | `cbb9284..9f6dafa`（两阶段去重与区间相交） | 关闭 Y1/Y4/Y6/Y7；发现 Z1–Z3（开区间取证、小尺度 SciPy `xatol`）→ r7 |
| r7 | `0649159..2d70dee`（开区间 + `xatol` 缩放 + `conftest` 延迟删除） | 关闭 Z1/Z2/Z4/Z5/Z7；发现 W1–W8（`brentq` 缩放、偶重根、极点、预算、下溢、`qt` 隔离测试）→ r8 |
| r8 | `aa0733a..620cfcd`（W1–W10 + PySide6 6.12 + `qt` 顺序） | 关闭 W1/W5/W8/W9/W10/P612/M25/D1；Codex 切换 `gpt-6.3-astra persistent`；发现 F1–F10 → r9 |
| r9 | `e80b619..d6006e6`（F1–F10 第一性原理重构） | 发现 R9-1–R9-11（非对称阶跃、粗宽度与边缘极点、探针异常、`anderson` 早停、次正规下溢、诊断聚合、后端归因）→ r10 |
| r10 | `fca6bc8..42664c7`（R9-1–R9-11） | Antigravity **11/11 全部关闭**；Codex `persistent` 提出白盒对抗边界项与 4 项轻量确定小问题；CodeRabbit CLI 2× WebSocket 中断。经你确认以 `981ea83` + `28a08b4` 收口 4 项确定小问题并推进 PR 与云端审查 |

## 六、后续操作

- 推送 `fix/full-debug-20261011` 至 `origin`（不推送 `main`），开启非草稿 PR 对 `main`。
- 触发并等待 **Greptile / CodeRabbit / Codex** 云端审查（至少 1 家完成）与 GitHub Actions CI 全绿后，向你汇报结果并等待合并确认（未经你明确确认不合并 PR）。
