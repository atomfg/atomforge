"""atomforge runs the uv binary installed with it, not whichever `uv` is on
PATH, so that environments can be built from a virtual environment that is not
activated (a Jupyter kernel, `venv/bin/python script.py`).

Runs uv for real (a dry-run resolution), with every directory holding a `uv`
removed from PATH; a Python stays available, as on a user's PATH."""

import os
import shutil
import sys
from pathlib import Path

from atomforge.env.uv.uv import UVEnvironmentProvider
from atomforge_core.env.env import EnvironmentSpec


def path_without_uv(tmp_path: Path) -> str:
    python_dir = tmp_path / "python-only"
    python_dir.mkdir()
    (python_dir / "python3").symlink_to(sys.executable)
    kept = [
        directory
        for directory in os.environ.get("PATH", "").split(os.pathsep)
        if directory and not (Path(directory) / "uv").exists()
    ]
    return os.pathsep.join([str(python_dir), *kept])


def test_environment_resolves_without_uv_on_path(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", path_without_uv(tmp_path))
    assert shutil.which("uv") is None

    provider = UVEnvironmentProvider(search_path=(), install_path=tmp_path / "envs")
    result = provider.resolve_environment(EnvironmentSpec(name="no-uv-on-path"))

    assert result.success, result.stderr
