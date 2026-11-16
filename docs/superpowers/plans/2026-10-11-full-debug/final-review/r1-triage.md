# 终审 r1 分诊（HEAD 84066d6，base main）

判定：B = 阻断（经核实的回归 / 结果错误 / 安全或发布缺陷，进入修复轮 1）；M = 记入台账（Minor、设计取舍或既有且真实输入无影响）；X = 驳回（与源码不符）。

## 已核实的阻断项
| # | 来源 | 位置 | 问题 | 证据 |
|---|---|---|---|---|
| B1 | agy B2-1 | `app_web/static/js/stream-submit.js:127` | `document.open/write` 不换全局对象，`ui_specs.js` 顶层 `let` 重复声明 → 脚本不执行，流式提交后外推方法面板失效 | Chromium 实测：`SyntaxError: Identifier 'uiSpecs' has already been declared`，标记变量跨写入保留 |
| B2 | agy B2-2 | 同上 + `collab-ui.js` | 替换文档不触发 `pagehide`，协作连接/计时器跨页面残留 | 由 B1 的同一全局对象语义推出 |
| B3 | codex B2 P2 | `stream-submit.js:140` | 流已被服务器接受后出错仍自动普通提交 → 重复计算 | 源码：`queued` 之后的任何异常都 `fallback()` |
| B4 | CodeRabbit blueprints | `app_web/blueprints/sse.py:460,476` | 持有全局计算锁与 `precision_guard` 时 `yield`（取消分支与 `except` 分支），慢客户端阻塞所有计算；main 无此问题（L7b 引入） | 对比 `git show main:app_web/blueprints/sse.py` 412–460 |
| B5 | CodeRabbit blueprints（minor） | `sse.py:425` | 等锁循环不检查断连/取消 | 源码 |
| B6 | agy B1-1 | `app_web/logic/extrapolation.py:232`、`app_web/logic/fitting.py:1104–1132` | LaTeX/表格格式化在 `_precision_guard` 外（进程 dps=15）→ 高精度值截断、不确定度丢失 | 端到端：精度 80 加权拟合 LaTeX 为 `b0 & 1.000000000000`，无不确定度 |
| B7 | agy B1-3 | `app_web/blueprints/page_execution.py:71`、`app_web/logic/root_solving.py:121` | 求根 MC 样本数不在锁前校验（只在核心内 ≤50000），每样本一次求根，长时间占锁 | 源码 |
| B8 | codex A P2 + agy A-1 | `cli/main.py:66–91` | CLI 用 float 相等反推文本：`1,000e-400`（分号分隔）读成 `1000e-400`（×1000）；`ParseResult.decimal_rows` 已给出正确文本 | 实测 `_read_xy_csv` → `['1000e-400', '2.5']`；`decimal_rows` → `1.000e-400` |
| B9 | codex A P2 + agy B1-7 | `fitting/hp_fitter.py:715`、`fitting/runner.py:561` | 把 `dof<=0` 钳成 1 传入，绕过 `covariance_scale_factor` 的 NaN；同一问题线性路径报未定义、自定义/SciPy 路径报误差 0 | 源码对比 `fitting/auto_models.py` 与 `shared/fitting_uncertainty.py:32` |
| B10 | agy A-2 | `fitting/hp_fitter.py:497–502, 795–797, 864–869`、`fitting/model_selector.py:248,280`、`fitting/model_comparison.py:165` | `except Exception` 吞 `CoreJobCancelled` → 取消报为失败或带 NaN 系统误差的“成功”结果 | 源码；`auto_models.py:465,472` 有正确写法 |
| B11 | codex A P1 + agy A-5 | `datalab_core/fitting.py:156` 附近 | `mcmc_seed` 无范围校验（负数、>2^32−1），MCMC 失败被吞为仅 LSQ + 警告 | 源码 |
| B12 | codex A P2 | `datalab_core/statistics_table_input.py:81` | 重复表头时按名选列有歧义（`list.index` 取第一个，时间序列 dict 取最后一个） | 源码 |
| B13 | agy C-1 | `app_desktop/window_extrapolation_mixin.py::_has_running_worker` | 更新检查/下载线程计入“任务运行中” → 期间无法计算、无法保存/打开工作区（L9 引入） | 源码：`run_calculation`、`_start_calculation_if_idle`、`_workspace_guard_running` 调用点 |
| B14 | agy B1-9、B3-4、C-3 | `app_desktop/update_controller.py:286–293` | 启动自动检查（manual=False）也弹模态进度框，超时弹警告且不 `mark_checked` | 源码；main 无进度框 |
| B15 | agy B3-1 | `build_windows_data_gui.ps1:448–481` | `-Release` 时 Inno 安装包在签名前打包，内含未签名 `dist\DataLab\DataLab.exe` | 源码 |
| B16 | agy B3-2 | `build_mac_data_gui.sh:460` | `set -e` 下公证前 `spctl --assess --type execute` 未公证的 .app → 发布构建必然失败 | 源码 |
| B17 | agy B1-2、B3-3 | `shared/update_payload.py` 下载 | 1 s 轮询超时同时作用于建连/TLS/响应头 → 慢网络下载失败 | 待实现者以测试复现 |
| B18 | agy B3-6 | `.github/workflows/ci.yml` wheel-smoke、`tools/wheel_smoke.py` | 先 `pip install -e` 再用 `system_site_packages` venv：wheel 缺的包被可编辑安装补上，冒烟假通过；`--no-build-isolation` 依赖的构建工具未安装 | 源码；冒烟只断言能导入，不断言来源 |
| B19 | agy B2-5 | `app_web/static/style.css:945` | 协作对话框用未定义的 `--panel`（回退深色背景），浅色主题下文字不可读 | grep：无 `--panel` 定义 |
| B20 | agy B2-3 + codex B2 P1 | `app_web/templates/stats.html:62–104` | 新下拉框选项“中文 / English”混排，标准模式下拉框丢失原有逐项 `data-i18n`；提示文字不随工作流隐藏 | 源码与 main 对比 |

