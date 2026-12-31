# Web 后端终审修复第 1 轮报告
状态：DONE_WITH_CONCERNS

## 条目
| ID | 结果 | 根因 | RED 证据 | 修复 | GREEN 证据 |
|---|---|---|---|---|---|
| 1 | FIXED | SSE 拟合生成器在持锁的 `try` 中 yield 错误事件，消费者暂停时 `finally` 尚未释放锁。 | 新增锁可用性测试；首次定向测试批次在错误 yield 场景显示失败（`F`）。 | 错误事件延迟至精度 guard 退出、锁释放后发出。 | `test_single_fit_error_yield_happens_after_global_lock_release` 通过；验收集通过。 |
| 2 | FIXED | 锁轮询只检查 deadline；断连后仍持续等待，获得锁后也未再次取消检查。 | 回归覆盖等待期间及拿锁后的断连检查；实现前未单独捕获完整 traceback，见风险。 | 每轮轮询检查取消状态，取得锁后、预处理前再次检查。 | 两个断连回归通过；L7b/L8b 与 SSE 回归通过。 |
| 3 | FIXED | 拟合 LaTeX 重新解析参数时处于默认 mpmath 精度；外推 LaTeX 也在 guard 外生成。 | `/fit` 精度 80、σ=1e-20 的原始复现由协调者提供；本 lane 的最终断言覆盖完整值与 `(9)` 不确定度，未在首次实现前独立运行该断言。 | 拟合 CSV/诊断/LaTeX 进入请求精度 guard；外推 LaTeX 与表格格式化进入 guard。绘图与 PDF 编译留在 guard 外。 | 高精度加权拟合端到端用例与外推请求精度 guard 用例通过。 |
| 4 | FIXED | 根求解页面只校验精度；MC 样本数与样本数×方程数未在锁前检查，核心每次最多允许 50,000 次求根工作。 | 初始页面用例因缺 CSRF 得到 400，不计为有效 RED。独立复核后新增巨大指数样本类型测试，RED 输出 `ValueError`、期望 `ComputeBudgetError`。 | 根页复用 `validate_web_form_limits`，先以 Decimal 与 50,000 上限比较，并在启用 MC 时检查样本数×方程数工作量。 | 普通 POST、SSE 超样本、多方程工作量和巨大指数类型回归通过。 |
| 5 | FIXED | `_parse_int` 回退路径把巨大有限 Decimal 直接转换为 Python 整数。 | 首轮巨大指数调用未能在测试窗口内结束；协调者已有 `int(Decimal('1e1000000'))` 长时间卡住的复现。 | 解析前检查十进制位数/`Decimal.adjusted()`；超过 `10^18` 的整数拒绝构造。 | `1e1000000000`、`-1e999999999` 和带下划线的边界值通过带硬超时子进程测试；精度入口兼容测试通过。 |
| 6 | FIXED | Bootstrap 先执行 `int(parsed)`，上限比较发生在整数构造之后。 | 新增巨大 Decimal 上限测试；首次定向批次包含该用例并出现失败，但批次后续被巨大整数调用拖住，未取得完整 traceback。 | 先用 Decimal 与最小值、最大值及调用方上限比较，报错显示紧凑 Decimal 文本，再转换为整数。 | `1e1000000000` 错误文本回归通过；L8a/L8b 相关测试通过。 |
| 7 | FIXED | 页面位数与 LaTeX 分组字段没有资源上限，零值格式化可能按用户输入补大量零。 | 首轮页面回归对无上限输入断言失败；后续改用直接检查 `PreparedPage.error` 和普通/SSE flash，排除显示层文案差异。 | 公共锁前校验将位数限制到 Web 精度上限、分组大小限制到 0–6；所有页面共用。 | 各页面所有指定位数字段和分组字段均覆盖普通 POST 与 SSE；相关回归通过。 |
| 8 | FIXED | 同一 socket 可在同一会话以多个名字加入；leave 只撤销一个名字，导致 registry 和连接成员状态不一致。 | 新增同连接双名字 leave 回归；实现前未单独运行并保存 RED 收据。 | 在 `_sid_lock` 持有期间按固定锁顺序撤销该连接在会话中的所有名字；每个名字广播 `left`。辅助逻辑移入新模块，蓝图仍为 870 行。 | Socket.IO 双名字 leave 用例及 L7b/L8c 协作测试通过。 |
| 9 | FIXED | 高级统计绘图异常被捕获后静默返回空列表，调用方无法诊断也没有警告。 | 新增绘图异常日志/双语 warning 回归；首轮 mock 在数据校验阶段抛错，修正 mock 后验证目标绘图边界；未保存有效的实现前 RED。 | 捕获绘图异常时写异常日志，并把双语提示加入结果 warnings。 | 绘图失败日志和 warnings 回归通过；高级统计测试通过。 |

