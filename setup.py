from __future__ import annotations

import os
from pathlib import Path
import shutil
import stat
import subprocess

from setuptools import setup
from setuptools.command.build_py import build_py as _build_py
from wheel.bdist_wheel import bdist_wheel as _bdist_wheel


ROOT = Path(__file__).parent


class build_py(_build_py):
    """Build and bundle the native parser adapter in Python distributions."""

    def run(self) -> None:
        shutil.rmtree(Path(self.build_lib) / "native", ignore_errors=True)
        super().run()

        build_command = self.get_finalized_command("build")
        native_build_dir = Path(getattr(build_command, "build_temp")) / "native"
        subprocess.run(
            ["cmake", "-S", str(ROOT / "src" / "native"), "-B", str(native_build_dir)],
            check=True,
        )
        subprocess.run(["cmake", "--build", str(native_build_dir), "--config", "Release"], check=True)

        executable_name = "tabit-to-json.exe" if os.name == "nt" else "tabit-to-json"
        adapter = next(native_build_dir.rglob(executable_name), None)
        if adapter is None:
            raise RuntimeError(f"Native TabIt JSON adapter was not built in {native_build_dir}")

        destination = Path(self.build_lib) / "tabit_to_gp" / "native" / executable_name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(adapter, destination)
        destination.chmod(destination.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


class bdist_wheel(_bdist_wheel):
    """Mark wheels containing the native adapter as platform-specific."""

    def finalize_options(self) -> None:
        super().finalize_options()
        self.root_is_pure = False


setup(cmdclass={"bdist_wheel": bdist_wheel, "build_py": build_py})