## 记入台账（M）
- codex A P2 `shared/precision.py:126`：等精度锁期间不可取消（Web 由 `mpmath_synchronized` 拿锁后立即检查，桌面单任务）——设计限制。
- codex A P2 `shared/parallel_backend.py:345`：kill 后仍存活才释放预算——L4 有意取舍（防永久泄漏）。
- agy A-3/A-4：低精度（<16 位）噪声位、直接调用核心 API 缺 `clamp_max`——不经服务层时才出现。
- agy A-6/A-7：约束 AST 黑名单、单位符号表 `_2` 去重——Low。
- agy B1-6：`/api/formula-preview?language=python` 拒绝小写函数——前端不发送 python；与单解析器决定一致。
- CodeRabbit blueprints minor：同一连接以两个名字加入同一会话，离开只移除一个（断连时清理）。
- 其余 Low（B1-4/5/8、B2-4/6–13、B3-5/7–13、C-2/4–7、codex B2 P1 协作提示/方法名/minCols）：见各腿输出，修复轮后逐条处理或记录。

## 驳回（X）
- CodeRabbit `api.py:232`：`formula_help.py:61` 已有公开 `substitute_help_placeholders`。
- CodeRabbit `page_execution.py:97`：`base.html:87` 渲染 `page_messages`。
- CodeRabbit `sse.py:453`：`fitting/auto_models.py` 逐点循环有 `check_cancelled()`，`test_real_sse_deadline_interrupts_point_loop` 证明中途打断。

