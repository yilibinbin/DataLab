# L8b 报告
状态：DONE_WITH_CONCERNS（L8b 全部实现与验收通过；默认主机 TeX 环境限制未修改，验收使用下述临时配置）

## 条目
| ID | 结果 | 根因（1–2 句） | 修复摘要 | 新测试（文件::名称） | RED 失败摘要 |
|---|---|---|---|---|---|
| CORE-CANCEL | FIXED | `SessionService.submit` 覆盖外层取消 token，外层取消失效。 | 捕获进入时的 token，服务检查器与外层取消任一为真即取消，保留 reset 和 error_category。 | `tests/test_fd_l8b_core.py::test_session_composes_checkers_and_restores_outer_token`、`test_outer_cancellation_changes_during_handler` | 正确测试夹具下 2 failed / 3 passed：应 CANCELLED 却 SUCCEEDED。 |
| WEB-PROGRESS / ARCH-WEB-001 | FIXED | 五页没有流式 POST 使用者，也没有锁后与输出阶段报告。 | 新增独立 `stream` 蓝图与 ContextVar 阶段回调；请求线程提取上传、校验预算，后台线程计算，请求上下文渲染；10 秒保活，断开设置取消 Event。 | `tests/test_fd_l8b_stream.py::test_stream_real_page_matches_post`、`test_budget_rejected_before_starting_thread`、`test_disconnect_interrupts_running_compute_and_releases_lock`；`tests/test_fd_l8b_stages.py` | stream 首轮 20 failed（404）；阶段首轮 7 failed（无阶段、未检查取消）。高级输出阶段 RED 1 failed（仅 computing）。 |
| WEB-SHARED-PAGES | FIXED | 原路由混合请求输入、计算和渲染，不能在线程边界复用。 | 共享 prepare/compute/render；保留五页上下文与 L8a 五个高级统计工作流；完整 HTML 与普通 POST 一致。 | `tests/test_fd_l8b_stream.py::test_advanced_workflows_stream_preserves_post`、`test_stream_worker_does_not_inherit_flask_globals_and_renderer_does` | 新路由 RED 覆盖；集成发现旧 flash 在流式响应后重复，独立 RED 1 failed，提前消费 session flash 后通过。 |
| WEB-ERROR-DISPLAY | FIXED | 四页吞掉双语输入原因；原始异常被双语外壳包装后可能被误判为用户错误。 | 推广共用判定、500 字符限制、模板转义及 data-dual-text；仅拼接安全双语内层错误，普通 ValueError 只显示输入上下文，其他类型原样上抛；误差传递尊重核心 error_category。 | `tests/test_fd_l8b_errors.py::test_shared_error_boundary`；`tests/test_fd_l8b_errors_wrappers.py` | 展示 RED 10 failed / 21 passed；包装 RED 27 failed / 13 passed（泄露/类型改变/双语混杂）。 |
| WEB-STREAM-UI | FIXED | 原前端只显示忙碌按钮，无阶段、计时、取消或流式失败回退。 | 新增最小 SSE 解析器与流控制器；multipart/CSRF、阶段计时、Abort、整页替换、普通 POST 回退；保留重复提交防护及 bfcache，提交前同步电子表格待序列化数据。 | `tests/test_fd_l8b_frontend.py`、`tests/fd_l8b_frontend.cjs` | 首轮 17 failed（属性/实现缺失）；语言参数与电子表格快照追加 RED 2 failed；审查发现正常 pageshow 误取消，补回归修复。 |

## 提交
按用户指示未 commit、push、切分支、stash、reset 或 clean。以下为留待协调者验收的任务文件组：
- 核心取消：`datalab_core/session.py`、`tests/test_fd_l8b_core.py`。
- 阶段：`app_web/progress.py`、`app_web/security.py`、五个 `app_web/logic/` 计算模块、`statistics_advanced.py`、`tests/test_fd_l8b_stages.py`。
- 页面与流：`app_web/blueprints/pages.py`、新增 `page_execution.py` 与 `stream.py`、`app_web/server.py`、`tests/test_app_web_route_inventory.py`、`tests/test_fd_l8b_stream.py`。
- 错误边界：`app_web/logic/common.py`、`fitting.py`、`root_solving.py`、`error_propagation.py`、`tests/test_fd_l8b_errors.py`、`tests/test_fd_l8b_errors_wrappers.py`。
- 前端：`app_web/static/js/{form-submit,stream-submit,i18n}.js`、`app_web/static/style.css`、`app_web/templates/{base,index,error,fit,stats,roots}.html`、`tests/test_fd_l8b_frontend.py`、`tests/fd_l8b_frontend.cjs`。
- 报告：本文件。临时规划和日志在 `/private/tmp/datalab-l8b-work/`，不纳入 Git。

