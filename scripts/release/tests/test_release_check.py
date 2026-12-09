"""Acceptance tests for the release check (scripts/release/release_check.py).

The five atomforge packages are released in lockstep: one version, exact pins
between them, and a release tag vX.Y.Z equal to that version. See the
engineering log entry "Publishing atomforge and the plugins on PyPI (design)".

    uv run pytest scripts/release/tests
"""

import sys
from pathlib import Path

import pytest

RELEASE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = RELEASE_DIR.parents[1]
sys.path.insert(0, str(RELEASE_DIR))

from release_check import lockstep_errors, tag_errors  # noqa: E402

PACKAGES = {
    "atomfg": ".",
    "atomforge-core": "packages/atomforge-core",
    "atomforge-runtime": "packages/atomforge-runtime",
    "atomforge-builtins": "packages/atomforge-builtins",
    "atomforge-testing": "packages/atomforge-testing",
}


def write_repo(root: Path, version="0.2.0", pins=None, versions=None):
    """A repository with the five packages; pins maps package -> its deps."""
    versions = versions or {}
    pins = pins or {
        "atomfg": [
            f"atomforge-core=={version}",
            f"atomforge-runtime=={version}",
            f"atomforge-builtins=={version}",
            "click>=8",
        ],
        "atomforge-runtime": [f"atomforge-core=={version}"],
        "atomforge-builtins": [f"atomforge-core=={version}"],
        "atomforge-testing": [
            f"atomforge-core=={version}",
            f"atomforge-runtime=={version}",
        ],
        "atomforge-core": ["pydantic>=2"],
    }
    for name, directory in PACKAGES.items():
        path = root / directory
        path.mkdir(parents=True, exist_ok=True)
        dependencies = "".join(f'    "{dep}",\n' for dep in pins.get(name, []))
        (path / "pyproject.toml").write_text(
            "[project]\n"
            f'name = "{name}"\n'
            f'version = "{versions.get(name, version)}"\n'
            f"dependencies = [\n{dependencies}]\n"
            "\n[project.optional-dependencies]\n"
            + (
                f'runtime = ["atomfg=={version}"]\n'
                if name == "atomforge-testing"
                else ""
            )
            + "\n[dependency-groups]\n"
            'dev = ["atomforge-core", "pytest"]\n'
        )
    return root


def test_the_repository_is_in_lockstep():
    assert lockstep_errors(REPO_ROOT) == []


def test_lockstep_repository_passes(tmp_path):
    assert lockstep_errors(write_repo(tmp_path)) == []


def test_a_package_with_another_version_fails(tmp_path):
    root = write_repo(tmp_path, versions={"atomforge-runtime": "0.2.1"})
    errors = lockstep_errors(root)
    assert errors
    assert any("atomforge-runtime" in error for error in errors)


@pytest.mark.parametrize("requirement", ["atomforge-core", "atomforge-core>=0.2"])
def test_a_sibling_dependency_without_an_exact_pin_fails(tmp_path, requirement):
    root = write_repo(
        tmp_path,
        pins={
            "atomfg": [
                "atomforge-core==0.2.0",
                "atomforge-runtime==0.2.0",
                "atomforge-builtins==0.2.0",
            ],
            "atomforge-runtime": [requirement],
        },
    )
    errors = lockstep_errors(root)
    assert any("atomforge-runtime" in e and "atomforge-core" in e for e in errors)


def test_a_pin_to_another_version_fails(tmp_path):
    root = write_repo(
        tmp_path,
        pins={
            "atomfg": [
                "atomforge-core==0.1.0",
                "atomforge-runtime==0.2.0",
                "atomforge-builtins==0.2.0",
            ]
        },
    )
    assert any("atomforge-core" in error for error in lockstep_errors(root))


def test_an_unpinned_extra_fails(tmp_path):
    root = write_repo(tmp_path)
    testing = root / "packages/atomforge-testing/pyproject.toml"
    testing.write_text(testing.read_text().replace('"atomfg==0.2.0"', '"atomfg"'))
    assert any("atomfg" in error for error in lockstep_errors(root))


@pytest.mark.parametrize("version", ["0.2.0", "0.3.0rc1", "1.0.0"])
def test_tag_equal_to_the_version_passes(tmp_path, version):
    root = write_repo(tmp_path, version=version)
    assert tag_errors(f"v{version}", root) == []


@pytest.mark.parametrize(
    "tag",
    [
        "v0.2.1",  # another version
        "0.2.0",  # no v
        "v0.2",  # not X.Y.Z
        "v08.05.26",  # the old date scheme
        "v08.05.26.core",
    ],
)
def test_tag_not_equal_to_the_version_fails(tmp_path, tag):
    assert tag_errors(tag, write_repo(tmp_path))


def test_tag_check_includes_the_lockstep_check(tmp_path):
    root = write_repo(tmp_path, versions={"atomforge-builtins": "0.2.1"})
    assert tag_errors("v0.2.0", root)
