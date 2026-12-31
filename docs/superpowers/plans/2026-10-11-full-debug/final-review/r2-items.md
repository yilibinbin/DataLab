# 终审修复第 2 轮：本轮声称关闭的问题（复审 r1 提出）

| # | 来源 | 位置 | 问题 | 本轮修复 |
|---|---|---|---|---|
| R1 | Codex（B3 未关闭） | `app_web/static/js/stream-submit.js` | 收到 `queued` 后服务端 `error` 事件仍自动普通提交 → 重复计算 | `accepted` 后的 `error` 走 `interrupted()`（提示用户重新提交） |
| R2 | CodeRabbit | `app_web/static/js/collab-ui.js` | `pagehide` 拆除后 bfcache 恢复不再挂接协作监听器/观察器 | `pagehide{persisted}` 挂起、`pageshow{persisted}` 重新挂接并以保留草稿方式重新加入；文档替换仍彻底拆除 |
| R3 | CodeRabbit | `app_web/static/js/i18n.js` | 切换语言不更新 URL 的 `lang`，流式结果被切回旧语言 | 切换时 `history.replaceState` 更新 `lang` |
| R4 | CodeRabbit | `app_web/static/js/spreadsheet.js` | 模态打开时加载数据不显示超出表头的列 | 表头扩展到最宽数据行 |
| R5 | Codex（B21 部分） | `app_desktop/update_installer.py` | 无标记兼容分支可能删除用户自建的 `datalab-update-*` 目录 | 只回收带专用标记（前缀 + 32 位十六进制令牌）的目录 |
| R6 | CodeRabbit | 同上 | 惰性 `iterdir()` 的 `PermissionError`、非法 UTF-8 标记会阻止启动 | 枚举与读取都在异常保护内，按字节比较标记 |
| R7 | Codex（B21 部分） | 同上 | Windows 上 `getuid` 不存在 → 永不回收 | Windows 按标记回收；POSIX 仍校验 uid 与 0700 |
| R8 | Codex（B32 部分） | `app_desktop/formula_preview.py` | 超长单行仍在 GUI 线程完整处理 | 逐行处理前先截断预览源 |
| R9 | Codex | 同上 | 渲染成功且发生截断时无提示 | 成功分支也显示双语截断提示 |
| R10 | CodeRabbit | `app_desktop/update_controller.py` | 取消下载时先释放缓存锁再删除 `.part` | 先删除再释放 |
| R11 | CodeRabbit + Codex（B30 风险） | `fitting/implicit_model.py` | 斜率依赖参数时重加权不是输出空间最优（反例 a=4/21 vs 3/17） | **按证据驳回**：`main` 对同一反例给出相同的 4/21（`observed_linear` 原有估计方式）；改走通用路径会改变既有估计并使 D8 示例慢约 225 倍。本轮只加：每轮 `check_cancelled()`、达到迭代上限时写入双语诊断 |
| R12 | CodeRabbit（附反例） | `root_solving/residuals.py`、`solver.py` | 扫描候选接受与最终校验判据不一致（缩放后的伪极小值导致整个结果被拒） | 候选与最终校验共用逐候选的容差 |
| R13 | CodeRabbit（附反例） | `root_solving/solver.py` | 极小值黄金分割精化按 `sqrt(eps)*1` 提前停止，满足不了新判据 → 微小区间内的根丢失 | 终止条件按区间/端点量级与 `eps` |
| R14 | CodeRabbit | `app_web/logic/common.py` | 第 1 轮 `_parse_int` 防护使合法 19 位 Bootstrap 种子被拒 | 种子单独解析（纯数字文本） |
| R15 | CodeRabbit | `.github/workflows/update-manifest.yml` | `run:` 中内插 `${{ inputs.version }}` 可注入 | 经 `env:` 传入 |
| R16 | CodeRabbit | `shared/statistics_workflow_specs.py` | 默认次数绕过上限检查 | 有效次数（含默认）都检查；**协调者另修本轮引入的回归**：比较须在 `Decimal` 上完成后再 `int()`（否则 `1e1000000000` 再次展开） |
| R17 | CodeRabbit | `shared/extrapolation_engine.py` | 逐行双语警告重复（整条双语消息塞进中英两个参数） | 先 `_split_dual` 再分别填入 |
| R18 | 会话内替代审查 Important-1 | `app_web/logic/common.py` | 第 1 轮把 LaTeX 分组上限写成 6，界面与桌面为 12 | 常量 12，测试约束模板一致 |
| R19 | 会话内替代审查 Minor | 同上 | 显示位数 0（原义“默认值”）被拒；错误信息暴露表单字段名 | 位数字段允许 0；字段 → 中英文标签 |
| R20 | 会话内替代审查 Minor | `app_web/blueprints/page_execution.py` | 求根 MC 预检按方程数，核心按根数（方程组每个未知量一个根），超定方程组误拒 | 乘数改为未知量个数 |
| R21 | 会话内替代审查 Minor | `.github/workflows/update-manifest.yml` | Windows runner 上 `python3` 不可靠 | 加固定到提交的 `setup-python`，改用 `python` |
| R22 | 会话内替代审查 Minor | `stream-submit.js` | 重新提交用可被同名控件遮蔽的 `form.submit()` | `HTMLFormElement.prototype.submit.call(form)` |
| R23 | 用户决定 | `app_web/latex_security.py`（44124d1） | `RLIMIT_NPROC` 按整个用户计数，默认 2048 使 XeLaTeX 在繁忙机器上失败 | 默认不设，仅显式设置 `DATALAB_LATEX_MAX_PROC` 时启用 |