## 补充阻断项（后续核实）
| # | 来源 | 位置 | 问题 | 证据 |
|---|---|---|---|---|
| B21 | codex B1/B3、agy B1-4/C-4、CR | `app_desktop/update_installer.py:43,94` | 暂存安装包（≤750 MB）启动成功或失败后都不清理 | 源码 |
| B22 | codex B3 P3 | `build_mac_data_gui.sh:44` | `security find-identity -p installer` 不是受支持策略（rc=2）→ 发布模式开头即退出 | 本机实测 `security help find-identity` 与 rc |
| B23 | CR shared（同型） | `app_web/logic/common.py::_parse_int` | `int(Decimal('1e1000000000'))` 在锁前展开巨大整数 → CPU/内存耗尽（main 已有，仍属 Web 输入边界 DoS） | 实测 `int(Decimal('1e1000000'))` 60 s 未完成 |
| B24 | CR shared | `shared/statistics_workflow_specs.py:83` | 同上，Bootstrap 次数先 `int()` 后比较上限 | 同上 |
| B25 | CR app_web/logic | 各页 `latex_precision`/`result_digits`/`stats_digits`/`root_display_digits` 等 | 无上限；零值单元格按位数补零，10^9 位约 1 GB | 源码：`validate_web_form_limits` 不检查这些字段 |
| B26 | CR extrapolation_methods | `extrapolation_methods/power_law.py:18`、`shared/extrapolation_engine.py:275` | L3 新的 `PowerLawDomainError`（ValueError）不在逐行跳过的捕获列表 → 一行出错整批中止 | 源码 |
| B27 | CR datalab_core | `datalab_core/extrapolation.py:114` | 嵌套 `power_law_config.precision` 不受核心 1 000 000 位上限约束 | 待实现者测试复现 |
| B28 | CR root_solving | `root_solving/bounds.py:67` | 越界容差 `eps·1024·max(1, abs(bound))`：精度 16 时 `[0,1e-20]` 接受 `-1e-15`（L3 新文件） | 源码与数值推算 |
| B29 | CR datalab_core | `datalab_core/statistics_compute.py:224` | 权重悬殊时 `W − W2/W` 灾难性抵消 → 样本方差退化为总体方差，标签仍为样本（L3 让小 σ 走正权重路径） | 待实现者测试复现 |
| B30 | CR fitting | `fitting/implicit_model.py:775` | 观测隐式残差 `a*x − u/2` 直接用目标 σ；绝对 σ 下参数方差偏 4 倍（等价显式模型 `u=2ax` 为 1/56，现为 1/14） | 待实现者以显式模型为参照复现 |
| B31 | codex C P1 | `app_desktop/update_controller.py:475` | 用户主动取消下载被报为“更新失败” | 源码 |
| B32 | codex C P2 | `app_desktop/formula_preview.py:184` | 多方程预览在 GUI 线程逐行渲染、无行数上限 | 源码 |
| B33 | CR .github | `.github/workflows/update-manifest.yml:64` | 生成清单的作业重新下载安装包，未绑定已验签的文件（本分支新增的验签作业） | 源码 |
| B34 | CR tools | `tools/wheel_smoke.py:59` | 同版本非可编辑安装存在时 pip 跳过本地 wheel | pip 行为；并入 B18 |

## 补充台账（M）
- codex C P1 `panels.py:1765`、CR minor：内容不变的重复粘贴也标脏（并入桌面任务，低成本）。
- CR `root_solving/solver.py:478`：病态缩放方程（`1e-100*(x²−2)`）Anderson 路径接受非根——交实现者对照 main；仅当本分支使其变坏才修。
- CR `datalab_latex/latex_tables_error_propagation.py:219`：非有限不确定度时有限值指数写成 siunitx 方括号（并入核心任务，低成本）。
- CR notebook_export 往返位数、Decimal/NumPy 输入；cli Unicode 规范化碰撞；wheel_smoke Windows 路径（并入 B18）；update-manifest 未锁定 `cryptography`（main 已有）；签名门禁未核对预期发布者（需用户提供 Team ID/指纹）。

## 补充驳回（X）
- CR `datalab_latex/formula_render_service.py:13`：三个名字在 `shared/formula_latex_export.py:31,68,284` 均有定义。
- CR `update_controller.py:377/475`（解析/下载器不接受 timeout/cancel_check）：`shared/update_payload.py:407–414,506–511` 均接受。
- CR `update_controller.py:667`：`UpdateCacheLock._is_stale` 判断持有者进程已退出即接管。
- CR `shared/parsing.py:490`：`app_desktop/panels.py:1750–1757` 已用 `decimal_rows`。
- CR 按目录审查的接口类“缺定义”报告（`ui_specs.power_law_default_x_values`、`DirectFitInput`、`run_mcmc(seed)`、`FitRunner`、`tableToCsv` 导出、`fit_scale_errors` 未接线、求根表单常数/MC 未转发、`collab.js` 需发送 state_ack、桌面导入缺模块等）：定义均存在，全量 5203 测试通过；系 `--dir` 只见本目录造成。
