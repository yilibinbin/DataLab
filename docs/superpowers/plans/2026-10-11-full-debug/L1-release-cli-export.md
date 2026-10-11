# L1 · 发布产物、CLI 与导出保真

**目标：** 让 CLI 与 Notebook 导出不再把高精度数据降成 binary64；CLI 批处理不再静默覆盖结果；wheel 安装后核心/桌面/Web 都能启动；构建脚本有发布门禁；误差传递 LaTeX 表能处理 inf/NaN。

## 文件所有权

- `cli/`（全部）
- `datalab_latex/notebook_export.py`
- `datalab_latex/latex_tables_error_propagation.py`
- `pyproject.toml`、`MANIFEST.in`（如需新建）
- `DataLab.spec`、`build_mac_data_gui.sh`、`build_windows_data_gui.ps1`、`build_windows_data_gui.bat`、`packaging/windows/DataLab.iss`
- `.github/workflows/ci.yml`、`.github/workflows/update-manifest.yml`
- `tools/` 下新建脚本（例如 `tools/wheel_smoke.py`）
- 运行时资源定位代码中“补充候选路径”的最小改动：`app_web/blueprints/docs.py`、`desktop_doc_loader.py`、`formula_help.py`（只加查找候选，不改其他逻辑）
- `CLAUDE.md`（只改 PyInstaller spec 那一句）
- 测试：`tests/test_fd_l1_*.py`；可加强 `tests/test_cli_batch.py`、`tests/test_pyproject_metadata.py`、`tests/test_notebook_export.py`

---

## 条目

### L1-1 · P0-2 CLI 高精度输入与拟合输出两次降为 float（Critical）

- **证据：** `cli/main.py` 约 57–84 行 `_read_xy_csv` 返回 `list[float]`，对每个值 `float(...)`，此时还没进入 `precision_guard(job.precision)`；约 130–149、169–187 行拟合完成后参数/误差再 `float(v)` 写入 JSON。复现：两份 CSV 只在第 19 位不同（`1.0000000000000000001` vs `1.0000000000000000002`），读入后完全相同。
- **期望：**
  - CSV 读取保留规范化的十进制**文本**（校验有限性，非法值给双语错误），在 `precision_guard(job.precision)` 内才构造 `mp.mpf`。
  - 拟合参数、统计误差、系统误差等高精度结果在 JSON 中以十进制字符串输出（与 CLI 现有外推 limit 的序列化方式保持一致；先读代码确认现有约定）。
  - 检查 CLI 所有模式（不只 fit）里是否还有 `float(` 降精度，一并修复。
- **测试：** (1) 两份第 19 位不同的 CSV 在 80 dps 下得到不同的内部值与不同的结果；(2) fit 输出 JSON 中参数/误差不是 float；(3) 加强 `test_run_calc_preserves_requested_high_precision_in_limit`：验证输入位被保留，而不只是数输出位数。

### L1-2 · P1-13 CLI 同名作业覆盖输出、写入非原子（Medium）

- **证据：** `cli/batch_config.py` 约 119–182、246 行；`cli/main.py` 约 222–237 行。两个同名、同 `output_dir` 的 job 规范化到同一路径，后者覆盖前者；`write_text` 非原子。
- **期望：** 加载配置后对**解析后的绝对输出路径**查重，冲突时双语报错并列出冲突的 job；写入采用同目录临时文件 → flush → `os.fsync` → `os.replace`；写失败时旧文件保持不变、不留临时文件。
- **测试：** 冲突配置被拒绝；模拟写入中途异常后旧内容完好且无 `.tmp` 残留。

### L1-3 · P1-14 Notebook 导出丢精度（Medium）

- **证据：** `datalab_latex/notebook_export.py` 约 53、78、84–95、155–156 行：xs/ys 强制 `float`，参数只保留约 12 位，生成的 notebook 再用 `precision_guard(50)` “重算”。
- **期望：** 数据与参数以十进制字符串写入，生成代码中用 `mp.mpf("...")` 构造；工作精度使用导出时的实际精度（不要硬编码 50，除非没有可用值）。
- **测试：** 60+ 位输入与参数原样出现在生成的源码里；若生成代码是可执行 Python，在测试中执行它，验证重算结果与原结果在给定精度内一致（nbformat 缺失时只验证源码文本，不要 skip 整个测试）。

### L1-4 · P0-5 wheel 缺失核心包与前端资源（High，发布阻断）

