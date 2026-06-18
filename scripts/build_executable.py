from __future__ import annotations

import argparse
from importlib.metadata import PackageNotFoundError, version
import os
from pathlib import Path
import platform
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the tabit-to-gp single-file executable.")
    parser.add_argument("--skip-native-build", action="store_true", help="Skip CMake configure/build steps.")
    parser.add_argument("--dist-dir", default="dist", help="PyInstaller output directory.")
    parser.add_argument("--work-dir", default="build/pyinstaller", help="PyInstaller work directory.")
    parser.add_argument("--name", default="tabit-to-gp", help="Executable name passed to PyInstaller.")
    args = parser.parse_args(argv)

    dist_dir = _resolve(args.dist_dir)
    work_dir = _resolve(args.work_dir)

    if not args.skip_native_build:
        native_dir = ROOT / "src" / "native"
        subprocess.run(["cmake", "-S", str(native_dir), "-B", str(native_dir / "build")], check=True)
        subprocess.run(["cmake", "--build", str(native_dir / "build"), "--config", "Release"], check=True)

    env = os.environ.copy()
    env["tabit_TO_GP_EXE_NAME"] = args.name
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            str(ROOT / "packaging" / "tabit-to-gp.spec"),
            "--noconfirm",
            "--clean",
            "--distpath",
            str(dist_dir),
            "--workpath",
            str(work_dir),
        ],
        check=True,
        cwd=ROOT,
        env=env,
    )

    executable = dist_dir / (f"{args.name}.exe" if platform.system().lower() == "windows" else args.name)
    subprocess.run([sys.executable, str(ROOT / "scripts" / "check_distribution_artifact.py"), str(executable)], check=True)
    print(f"artifact-base: {artifact_base_name()}")
    return 0


def artifact_base_name() -> str:
    return f"tabit-to-gp-{_package_version()}-{platform.system().lower()}-{platform.machine().lower()}"


def _package_version() -> str:
    try:
        return version("tabit-to-gp")
    except PackageNotFoundError:
        from tabit_to_gp import __version__

        return __version__


def _resolve(path: str) -> Path:
    candidate = Path(path)
    if candidate.is_absolute():
        return candidate
    return ROOT / candidate


if __name__ == "__main__":
    raise SystemExit(main())
