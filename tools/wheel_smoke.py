"""Build and exercise the installed wheel from outside the source tree."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import textwrap
import tomllib
import venv
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TOP_LEVEL_PACKAGES = (
    "datalab_core", "app_web", "app_desktop", "cli", "shared", "fitting",
    "extrapolation_methods", "root_solving", "datalab_latex",
)


def _run(command: list[str], *, cwd: Path, env: dict[str, str]) -> None:
    print("$", " ".join(command), flush=True)
    subprocess.run(command, cwd=cwd, env=env, check=True)


def main() -> int:
    base_env = os.environ.copy()
    base_env.pop("PYTHONPATH", None)
    temp_root = Path(os.environ.get("DATALAB_WHEEL_SMOKE_TMPDIR", tempfile.gettempdir()))
    temp_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="datalab-wheel-smoke-", dir=temp_root) as temp:
        work = Path(temp)
        wheel_dir = work / "wheel"
        wheel_dir.mkdir()
        _run(
            [sys.executable, "-m", "pip", "wheel", ".", "--no-deps", "--no-build-isolation", "-w", str(wheel_dir)],
            cwd=ROOT,
            env=base_env,
        )
        wheel = next(wheel_dir.glob("*.whl"))
        wheel_version = wheel.name.split("-", 2)[1]
        with zipfile.ZipFile(wheel) as archive:
            members = set(archive.namelist())
        for package in TOP_LEVEL_PACKAGES:
            if not any(member.startswith(f"{package}/") for member in members):
                raise RuntimeError(f"wheel is missing package: {package}")
        required = {
            "datalab_core/__init__.py",
            "app_web/templates/index.html",
            "app_web/static/style.css",
            "shared/help_specs.json",
            "examples/catalog.py",
            "examples/recipes/error-product-basic.json",
            f"datalab-{wheel_version}.data/data/share/datalab/docs/web/index.en.md",
            f"datalab-{wheel_version}.data/data/share/datalab/docs/desktop/manifest.json",
        }
        missing = sorted(required - members)
        if missing:
            raise RuntimeError(f"wheel is missing required members: {missing}")
        print(f"wheel members checked: {len(required)} required files present", flush=True)

        venv_dir = work / "venv"
        venv.EnvBuilder(with_pip=True, system_site_packages=False).create(venv_dir)
        scripts_dir = "Scripts" if os.name == "nt" else "bin"
        python_name = "python.exe" if os.name == "nt" else "python"
        venv_python = venv_dir / scripts_dir / python_name
        project_metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        project = project_metadata["project"]
        runtime_requirements = list(project["dependencies"])
        runtime_requirements.extend(
            requirement
            for name in ("desktop", "web")
            for requirement in project["optional-dependencies"][name]
        )
        _run([str(venv_python), "-m", "pip", "install", *runtime_requirements], cwd=work, env=base_env)
        _run(
            [str(venv_python), "-m", "pip", "install", "--force-reinstall", "--no-deps", str(wheel)],
            cwd=work,
            env=base_env,
        )

        csv = work / "data.csv"
        csv.write_text("x,y\n1,2\n2,4\n3,6\n4,8\n5,10\n", encoding="utf-8")
        output_dir = work / "output"
        config = work / "batch.yml"
        config.write_text(
            textwrap.dedent(
                f"""
                jobs:
                  - name: smoke-fit
                    operation: fit
                    data_path: {csv}
                    output_dir: {output_dir}
                    model: linear
                    precision: 30
                """
            ).strip(),
            encoding="utf-8",
        )

        smoke_code = textwrap.dedent(
            """
            import os
            import datalab_core
            from app_web.server import create_app
            from desktop_doc_loader import load_desktop_doc, load_desktop_manifest
            from pathlib import Path
            import sys
            import sysconfig

            packages = ('datalab_core', 'app_web', 'app_desktop', 'cli', 'shared', 'fitting', 'extrapolation_methods', 'root_solving', 'datalab_latex')
            site_packages = Path(sysconfig.get_paths()['purelib']).resolve()
            for package in packages:
                module = __import__(package)
                assert Path(module.__file__).resolve().is_relative_to(site_packages), (package, module.__file__)
            docs_root = Path(sys.prefix) / 'share' / 'datalab' / 'docs'
            assert (docs_root / 'web' / 'index.en.md').is_file()
            assert (docs_root / 'desktop' / 'manifest.json').is_file()
            assert load_desktop_manifest()[0]['slug'] == 'index'
            assert 'DataLab' in load_desktop_doc('index', 'en')
            app = create_app()
            client = app.test_client()
            for route in ('/', '/error', '/fit', '/stats', '/roots', '/docs/'):
                response = client.get(route)
                assert response.status_code == 200, (route, response.status_code)
            docs = client.get('/docs/?lang=en')
            assert b'DataLab Web Documentation' in docs.data, docs.data[:500]
            """
        )
        web_env = dict(base_env, DATALAB_DEBUG="1", DATALAB_WEB_SECRET="wheel-smoke-secret")
        _run([str(venv_python), "-c", smoke_code], cwd=work, env=web_env)
        datalab_name = "datalab.exe" if os.name == "nt" else "datalab"
        datalab_exe = venv_dir / scripts_dir / datalab_name
        _run([str(datalab_exe), "--help"], cwd=work, env=base_env)
        _run([str(datalab_exe), "batch", str(config)], cwd=work, env=base_env)
        if not (output_dir / "smoke-fit.json").is_file():
            raise RuntimeError("CLI smoke job did not produce smoke-fit.json")
        # Keep the caller's Matplotlib cache: a fresh MPLCONFIGDIR forces a system
        # font scan, which fails on macOS hosts where system_profiler returns no fonts.
        qt_env = dict(base_env, QT_QPA_PLATFORM="offscreen")
        _run([str(venv_python), "-c", "import app_desktop.window"], cwd=work, env=qt_env)
        print("wheel smoke passed", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
