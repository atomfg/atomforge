"""Export the model plugin template as a standalone project.

    python scripts/template/export.py <out-dir> --rev <atomforge-commit> \
        [--repo-url https://github.com/atomfg/atomforge] \
        [--sources pypi|git|workspace] [--name <name>] [--license mit|apache-2.0]

The files are taken from <atomforge-commit> itself (git archive), not from the
working tree, so the exported template and the atomforge it depends on always come
from the same commit. The template's [tool.uv.sources], which point at the packages
in this repository, are replaced and uv.lock is regenerated:

- `--sources pypi` (the default): no sources; atomforge comes from PyPI within the
  template's requirement ranges. The result is what is mirrored to
  atomfg/atomforge-model-plugin-template at each atomforge release, so the
  template's code must work with the released atomforge.
- `--sources git`: git sources pinned to that commit, to try the template against
  unreleased atomforge.
- `--sources workspace`: editable path sources into the atomforge checkout of an
  atomfg workspace, for a plugin at <workspace>/plugins/<out-dir>. The template's
  tests.yml is replaced by workspace-tests.yml, which calls atomforge's reusable
  plugin-tests.yml. The lock is resolved against that checkout's working tree.

`--name <name>` renames the distribution to atomforge-<name> and the package to
atomforge_<name>. The model kind and entry point are left to the plugin author.

`--license apache-2.0` replaces the template's MIT licence with atomforge's own
Apache-2.0 (LICENSE, `license` in pyproject.toml and the README's "Licences"), as
for atomforge's own plugins. The default, `mit`, keeps the template's.
"""

import argparse
import io
import os
import re
import subprocess
import sys
import tarfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_DIR = "templates/model-plugin"
WORKSPACE_WORKFLOW = "scripts/template/workspace-tests.yml"
TEMPLATE_DISTRIBUTION = "atomforge-template"
TEMPLATE_PACKAGE = "atomforge_template"
NAME_PATTERN = r"[a-z][a-z0-9]*(-[a-z0-9]+)*"
DEFAULT_REPO_URL = "https://github.com/atomfg/atomforge"

# The template's pyproject.toml ends with a comment starting with this line,
# followed by [tool.uv.sources]. Everything from it to the end is replaced.
SOURCES_MARKER = "# Where atomforge comes from."

INDEX_ENV_PREFIXES = ("UV_INDEX", "UV_DEFAULT_INDEX", "UV_EXTRA_INDEX_URL")

# Package name -> subdirectory in the atomforge repository (None: the root).
ATOMFORGE_PACKAGES = {
    "atomfg": None,
    "atomforge_core": "packages/atomforge-core",
    "atomforge_runtime": "packages/atomforge-runtime",
    "atomforge_builtins": "packages/atomforge-builtins",
    "atomforge_testing": "packages/atomforge-testing",
}


def git(*args: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(REPO_ROOT), *args], check=True, capture_output=True
    ).stdout


def resolve_rev(rev: str) -> str:
    """The full commit id; refuses anything that is not a commit in this repo."""
    full = git("rev-parse", "--verify", f"{rev}^{{commit}}").decode().strip()
    if not re.fullmatch(r"[0-9a-f]{40}", full):
        raise SystemExit(f"Not a commit: {rev}")
    return full


def extract_template(rev: str, out_dir: Path) -> None:
    archive = git("archive", "--format=tar", f"{rev}:{TEMPLATE_DIR}")
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(out_dir, filter="data")


def git_sources(repo_url: str, rev: str) -> str:
    lines = [
        SOURCES_MARKER,
        f"# Pinned to atomforge commit {rev[:12]}, which this template was exported",
        "# from. Move all of them together to a newer commit to update atomforge.",
        "[tool.uv.sources]",
    ]
    for name, subdirectory in ATOMFORGE_PACKAGES.items():
        fields = [f'git = "{repo_url}"', f'rev = "{rev}"']
        if subdirectory is not None:
            fields.append(f'subdirectory = "{subdirectory}"')
        lines.append(f"{name} = {{ {', '.join(fields)} }}")
    return "\n".join(lines) + "\n"


def pypi_sources() -> str:
    lines = [
        SOURCES_MARKER,
        "# atomforge comes from PyPI. To develop against an atomforge checkout, add",
        "# [tool.uv.sources] with editable path sources to its packages.",
    ]
    return "\n".join(lines) + "\n"


def workspace_sources() -> str:
    lines = [
        SOURCES_MARKER,
        "# The atomforge checkout of the atomfg workspace, two levels up.",
        "[tool.uv.sources]",
    ]
    for name, subdirectory in ATOMFORGE_PACKAGES.items():
        path = "../../atomforge" + (f"/{subdirectory}" if subdirectory else "")
        lines.append(f'{name} = {{ path = "{path}", editable = true }}')
    return "\n".join(lines) + "\n"


def rewrite_sources(pyproject: Path, sources: str) -> None:
    text = pyproject.read_text()
    if text.count(SOURCES_MARKER) != 1:
        raise SystemExit(
            f"Expected the line {SOURCES_MARKER!r} exactly once in {pyproject}"
        )
    head = text[: text.index(SOURCES_MARKER)]
    pyproject.write_text(head + sources)