## 验证
所有 pytest 使用 `/Users/fanghao/miniconda3/bin/python`，`QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1`，`-p no:cacheprovider --timeout=300`；Web 仅测试客户端，无监听端口，无安装依赖。
- 核心与既有取消测试 → 18 passed。
- 阶段、核心、精度并发 → 56 passed。
- stream + L8a Web + L4 Web + 路由清单 → 74 passed。
- 错误展示 + L8a review3 → 58 passed。
- 既有 Web/统计/可访问性/文件大小相关集 → 147 passed。
- 错误包装新增 → 70 passed；相关既有测试 → 115 passed。
- 服务端 flash 修复后 stream/errors/a11y → 98 passed。
- i18n 闭包 + 阶段 + stream → 58 passed。
- Python 独立审查（包装、展示、文件大小）→ 104 passed；重点 Ruff 通过。
- 最终新增测试 `tests/test_fd_l8b_*.py` → **169 passed in 8.73s**。
- `mypy shared fitting extrapolation_methods datalab_latex` → **Success: no issues found in 97 source files**（仅 unused section 配置提示）。
- `node --check`：`form-submit.js`、`stream-submit.js`、`i18n.js`、`tests/fd_l8b_frontend.cjs` → 全部 exit 0。
- 修改的全部 Python `ruff check` → All checks passed；`git diff --check` → exit 0。
- 前端 pageshow 审查修复 RED 1 failed / 2 passed，GREEN 前端/a11y/theme **73 passed**。
- 首轮指定脚本 `PYTEST_ADDOPTS='--timeout=300' accept_lane.sh l8b`（248 文件、`-n 2`）→ **3963 passed / 3 skipped / 7 failed，611.26s，pytest rc=1**。脚本自身最终 exit 0 不代表 pytest 成功。
- 失败为 `tests/test_latex_compile_e2e.py::test_statistics_latex_options_compile_with_all_discovered_local_engines`（XeLaTeX 无法写 `document.pdf`）及 `tests/test_latex_option_matrix.py::test_gui_generated_latex_options_compile[中文标题-{0,3,4}-{False,True}-root_solving]` 六项（`fontspec: STHeiti cannot be found`）。独立串行复跑 → **7 failed / 6 passed / 84 deselected，10.22s**；不是偶发负载通过的情况。
- 已有 TeX 诊断：`latex_doctor.py --json` → `existing-usable / ready=true`，pdflatex smoke 通过；TeX Live 2026/Homebrew，bin `/opt/homebrew/bin`，TEXMFROOT `/opt/homebrew/Cellar/texlive/20260301_1/share`。未发现 Tectonic/biber；本次不需要，未安装。
- `kpsewhich` 验证现有 Fandol 字体；根据已安装 ctexopts.cfg 示例，仅在 `/private/tmp/datalab-l8b-work/tex-config/ctexopts.cfg` 指定 `fontset=fandol`。进程软上限实测 4000，硬上限 6000；仅对测试进程设 `DATALAB_LATEX_MAX_PROC=4000`，保留全部其他编译限制。用 `TEXINPUTS='/private/tmp/datalab-l8b-work/tex-config:'` 加载临时字体配置。
- 相同失败项/相邻用例加上述两个环境变量串行复跑 → **13 passed / 84 deselected，47.54s**。未改系统字体、用户 TeX 配置或测试断言。
- 最终完整指定验收（不加 `-k` 或排除项）：
  `QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1 PYTEST_ADDOPTS='--timeout=300' DATALAB_LATEX_MAX_PROC=4000 TEXINPUTS='/private/tmp/datalab-l8b-work/tex-config:' /private/var/folders/p6/mbyd_p7d1md2wcqhq2g07tw00000gn/T/opencode/datalab-debug/accept_lane.sh l8b`
  → **3972 passed / 3 skipped / 0 failed / 4 warnings，638.18s，pytest rc=0**；248 文件，最多两个 worker；脚本 Ruff rc=0，三个产品 JS 检查通过。