## 改动文件
- `app_web/blueprints/sse.py`
- `app_web/blueprints/page_execution.py`
- `app_web/blueprints/collaborate.py`
- `app_web/blueprints/collab_membership.py`（为遵守 870 行冻结线新增）
- `app_web/logic/common.py`
- `app_web/logic/extrapolation.py`
- `app_web/logic/fitting.py`
- `app_web/logic/statistics_advanced.py`
- `shared/statistics_workflow_specs.py`
- `tests/test_fd_final_r1_webback.py`
- `docs/superpowers/plans/2026-10-11-full-debug/reports/final-r1-webback.md`

## 验收
- 新增 lane 回归：28 passed。
- 指定既有回归集与 lane 回归（含复核后样本类型修复）：708 passed，0 failed，2 warnings。
- `accept_lane.sh fr1-webback`：复核后最后一项样本类型修复前为 2,398 passed，3 skipped，0 failed；脚本 Ruff 成功，mypy 97 个文件成功。该修复后的完整指定回归集另有 708 passed 收据。
- 直接 Ruff 检查全部改动 Python 文件：通过。
- `python -m mypy shared fitting extrapolation_methods datalab_latex`：通过。
- `git diff --check`：通过。
- `app_web/blueprints/collaborate.py`：870 行，未提高基线。

## RED/GREEN 流程差异
- 锁释放、巨大整数与 Bootstrap 的首轮测试先于对应生产修复运行，首轮输出出现失败；Bootstrap 批次未收集到完整 traceback。根样本巨大指数的错误类型修复也有明确 RED/GREEN 收据。
- 取消检查、精度输出、根页预算、所有格式字段、协作多名字 leave、绘图 warning 的部分回归未在每个生产改动之前单独保存有效 RED 收据。测试文件先行创建覆盖了其中多数行为，但首次运行受巨大整数挂起、缺少 CSRF 和错误断言干扰。最终 GREEN 已按上列命令复验。

## 验收日志提示
- 验收脚本的 `/dev/fd` 与 `tee` 共享输出路径被 sandbox 拒绝，无法保存 `_fd-tools/out/accept-fr1-webback.txt`。脚本仍运行完 pytest、Ruff、mypy 并输出了成功结果。

## 未提交
- 按要求未 commit、push、切换分支或清理工作区；改动留给协调者验收。

## 协调者补做的 RED 证据（基线 e628846）
在 e628846 的临时 worktree 中运行本轮新增的 `tests/test_fd_final_r1_webback.py`：
- 锁内 yield：`the paused error consumer must not retain the global precision lock`；等锁不检查断开：超时（>20 s）；拿锁后再检查：失败。
- `_parse_int` 巨大指数三项失败；Bootstrap 巨大次数在基线上卡死（C 层大整数展开，信号也无法打断），单独跳过。
- 位数上限 14 项：均未在计算前得到 `ComputeBudgetError`。
- 拟合 LaTeX 精度：`[15] == [80]` 失败；外推 LaTeX 精度失败。
- 求根 MC：`over-budget root request started a worker`（基线只在核心内报 2–50000）。
- 协作 leave：`['alice'] == []`（同一连接第二个名字残留）。
- 高级统计绘图失败：因 `_render_advanced_plots` 新增 `warnings` 参数而失败（接口相关，证据较弱；行为断言为“记录日志并给出双语警告”）。
共 24 项失败、1 项卡死；当前代码 28 项全过。协调者验收：162 个测试文件 2400 passed / 3 skipped / 0 failed；守卫 148 passed；ruff、mypy、diff-check 通过。
