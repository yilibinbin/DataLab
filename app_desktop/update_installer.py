"""Platform installer launcher for DataLab desktop updates."""

from __future__ import annotations

import platform
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from collections.abc import Callable

from shared.bilingual import _dual_msg
from shared.update_payload import sha256_file


class InstallerLaunchError(RuntimeError):
    """Raised when an installer cannot be verified or launched."""


@dataclass(frozen=True)
class InstallerLaunchResult:
    launched: bool
    argv: tuple[str, ...]


def _verify(path: Path, expected_sha256: str, expected_size: int) -> None:
    if not path.is_file():
        raise InstallerLaunchError(_dual_msg(f"找不到安装包：{path}", f"installer not found: {path}"))

    actual_size = path.stat().st_size
    if actual_size != expected_size:
        raise InstallerLaunchError(_dual_msg(f"安装包大小不匹配：预期 {expected_size}，实际 {actual_size}", f"size mismatch: expected {expected_size}, got {actual_size}"))

    actual_sha256 = sha256_file(path).lower()
    if actual_sha256 != expected_sha256.lower():
        raise InstallerLaunchError(_dual_msg("安装包 SHA-256 校验不匹配", "sha256 mismatch"))


def _stage_verified(path: Path, expected_sha256: str, expected_size: int) -> Path:
    _verify(path, expected_sha256, expected_size)
    stage_dir = Path(tempfile.mkdtemp(prefix="datalab-update-"))
    stage_dir.chmod(0o700)
    staged = stage_dir / path.name
    digest_size = 0
    import hashlib

    digest = hashlib.sha256()
    try:
        with path.open("rb") as source, staged.open("wb") as target:
            while chunk := source.read(1024 * 1024):
                target.write(chunk)
                digest.update(chunk)
                digest_size += len(chunk)
        if digest_size != expected_size or digest.hexdigest().lower() != expected_sha256.lower():
            raise InstallerLaunchError(_dual_msg("暂存安装包校验失败", "staged installer verification failed"))
        staged.chmod(0o700)
        return staged
    except Exception:
        shutil.rmtree(stage_dir, ignore_errors=True)
        raise


def _argv(path: Path, platform_key: str) -> list[str]:
    system = platform.system()
    suffix = path.suffix.lower()

    if platform_key == "windows-x64":
        if suffix != ".exe":
            raise InstallerLaunchError(_dual_msg("Windows 安装包扩展名必须为 .exe", "installer extension must be .exe for windows-x64"))
        if system != "Windows":
            raise InstallerLaunchError(_dual_msg("平台不匹配：此安装包需要 Windows", "platform mismatch: windows-x64 requires Windows"))
        return [str(path), "/VERYSILENT", "/NORESTART"]

    if platform_key == "macos":
        if suffix != ".pkg":
            raise InstallerLaunchError(_dual_msg("macOS 安装包扩展名必须为 .pkg", "installer extension must be .pkg for macos"))
        if system != "Darwin":
            raise InstallerLaunchError(_dual_msg("平台不匹配：此安装包需要 macOS", "platform mismatch: macos requires Darwin"))
        return ["/usr/bin/open", str(path)]

    raise InstallerLaunchError(_dual_msg(f"不支持的平台：{platform_key}", f"unsupported platform: {platform_key}"))


def launch_installer(
    path: Path,
    *,
    platform_key: str,
    expected_sha256: str,
    expected_size: int,
    before_launch: Callable[[Path], None] | None = None,
) -> InstallerLaunchResult:
    staged = _stage_verified(path, expected_sha256, expected_size)
    if before_launch is not None:
        before_launch(staged)
    _verify(staged, expected_sha256, expected_size)
    if platform_key == "macos":
        _verify_macos_signature(staged)
    argv = _argv(staged, platform_key)
    try:
        subprocess.Popen(argv)  # noqa: S603
    except OSError as exc:
        raise InstallerLaunchError(_dual_msg(f"无法启动安装器：{exc}", f"failed to launch installer: {exc}")) from exc
    return InstallerLaunchResult(launched=True, argv=tuple(argv))


def _verify_macos_signature(path: Path) -> None:
    if os.environ.get("DATALAB_ALLOW_UNSIGNED_UPDATE_INSTALLER") == "1":
        return
    import shutil

    if path.suffix.lower() == ".pkg":
        tool = shutil.which("/usr/sbin/pkgutil")
        command = [tool, "--check-signature", str(path)] if tool else None
    else:
        tool = shutil.which("/usr/bin/codesign")
        command = [tool, "--verify", "--deep", "--strict", str(path)] if tool else None
    if command is None:
        raise InstallerLaunchError(_dual_msg("macOS 安装包签名验证器不可用", "macOS installer signature verifier is unavailable"))
    try:
        subprocess.run(command, check=True, capture_output=True, text=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        raise InstallerLaunchError(_dual_msg(f"macOS 安装包签名验证失败：{exc}", f"macOS installer signature verification failed: {exc}")) from exc
