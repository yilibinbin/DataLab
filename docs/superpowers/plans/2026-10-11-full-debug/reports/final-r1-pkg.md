# 终审修复第 1 轮：pkg

## 修复项

| 项目 | 根因 | RED 证据 | 修复 | GREEN 证据 |
|---|---|---|---|---|
| Windows onedir 签名 | Inno Setup 在签名之前读取 `dist\\DataLab`，其中主程序未签名 | `tests/test_fd_final_r1_pkg.py::test_windows_onedir_is_signed_before_inno_setup` 基线失败：ISCC 前没有 onedir 签名门禁 | `-Release` 在 ISCC 前签名并验证 onedir 主程序及 onefile；ISCC 后保留安装器签名门禁 | 新回归通过；PowerShell 仅做静态顺序验证，本机未执行 Windows 构建/签名 |
| macOS 公证前评估 | 未公证 app 先执行 `spctl --assess --type execute`，发布必拒 | `test_macos_release_verifies_before_notary_and_uses_supported_identity_policy` 基线失败 | 公证前只保留 `codesign --verify --deep --strict`；公证、staple 后再评估 app execute，并保留 pkg install 评估 | 新回归通过；macOS 签名、公证未执行 |
| macOS installer identity | `security find-identity -p installer` 不是本机支持的策略 | 同上测试基线失败 | 改用 `-p basic`，并匹配 `Developer ID Installer:` 与配置身份 | 新回归通过；仅静态验证 |
| wheel 冒烟隔离 | editable 安装、system site packages 和固定 `bin/` 路径会掩盖 wheel 缺包或不兼容平台 | `test_wheel_smoke_isolated_and_checks_import_locations` 基线失败 | venv 禁用 system site packages；按 `sysconfig` 验证所有顶层包来自 venv purelib；wheel 使用 `--force-reinstall --no-deps`；检查包成员；按平台选择 `bin`/`Scripts`；临时 venv 安装 pyproject 声明的 core/desktop/web 依赖 | 新回归通过；`python tools/wheel_smoke.py` 完成 wheel 构建、隔离安装、包路径、Web、CLI batch 和桌面导入冒烟 |
| CI wheel 作业 | 先留 editable 项目，且未显式准备 build backend | `test_ci_wheel_job_does_not_leave_editable_project_installed` 基线失败 | 安装 `setuptools`/`wheel`，安装依赖后卸载 `datalab`，再运行 wheel 冒烟 | 新回归通过；YAML 解析通过 |
| 更新清单哈希绑定 | 验签作业和 generate 作业分别下载同名 release 文件，未证明生成所用文件就是已验签文件 | `test_manifest_generation_binds_downloads_to_verified_hashes` 基线失败 | 验签矩阵作业记录并上传 SHA-256 artifact；generate 下载 artifact 并用 `sha256sum -c` 校验重新下载的文件 | 新回归通过；YAML 解析通过；GitHub Actions 未在本机执行 |

## 改动文件

- `build_mac_data_gui.sh`
- `build_windows_data_gui.ps1`
- `.github/workflows/ci.yml`
- `.github/workflows/update-manifest.yml`
- `tools/wheel_smoke.py`
- `tests/test_fd_final_r1_pkg.py`

## 验收

- `tests/test_fd_final_r1_pkg.py`、既有 `tests/test_fd_l1_wheel_packaging.py`、`tests/test_fd_l1_release_packaging.py`、`tests/test_release_test_matrix.py`：26 passed。
- `accept_lane.sh fr1-pkg`：pytest 5 passed，ruff 通过；脚本尝试写 `/dev/fd` 和验收输出文件时受沙箱权限限制，但不影响检查结果。
- `bash -n build_mac_data_gui.sh`：通过。
- 两个 workflow 使用 PyYAML 解析：通过。
- `ruff check tools/wheel_smoke.py tests/test_fd_final_r1_pkg.py`：通过。
- Windows 构建、Inno、Authenticode、macOS codesign/notary 和 GitHub Actions：本机无法执行，已做静态结构验证。

## 记录但未修改

- `.github/workflows/update-manifest.yml` 仍安装未锁定版本的 `cryptography`，且在注入私钥的环境运行；按任务要求保留并记录。
- 签名门禁仍未核对预期发布者 Team ID/证书指纹；需要用户提供身份配置后再收紧。

## 协调者验收修正
- `build_mac_data_gui.sh`：实现把 `.app` 的 `spctl --assess --type execute` 移到公证之后，但被公证并装订的是 pkg，`.app` 本身没有公证票据，该评估仍会失败 → 删除，保留 pkg 的 `spctl --assess --type install`。
- `update-manifest.yml` 哈希交接：原实现在验签作业里用 `sha256sum` 记录 `$RUNNER_TEMP/<文件>` 的绝对路径，生成作业在 `dist/` 下载后 `sha256sum -c` 会找不到该路径而每次失败；macOS 运行器也不保证有 `sha256sum`。改为用 Python `hashlib` 记录“哈希 + 裸文件名”，生成作业在 `dist/` 内校验。本机模拟：一致时 OK，替换文件后失败（rc=1）。新增静态测试 `test_manifest_hash_handoff_is_path_independent_and_portable`。
- 协调者复验：`accept_lane.sh fr1-pkg` 通过；`tools/wheel_smoke.py`（隔离 venv、强制重装、逐包校验安装位置）通过；`tests/test_fd_final_r1_pkg.py` + `tests/test_fd_l1_*.py` 44 passed；新增测试后 6 passed。
