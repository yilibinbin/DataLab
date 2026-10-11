# L4 · 精度并发隔离与资源预算

**目标：** 让 `precision_guard` 真正提供并发隔离；为核心与 Web 建立精度和 Monte Carlo 工作量上限，阻止匿名请求耗尽服务器。

**用户已决定的上限：** Web 默认精度上限 **2000** 位、Monte Carlo 样本上限 **200,000**，分别用环境变量 `DATALAB_WEB_MAX_DPS`、`DATALAB_WEB_MAX_MC_SAMPLES` 调整（环境变量值不得超过核心硬上限）。桌面与 CLI 使用核心硬上限：精度 `MAX_MPMATH_DPS = 1_000_000`。

## 文件所有权

- `shared/precision.py`
- `datalab_core/jobs.py`、`datalab_core/_payload.py`
- `datalab_core/uncertainty.py`（MC 参数校验部分）、`shared/error_propagation_engine.py`（**仅 Monte Carlo 部分**，约 500 行以后；前半符号表归 L3）
- `datalab_core/recipes.py`（精度与 MC 参数校验）
- 五个核心 handler 中 `precision_guard(...)` 调用处加 `clamp_max`：`datalab_core/{extrapolation,fitting,statistics,uncertainty,root_solving}.py`（只改 guard 调用行）
- `app_web/logic/common.py`；`app_web/logic/{extrapolation,error_propagation,statistics,fitting,root_solving}.py` 中**解析精度/样本数的那一两行**；`app_web/blueprints/pages.py`（或调用 `_run_*` 的视图函数，用于在加锁前校验）；`app_web/blueprints/sse.py` 中 `_parse_precision`（只改上限来源，SSE 截止时间归 L7）；`app_web/security.py`（仅当锁关系需要）
- `docs/web/deploy.md`、`docs/web/deploy.en.md`（记录新环境变量）
- GUI 线程审计后确需的 `app_desktop/` 最小改动（列入越界修改）
- 测试：`tests/test_fd_l4_*.py`、`tests/test_shared_precision.py`

---

## 条目

### L4-1 · P0-8 `precision_guard` 自身没有线程互斥（High / 严重度有争议）

- **证据：** `shared/precision.py` 约 40–94 行：进入时读 `previous`、直接写 `mp.dps`、退出时写回，全程无锁。barrier 控制的复现：A = 31、B = 77 交错时，A 在 guard 内看到 77；两个 guard 退出后初始 15 变成 31。Web 五个计算入口和 SSE 已经共用 `app_web/security.py` 的 `_mpmath_lock`（普通 `threading.Lock`），所以当前 Web 路径没有确认的竞态；问题在公共核心契约、桌面（GUI 线程 + QThread worker 并存）、嵌入调用者。
- **期望实现：**
  - 进程级 `threading.RLock`，覆盖 guard 的**完整生命周期**（进入 → 退出），包括 `dps is None` 与不可解析分支（这两个分支的函数体同样依赖稳定的精度）。可重入，以支持同线程嵌套 guard。
  - 不要把 `app_web.security._mpmath_lock` 改成同一把 RLock（现有测试在同线程持锁验证阻塞语义）。保持“Web 锁在外、精度锁在内”的固定加锁顺序，并确认没有任何代码在持有精度锁时再去获取 Web 锁。
  - 更新 docstring，如实描述并发语义。
- **必须完成的审计（写进报告，附 file:line）：**
  1. 生产代码中绕过 guard 修改精度的位置（`mp.dps =`、`mp.prec =`、`workdps`、`workprec`）。已知 `app_web/test_security.py` 是测试代码；生产代码初查为零，请复核。
  2. **死锁风险：** 持有 guard 的线程把会进入 guard 的任务交给其他线程并等待结果。已知 `shared/parallel_backend.py` 约 506 行有 `ThreadPoolExecutor`，确认其任务是否会进入 `precision_guard`；如会，改为串行或进程池，并加测试证明不会死锁（带超时）。同时检查 Qt `BlockingQueuedConnection`、worker 等待 GUI 线程的模式。
  3. **桌面 GUI 线程阻塞风险：** 列出 `app_desktop/` 中在 GUI 线程执行的 `precision_guard` 调用点。加锁后，如果某个 worker 正长时间持有精度锁，这些调用会卡住界面。对每个调用点给出：典型耗时、是否可能与 worker 并发、处理决定（无需处理 / 改为不依赖全局精度的写法 / 移出 GUI 线程）。界面卡顿与“静默算错”相比是可接受的代价，但要把真实存在的卡顿点处理掉或明确记录。