- 独立审查：服务端旧 flash 重复展示与 JS 首次 pageshow 误取消两项均已复现、修复并复审关闭；Python 错误边界、JS 最终审查无未解决发现。JS 复审独立跑 21 passed。
- 首轮验收与末轮相差两个测试，来自审查后新增的首次 pageshow 和普通 POST bfcache 回归。末轮涵盖最终代码和全部新增 169 项。
- 最后 `git diff --check` → exit 0；分支仍为 `fd/l8b-web-streaming`，修改未提交。

## 已有测试改动
- `tests/test_app_web_route_inventory.py::test_plain_flask_app_route_inventory_matches_phase0_baseline`：按规格登记 `POST /api/run/<page>`；其他断言保留。
- 未削弱或删除已有测试，无新增 skip/xfail。i18n 扫描器保持原样，实际缺输入消息目录继续留在 pages.py，由共享流程引用。

## 越界修改
- `app_web/logic/common.py`：原规格所有权未列，但本次用户简报明确要求清理上传异常泄露，新增安全上下文 helper 及修改两处上传处理。
- `app_web/logic/statistics_advanced.py`：为合并后的 L8a 高级统计增加 latex/pdf/plots 阶段边界，仅导入与阶段报告六行；没有改计算/预算逻辑。
- `fitting.py`、`root_solving.py`、`error_propagation.py`：原规格只允许阶段调用；本次用户明确要求错误包装修复，额外最小调整误差传递失败消息分类，防止 RuntimeError 核心载荷变成可显示 ValueError。
- 新模块和测试属于本 lane 允许新增范围；统计模板只修改 form 标签。

## 风险与遗留
- 取消是协作式：通过已有核心检查点与阶段边界中断；已在执行和排队后获取锁两种场景验证。尚在执行的单次外部 PDF 编译/绘图调用需返回后才到下一检查点。
- 无浏览器自动化依赖；前端使用 Node DOM harness 运行实际脚本，服务端使用 Flask 测试客户端。生产代理的断连感知仍依赖 WSGI 关闭响应迭代器及保活写入。
- 既有 SSE `/api/fit/stream`、`/api/auto-fit/stream` 协议未修改；shared/cancellation.py 未修改，无反向分层依赖。
- 无文件大小基线上调；fitting.py 当前 1168 行，上限 1183。
- 原始主机 TeX 配置存在两项环境限制：ctex macold 依赖缺失 STHeiti、子进程默认 2048 进程上限导致 XeLaTeX 无法写 PDF。本 lane 不改系统或其他 lane 产品代码；最终验收使用上述明确记录的进程局部配置，不能宣称原始环境已修复。
- 验收脚本内部 tee `/dev/fd/62` 被沙箱拒绝，测试继续运行；第二轮外层 stdout/stderr 保存于 `/private/tmp/datalab-l8b-work/accept-final.txt`，单独复跑日志为 `latex-rerun.txt`、`latex-isolated-rerun.txt`。
- Context7 检索 ctex 文档时返回月配额耗尽，转而查阅本机已安装 ctex 源码与配置示例；没有下载或安装工具。

## 审查修复第 1 轮（协调者完成）

| 项目 | 根因 | RED 证据 | 修复 | GREEN 证据 |
|---|---|---|---|---|
| Important：计算线程以 `CoreJobCancelled` 或非 `Exception` 的 `BaseException` 结束时，流只发保活、永不终止 | `stream.py::compute` 对 `CoreJobCancelled` 直接 `pass`，`BaseException` 不进 `except Exception`，都不向队列放完成事件 | `tests/test_fd_l8b_review1.py`：两种退出各读 200 帧仍只有 `: keep-alive` | 所有退出路径在 `finally` 中放入完成事件（结果或异常）；异常由 `render_page` 记日志并显示通用键 | 两项 passed，页面不含哨兵 |
| Minor：上传读取 `OSError` 退化为通用错误 | `common.py` 上传提取只捕获 `ValueError`（原先包装任意异常） | 服务端 `FileStorage.read` 抛 `OSError`：普通与流式都只显示通用键 | 单独捕获 `OSError`：记录警告日志，显示含文件名的双语“上传文件无法读取”，不含内层文本 | 两项 passed |
| Minor：比较候选结构错误为纯英文，被归为通用键 | `fitting.py::_parse_comparison_candidates` 四处 `ValueError` 无双语外壳 | `{}`、`[1]`、`[]`、空值 × 普通/流式共 8 项失败 | 改为 `_dual_msg` 双语消息 | 8 项 passed |
