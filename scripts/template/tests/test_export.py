"""Acceptance tests for exporting the model plugin template to a standalone project.

The default export takes atomforge from PyPI and is what gets mirrored to
atomfg/atomforge-model-plugin-template at each release. The git export pins
atomforge to this repository's HEAD commit, through a git+file:// URL, so its tests
test committed code: commit before running them locally.

    uv run pytest scripts/template/tests
    uv run pytest scripts/template/tests --run-exported-tests   # + its tests
"""

import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
EXPORT_SCRIPT = REPO_ROOT / "scripts" / "template" / "export.py"

ATOMFORGE_PACKAGES = {
    "atomfg": None,
    "atomforge-core": "packages/atomforge-core",
    "atomforge-runtime": "packages/atomforge-runtime",
    "atomforge-builtins": "packages/atomforge-builtins",
    "atomforge-testing": "packages/atomforge-testing",
}


def normalize(name: str) -> str:
    return name.replace("_", "-").lower()


def clean_env(**overrides) -> dict[str, str]:
    """The environment for commands in the exported project, outside this repo's venv."""
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    env.update(overrides)
    return env


def run(cmd, cwd, env=None):
    result = subprocess.run(
        cmd, cwd=cwd, env=env or clean_env(), capture_output=True, text=True
    )
    assert result.returncode == 0, (
        f"{' '.join(map(str, cmd))} failed:\n{result.stdout}\n{result.stderr}"
    )
    return result


@pytest.fixture(scope="module")
def head_rev() -> str:
    return run(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT).stdout.strip()


@pytest.fixture(scope="module")
def repo_url() -> str:
    return REPO_ROOT.as_uri()


@pytest.fixture(scope="module")
def exported(tmp_path_factory, head_rev) -> Path:
    """The default export: atomforge from PyPI, as mirrored."""
    out = tmp_path_factory.mktemp("export") / "atomforge-model-plugin-template"
    run([sys.executable, EXPORT_SCRIPT, out, "--rev", head_rev], cwd=REPO_ROOT)
    return out


@pytest.fixture(scope="module")
def git_exported(tmp_path_factory, head_rev, repo_url) -> Path:
    out = tmp_path_factory.mktemp("git-export") / "atomforge-model-plugin-template"
    run(
        [
            sys.executable,
            EXPORT_SCRIPT,
            out,
            "--rev",
            head_rev,
            "--repo-url",
            repo_url,
            "--sources",
            "git",
        ],
        cwd=REPO_ROOT,
    )
    return out


def sources(project: Path) -> dict:
    pyproject = tomllib.loads((project / "pyproject.toml").read_text())
    raw = pyproject.get("tool", {}).get("uv", {}).get("sources", {})
    return {normalize(name): source for name, source in raw.items()}


def lock_sources(project: Path) -> dict[str, dict]:
    lock = tomllib.loads((project / "uv.lock").read_text())
    return {normalize(p["name"]): p["source"] for p in lock["package"]}


def workflow(project: Path, name: str) -> str:
    return (project / ".github" / "workflows" / name).read_text()


def test_default_export_has_no_sources(exported):
    pyproject = tomllib.loads((exported / "pyproject.toml").read_text())
    assert "sources" not in pyproject.get("tool", {}).get("uv", {})


def test_default_export_takes_atomforge_from_pypi(exported):
    locked = lock_sources(exported)
    for name in ATOMFORGE_PACKAGES:
        assert locked[name] == {"registry": "https://pypi.org/simple"}, name


def test_default_export_lockfile_is_up_to_date(exported):
    run(["uv", "lock", "--locked"], cwd=exported)


def test_default_export_ci_installs_without_sources_on_the_floor(exported):
    tests = workflow(exported, "tests.yml")
    assert "uv sync --no-sources --python 3.11" in tests


def test_template_installs_wherever_atomforge_does(exported):
    pyproject = tomllib.loads((exported / "pyproject.toml").read_text())
    host = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text())
    assert (
        pyproject["project"]["requires-python"]
        == host["project"]["requires-python"]
        == ">=3.11"
    )


def test_git_export_has_no_path_sources(git_exported):
    for name, source in sources(git_exported).items():
        assert "path" not in source, f"{name} still has a path source: {source}"


def test_atomforge_sources_are_pinned_to_the_commit(git_exported, head_rev, repo_url):
    exported_sources = sources(git_exported)

    assert set(ATOMFORGE_PACKAGES) <= set(exported_sources)
    for name, subdirectory in ATOMFORGE_PACKAGES.items():
        source = exported_sources[name]
        assert source.get("git") == repo_url, name
        assert source.get("rev") == head_rev, name
        assert source.get("subdirectory") == subdirectory, name
        assert "tag" not in source and "branch" not in source, name


def test_git_export_lockfile_is_up_to_date(git_exported):
    run(["uv", "lock", "--locked"], cwd=git_exported)


def test_exported_template_is_mit(exported):
    pyproject = tomllib.loads((exported / "pyproject.toml").read_text())
    assert pyproject["project"]["license"] == "MIT"
    assert pyproject["project"]["license-files"] == ["LICENSE"]
    license_text = (exported / "LICENSE").read_text()
    assert license_text.startswith("MIT License")
    assert "the atomforge developers" in license_text
    assert "licensed under the MIT License" in (exported / "README.md").read_text()