- **测试：** barrier 控制的双线程交错（31/77）不互相污染、退出后恢复初始精度；同线程嵌套 guard 正常；函数体抛异常后锁被释放（另一线程可立即进入）；`dps=None` 分支也持锁；并行后端在外层 guard 内运行不死锁（带超时）。

### L4-2 · P0-7 Web/核心没有精度与 Monte Carlo 工作量上限（High）

- **证据：**
  - `app_web/logic/common.py` 约 64–80 行 `_parse_int` 只做整数解析；HTML 的 `max` 可绕过。精度解析发生在被 `@mpmath_synchronized` 装饰的 `_run_*` 函数**内部**（例如 `app_web/logic/extrapolation.py:160–163`），也就是已经持锁之后。
  - `datalab_core/jobs.py` 约 19–39 行 `JobOptions` 只校验整数类型；多数核心 handler 用裸 `precision_guard(precision)`，没有 `clamp_max`。
  - Monte Carlo：`datalab_core/uncertainty.py` 约 1035–1066 行、`shared/error_propagation_engine.py` 约 513–580 行只检查下限并 `range(sample_count)`；零 σ 分支直接分配 `[nominal_value] * sample_count`。`datalab_core/recipes.py` 约 1360–1366 行同样无上限。`app_web/templates/error.html` 的 `max="200000"` 只在客户端。
- **期望：**
  - **核心：** `JobOptions.precision_digits > MAX_MPMATH_DPS` 以双语 `ValueError` 拒绝（下限保持现有夹取行为，先看测试再定）；五个 handler 的 guard 加 `clamp_max=MAX_MPMATH_DPS`（纵深防御）。MC 样本数设核心硬上限（建议 `MAX_MC_SAMPLES = 1_000_000`，常量放在合适的共享位置），以及工作量上限 `行数 × 样本数 × 变量数`（选择一个合理的核心默认值，写清依据）；超限双语拒绝。零 σ 分支不得按样本数分配列表（O(1) 内存得到同样的统计结果）。Recipe 加载/应用时同样校验。
  - **Web：** 在 `app_web/logic/common.py` 提供统一的上限配置（读取 `DATALAB_WEB_MAX_DPS` 默认 2000、`DATALAB_WEB_MAX_MC_SAMPLES` 默认 200000，以及一个 Web 级 MC 工作量上限 `DATALAB_WEB_MAX_MC_WORK`，默认值自定并写明依据；环境变量非法或超过核心上限时回退/夹取并记日志）与解析函数。**越界请求必须在获取 mpmath 锁之前被拒绝**，返回双语错误（与现有表单错误的展示方式一致，HTTP 状态与现有错误路径一致）。五个页面与 SSE 统一使用该上限（SSE 现有上限 1000，改为同一配置来源，取两者中更严格者或统一为 Web 上限——选一个并说明）。
  - 文档：在 `docs/web/deploy.md` 与 `deploy.en.md` 记录三个环境变量、默认值、含义。
- **测试：**
  - 核心：`precision_digits = MAX+1` 被拒绝；MC `MAX+1` 被拒绝；工作量超限被拒绝；零 σ + 最大样本数时用 `tracemalloc` 断言峰值内存很小。
  - Web：五个表单提交 `2001` 精度 → 双语错误；`error_mc_samples = 200001` → 双语错误；环境变量调高/调低后生效；**另一线程持有 `_mpmath_lock` 时，越界请求仍能立即返回错误**（证明校验在加锁之前，用超时断言）。
  - Recipe：超限参数被拒绝。

---

## 注意

- 不要在模板里加 `max` 属性（协调者在集成阶段统一处理，避免与其他 lane 的模板改动冲突）。
- 尽量把五个 Web logic 模块的改动限制在解析行的“一行替换”，校验逻辑集中在 `common.py` 与视图调用处。

## 完成定义

2 个条目均有结论；审计表完整；第 6 节验证全部执行（包括 mypy）；报告已提交。