def check_workspace(out_dir: Path) -> None:
    """A workspace export resolves ../../atomforge; refuse if it is not there."""
    atomforge = out_dir.resolve().parent.parent / "atomforge"
    for subdirectory in ATOMFORGE_PACKAGES.values():
        package = atomforge / subdirectory if subdirectory else atomforge
        if not (package / "pyproject.toml").is_file():
            raise SystemExit(
                f"{out_dir} is not in a workspace: expected the atomforge "
                f"checkout at {atomforge}, with {package}/pyproject.toml"
            )


def use_workspace_workflow(rev: str, out_dir: Path) -> None:
    workflow = git("show", f"{rev}:{WORKSPACE_WORKFLOW}")
    (out_dir / ".github" / "workflows" / "tests.yml").write_bytes(workflow)


def rename(out_dir: Path, name: str) -> None:
    """Rename the distribution and the package, in the tree and in every file."""
    distribution = f"atomforge-{name}"
    package = f"atomforge_{name.replace('-', '_')}"
    (out_dir / "src" / TEMPLATE_PACKAGE).rename(out_dir / "src" / package)
    for path in out_dir.rglob("*"):
        if not path.is_file() or path.name == "uv.lock":
            continue
        try:
            text = path.read_text()
        except UnicodeDecodeError:
            continue
        new = text.replace(TEMPLATE_PACKAGE, package).replace(
            TEMPLATE_DISTRIBUTION, distribution
        )
        if new != text:
            path.write_text(new)


LICENSE_REWRITES = {
    "pyproject.toml": ('license = "MIT"', 'license = "Apache-2.0"'),
    "README.md": (
        "licensed under the MIT License",
        "licensed under the Apache License 2.0",
    ),
}


def use_apache_license(rev: str, out_dir: Path) -> None:
    """Replace the template's MIT licence with atomforge's Apache-2.0."""
    (out_dir / "LICENSE").write_bytes(git("show", f"{rev}:LICENSE"))
    for file_name, (old, new) in LICENSE_REWRITES.items():
        path = out_dir / file_name
        text = path.read_text()
        if text.count(old) != 1:
            raise SystemExit(f"Expected {old!r} once in the template's {file_name}")
        path.write_text(text.replace(old, new))


def lock(project: Path) -> None:
    # The archived lockfile resolves the monorepo's path sources; never ship it.
    (project / "uv.lock").unlink(missing_ok=True)
    # Resolve against uv's defaults: the exported lockfile must not depend on index
    # settings of whoever runs the export (CI sets UV_INDEX for torch, for example).
    env = {
        k: v
        for k, v in os.environ.items()
        if k != "VIRTUAL_ENV" and not k.startswith(INDEX_ENV_PREFIXES)
    }
    result = subprocess.run(["uv", "lock", "--quiet"], cwd=project, env=env)
    if result.returncode != 0:
        raise SystemExit(f"uv lock failed in {project}")


def export(
    out_dir: Path,
    rev: str,
    repo_url: str,
    sources: str = "pypi",
    name: str | None = None,
    license: str = "mit",
) -> None:
    if out_dir.exists() and any(out_dir.iterdir()):
        raise SystemExit(f"Output directory is not empty: {out_dir}")
    if '"' in repo_url or "\\" in repo_url:
        raise SystemExit(f"Unsupported repository URL: {repo_url}")
    if name is not None and not re.fullmatch(NAME_PATTERN, name):
        raise SystemExit(
            f"Invalid name {name!r}: lowercase letters, digits and single hyphens"
        )
    if sources == "workspace":
        check_workspace(out_dir)

    rev = resolve_rev(rev)
    out_dir.mkdir(parents=True, exist_ok=True)
    extract_template(rev, out_dir)
    if sources == "workspace":
        rewrite_sources(out_dir / "pyproject.toml", workspace_sources())
        use_workspace_workflow(rev, out_dir)
    elif sources == "git":
        rewrite_sources(out_dir / "pyproject.toml", git_sources(repo_url, rev))
    else:
        rewrite_sources(out_dir / "pyproject.toml", pypi_sources())
    if name is not None:
        rename(out_dir, name)
    if license == "apache-2.0":
        use_apache_license(rev, out_dir)
    lock(out_dir)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("out_dir", type=Path)
    parser.add_argument(
        "--rev", required=True, help="atomforge commit to take the template from"
    )
    parser.add_argument("--repo-url", default=DEFAULT_REPO_URL)
    parser.add_argument(
        "--sources",
        choices=["pypi", "git", "workspace"],
        default="pypi",
        help="where the export takes atomforge from (see above)",
    )
    parser.add_argument("--name", help="rename to atomforge-<name> / atomforge_<name>")
    parser.add_argument(
        "--license",
        choices=["mit", "apache-2.0"],
        default="mit",
        help="the exported plugin's licence (see above)",
    )
    args = parser.parse_args(argv)
    export(args.out_dir, args.rev, args.repo_url, args.sources, args.name, args.license)


if __name__ == "__main__":
    main(sys.argv[1:])