@pytest.mark.exported_tests
def test_git_exported_project_tests_pass(git_exported, tmp_path):
    # A fresh ~/.atomforge, so worker environments are built from the export's
    # git sources rather than reused. Keep uv's cache to avoid re-downloading.
    exported = git_exported
    uv_cache = run(["uv", "cache", "dir"], cwd=exported).stdout.strip()
    env = clean_env(HOME=str(tmp_path), UV_CACHE_DIR=uv_cache)

    run(["uv", "sync", "--locked"], cwd=exported, env=env)
    run(
        [
            "uv",
            "run",
            "--no-sync",
            "pytest",
            "--atomforge-environment",
            "--atomforge-runtime",
        ],
        cwd=exported,
        env=env,
    )


# Workspace exports: the template as a plugin of the atomfg workspace, with path
# sources into the workspace's atomforge checkout. They are exported into a
# temporary workspace whose atomforge/ is this repository.

WORKSPACE_SOURCES = {
    name: "../../atomforge" + (f"/{sub}" if sub else "")
    for name, sub in ATOMFORGE_PACKAGES.items()
}
PLUGIN_TESTS_WORKFLOW = "atomfg/atomforge/.github/workflows/plugin-tests.yml@"


def export_workspace(out: Path, rev: str, *extra: str):
    return subprocess.run(
        [
            sys.executable,
            EXPORT_SCRIPT,
            out,
            "--rev",
            rev,
            "--sources",
            "workspace",
            *extra,
        ],
        cwd=REPO_ROOT,
        env=clean_env(),
        capture_output=True,
        text=True,
    )


@pytest.fixture(scope="module")
def workspace(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("workspace")
    (root / "atomforge").symlink_to(REPO_ROOT, target_is_directory=True)
    (root / "plugins").mkdir()
    return root


@pytest.fixture(scope="module")
def workspace_export(workspace, head_rev) -> Path:
    out = workspace / "plugins" / "atomforge-example"
    result = export_workspace(
        out, head_rev, "--name", "example", "--license", "apache-2.0"
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return out


def test_workspace_export_has_path_sources(workspace_export):
    exported_sources = sources(workspace_export)

    assert set(ATOMFORGE_PACKAGES) <= set(exported_sources)
    for name, path in WORKSPACE_SOURCES.items():
        source = exported_sources[name]
        assert source == {"path": path, "editable": True}, name


def test_workspace_export_lockfile_is_up_to_date(workspace_export):
    run(["uv", "lock", "--locked"], cwd=workspace_export)


def test_workspace_export_ci_calls_the_plugin_workflow(workspace_export):
    workflow = (workspace_export / ".github" / "workflows" / "tests.yml").read_text()
    assert PLUGIN_TESTS_WORKFLOW in workflow
    assert "runs-on" not in workflow


def test_workspace_export_ci_tests_against_released_atomforge(workspace_export):
    assert "atomforge-ref" not in workflow(workspace_export, "tests.yml")


@pytest.mark.parametrize("export", ["exported", "git_exported", "workspace_export"])
def test_every_export_publishes_on_a_version_tag(export, request):
    project = request.getfixturevalue(export)
    publish = workflow(project, "publish.yml")
    assert "tags:" in publish and '"v*"' in publish
    assert "id-token: write" in publish
    assert "environment: pypi" in publish
    assert "uv publish" in publish
    assert "uv version --short" in publish


def test_named_export_has_no_template_names(workspace_export):
    pyproject = tomllib.loads((workspace_export / "pyproject.toml").read_text())
    assert pyproject["project"]["name"] == "atomforge-example"
    assert (workspace_export / "src" / "atomforge_example").is_dir()
    assert not (workspace_export / "src" / "atomforge_template").exists()

    for path in workspace_export.rglob("*"):
        if not path.is_file() or ".venv" in path.parts:
            continue
        text = path.read_text(errors="ignore")
        for old in ("atomforge_template", "atomforge-template"):
            assert old not in text, f"{old} in {path.relative_to(workspace_export)}"


def test_apache_export_has_atomforge_licence(workspace_export):
    pyproject = tomllib.loads((workspace_export / "pyproject.toml").read_text())
    assert pyproject["project"]["license"] == "Apache-2.0"
    assert pyproject["project"]["license-files"] == ["LICENSE"]
    assert (workspace_export / "LICENSE").read_text() == (
        REPO_ROOT / "LICENSE"
    ).read_text()
    readme = (workspace_export / "README.md").read_text()
    assert "licensed under the Apache License 2.0" in readme
    assert "MIT License" not in readme


def test_named_workspace_export_wiring_tests_pass(workspace_export, tmp_path):
    uv_cache = run(["uv", "cache", "dir"], cwd=workspace_export).stdout.strip()
    env = clean_env(HOME=str(tmp_path), UV_CACHE_DIR=uv_cache)

    run(["uv", "sync", "--locked"], cwd=workspace_export, env=env)
    run(["uv", "run", "--no-sync", "pytest"], cwd=workspace_export, env=env)


def test_workspace_export_outside_a_workspace_is_refused(tmp_path, head_rev):
    out = tmp_path / "elsewhere" / "atomforge-example"
    result = export_workspace(out, head_rev)
    assert result.returncode != 0
    assert "atomforge" in result.stderr
    assert not out.exists()