- **证据：** `pyproject.toml` 约 127–139 行 `packages.find.include` 漏了 `datalab_core*`；没有 `py-modules`，没有 package-data。实测 wheel 中 `datalab_core/`、`app_web/templates/`、`app_web/static/`、`shared/help_specs.json`、`data_extrapolation_latex_latest.py`、`statistics_utils.py` 都不存在。打包代码直接导入的顶层模块（已统计）：`data_extrapolation_latex_latest`（13 处）、`formula_help`（8）、`statistics_utils`（5）、`desktop_doc_loader`（2）。另外 `app_web/blueprints/docs.py` 从 `<仓库根>/docs/web` 读文档，`desktop_doc_loader.py` 从 `<资源根>/docs/desktop` 读文档——wheel 安装后这两个目录不存在。
- **期望：**
  - `datalab_core*` 加入包发现；上述顶层模块进 `py-modules`；`app_web/templates/**`、`app_web/static/**`、`shared/help_specs.json` 进 package-data；检查是否还有其他运行时读取的非 `.py` 资源（用 grep 搜 `Path(__file__)`、`read_text`、`open(` 等），一并包含。
  - 文档目录：任选一种可靠方案并说明理由。例如：用 `[tool.setuptools.data-files]` 安装到 `share/datalab/docs/...`，并在 docs/desktop 加载器的候选路径里追加 `sys.prefix/share/datalab/docs`；或其他等效方案。要求 wheel 安装后 `/docs/` 页面和桌面帮助可用。
  - 新建 `tools/wheel_smoke.py`：构建 wheel（`$PY -m pip wheel . --no-deps --no-build-isolation -w <临时目录>`；没有 `build` 模块），在仓库外创建临时 venv（`--system-site-packages` 以复用依赖），安装 wheel，然后在**仓库外的工作目录**执行：`import datalab_core`；`create_app()` 后用测试客户端请求 `/`、`/error`、`/fit`、`/stats`、`/roots`、`/docs/` 均成功；`datalab --help`；跑一个真实的 CLI 批处理小作业；`QT_QPA_PLATFORM=offscreen` 下导入 `app_desktop.window`。任何一步失败即非零退出。
  - CI：在 `ci.yml` 增加 wheel smoke job 调用该脚本。
- **测试：** (1) 快速静态测试：解析 `pyproject.toml`，断言包含 `datalab_core*`、上述 py-modules、package-data 模式；并扫描打包包内的 `import`/`from` 语句，断言被导入的仓库顶层模块都已声明（防止以后再漏）；(2) 一个 `@pytest.mark.slow` 测试：真正构建 wheel 并检查 zip 成员。
- **注意：** 共享解释器里有一个指向已删除路径的旧 editable `datalab` 安装（meta path finder）。venv 的 site-packages 在 PathFinder 中优先，通常不会被它遮蔽；如果遮蔽了，在 smoke 脚本里显式检测并报告，不要去卸载它。运行 `tools/wheel_smoke.py` 并把输出摘要写进报告。

### L1-5 · S37 PyInstaller spec 说明自相矛盾，且开启 UPX（Low）

- **证据：** `DataLab.spec` 约 6–10 行说构建时会重新生成；`CLAUDE.md` 说“spec 手工调优，不要重新生成”。构建脚本 `build_mac_data_gui.sh` 约 333 行用纯 CLI 参数调用 pyinstaller（先读脚本确认真实行为，包括 Windows 脚本）。spec 中 EXE/COLLECT 都是 `upx=True`（约 155、169 行），UPX 会导致杀毒误报、破坏 macOS 签名/公证。
- **期望：** 按真实行为修正 `CLAUDE.md` 那一句（以及 spec 头注释，如有必要）；两个构建脚本都传 `--noupx`；spec 中 `upx=False`。
- **测试：** 静态测试断言两个构建脚本包含 `--noupx`、spec 中没有 `upx=True`。

### L1-6 · UPDATE-SIGNING-001 发布构建没有操作系统签名硬门禁（Medium）

- **证据：** `build_mac_data_gui.sh` 约 399–410、476–482 行 Developer ID / pkg 签名是可选的，没有 notarization 硬门禁；`packaging/windows/DataLab.iss` 约 21 行及 Windows 构建脚本没有 Authenticode 硬门禁。有效 Ed25519 清单仍可能发布未被操作系统信任的安装包。
- **期望：** 增加“发布模式”（例如环境变量 `DATALAB_RELEASE=1` 或脚本参数 `--release`，二选一并在脚本帮助/注释中说明）：
  - macOS：要求签名身份存在，签名、公证、staple 全部成功，并用 `codesign --verify --deep --strict`、`spctl --assess`、`pkgutil --check-signature`（对 .pkg）验证，任何一步失败即非零退出。
  - Windows：要求 signtool 签名，并用 `Get-AuthenticodeSignature` 检查 `Status -eq 'Valid'`，否则失败。
  - 非发布模式（默认，本地开发）行为不变，只打印警告。
  - 检查 `.github/workflows/update-manifest.yml`：如果它会为未签名产物发布清单，增加相应校验或在报告中说明。
- **测试：** 静态测试断言发布模式分支存在且包含上述验证命令与 `exit 1` / `throw`。（无法在测试中真正签名。）

### L1-7 · S13 误差传递 LaTeX 表遇 inf/NaN 直接抛异常（Medium）

- **证据：** `datalab_latex/latex_tables_error_propagation.py` 约 215–235 行把结果值/不确定度交给 `_format_value_for_latex_file` → `_split_mantissa_exponent` → `int(mp.floor(...))`，非有限值抛 `ValueError: cannot convert inf or nan to int`。其他表（`latex_tables_extrapolation.py` 约 126–137 行、`latex_tables_root.py` 约 162–188 行）有 `mp.isfinite` 守卫/回退。
- **期望：** 结果列与输入列中的非有限值渲染为占位单元格（`$\infty$`、`$-\infty$`、`NaN`，与其他表的约定保持一致，经 siunitx/dcolumn 安全处理），整表正常生成。
- **测试：** 结果与输入含 inf、-inf、nan 时生成成功且包含占位符；dcolumn 与 siunitx 两种模式都测。

---

## 完成定义

7 个条目均有结论（FIXED/REJECTED/PARTIAL/DEFERRED）；`tools/wheel_smoke.py` 实际运行通过（输出摘要写进报告）；第 6 节验证全部执行；报告已提交。
