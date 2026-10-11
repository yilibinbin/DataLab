# L9 · 桌面更新器生命周期与加固

**目标：** 更新下载可取消、有停滞与总时限、退出时正确清理；更新锁能识别死进程；检查更新不阻塞界面；缩小验证与启动之间的 TOCTOU 窗口；最终校验不在 GUI 线程；下载 URL 限定为 HTTPS 与可信主机。保留已有的有效控制（Ed25519 清单签名、名称/大小/SHA-256 绑定、超读拒绝、`.part` 暂存后校验再原子替换）。

## 文件所有权

- `app_desktop/update_controller.py`、`app_desktop/update_download_worker.py`、`app_desktop/update_progress_dialog.py`、`app_desktop/update_dialogs.py`、`app_desktop/update_installer.py`
- `shared/update_payload.py`、`shared/update_checker.py`
- `app_desktop/window_extrapolation_mixin.py` 中**仅**退出清理与运行中 worker 登记（约 112–119、763–782 行；L6b 在改该文件其他部分）
- 测试：`tests/test_fd_l9_*.py`

---

## 条目

### L9-1 · P1-17 / UPDATE-DOWNLOAD-001 下载无法取消、无停滞/总时限，退出时不清理线程（High）

- **证据：** `update_controller.py` 约 279–304 行、`update_download_worker.py` 约 32–42 行、`update_progress_dialog.py` 约 18、29–37 行：下载循环没有取消、停滞超时或总时限；模态进度框没有退出途径；更新的 `QThread`（`UpdateController._download_thread`）不在 `_has_running_worker` 与 `aboutToQuit` 的清理范围内（`window_extrapolation_mixin.py` 约 112–119、763–782 行）。
- **期望：** 进度框提供“取消”；下载循环协作式取消；停滞超时（N 秒无新字节，默认如 30 秒）与总时限（默认如 30 分钟），可配置；取消/失败时删除 `.part`；下载线程纳入运行中 worker 登记；窗口关闭/应用退出时请求取消并有限时等待线程结束，不出现 “QThread destroyed while running”。
- **测试：** 假的慢速流：取消后很快停止且 `.part` 被删除；停滞 → 双语错误；超过总时限 → 双语错误；下载中关闭窗口 → 线程被停止并等待结束。

### L9-2 · UPDATE-LOCK-001 异常退出后 `.update.lock` 最长阻止更新 6 小时（Medium）

- **证据：** `shared/update_payload.py` 约 399、416–418、445–449 行只按 mtime 判断，已写入 PID 却不检查进程是否存活。
- **期望：** 锁内容记录 PID（及主机名/进程启动时间等足以避免 PID 复用误判的信息）；PID 不存活（POSIX 用 `os.kill(pid, 0)`；Windows 用 `ctypes` 调 `OpenProcess`/`GetExitCodeProcess`，不新增依赖）或超过更短的过期时间时视为陈旧；同主机才做 PID 判断。
- **测试：** 死 PID 的锁可被接管；当前进程 PID 的锁视为占用；过期 mtime 的锁可被接管；损坏的锁文件按陈旧处理。

### L9-3 · UPDATE-CHECK-001 手动/自动检查更新在 Qt 主线程同步联网（Medium）

- **证据：** `update_controller.py` 约 130–176 行 release 与 manifest 请求同步运行在 GUI 线程。默认自动检查关闭（`update_preferences.py` 约 43–51 行），因此影响手动检查和用户开启自动更新的情况。
- **期望：** 检查与解析移到 worker 线程，带总时限；界面显示“正在检查”状态；结果经信号回到 GUI 线程；默认关闭自动检查时启动不联网（保持）。
- **测试：** 假的慢速网络：检查期间 GUI 定时器仍触发；超时 → 双语错误；默认设置下启动不发起网络请求。

### L9-4 · UPDATE-TOCTOU-001 校验与启动安装器之间可被同用户替换（Medium）

- **证据：** `update_installer.py` 约 23–33、64–67 行：在用户可写缓存中的路径，hash/size 校验后再按路径 `Popen` / `open`。
- **期望（缓解，诚实记录残余风险）：** 校验通过后把安装包复制到 `tempfile.mkdtemp()` 创建的私有目录（权限 0700），复制过程中边读边算 hash；启动前对暂存文件再做一次 hash/size 校验；macOS 上对 `.pkg` 在可用时用 `pkgutil --check-signature`、对 `.dmg`/`.app` 用 `spctl`/`codesign` 验证，验证失败时拒绝启动（提供开发构建的显式豁免开关，默认关闭）。在报告中说明：同用户攻击者理论上仍可在最后一次校验与系统打开文件之间替换，此修复只缩小窗口。
- **测试：** 在“校验后、启动前”的钩子里篡改暂存文件 → 拒绝启动；正常文件 → 调用启动函数（mock `Popen`/`open`）。

### L9-5 · UPDATE-VERIFY-UI 最终校验在 GUI 线程对最大 750 MB 文件全量 hash（Low）

- **证据：** `update_controller.py` 约 306–322 行 → `update_installer.py` 约 23–33、64 行。
- **期望：** 保留第二次校验，但移到 worker，界面显示“正在验证 / Verifying…”。
- **测试：** 校验函数在非 GUI 线程执行（记录线程身份断言）。

### L9-6 · UPDATE-URL-001 下载 URL 未限定协议与主机（Low）

- **证据：** `shared/update_payload.py` 约 151–155、310 行：GitHub API 返回的 `browser_download_url` 可跟随到非 HTTPS 或非 GitHub 主机。manifest 的 hash 阻止内容替换，但仍有降级、IP 泄露与流量浪费。
- **期望：** 只允许 `https`；主机白名单（`github.com`、`objects.githubusercontent.com`、`release-assets.githubusercontent.com` 等，先查代码与 workflow 确认实际使用的主机）；每一跳重定向都检查（自定义 redirect handler）。
- **测试：** http URL 被拒绝；非白名单主机被拒绝；重定向到 http 或非白名单主机被拒绝；合法 URL 通过。

---

## 完成定义

6 个条目均有结论；第 6 节验证全部执行（含 mypy，因为改了 `shared/`）；报告已提交。
