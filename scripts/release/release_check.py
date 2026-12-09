"""Check that the five atomforge packages can be released in lockstep.

    python scripts/release/release_check.py [<tag>]

The packages share one version and pin each other exactly (`==<version>`), in
their dependencies and optional dependencies; dependency groups are left alone,
because the workspace's sources satisfy them. With a tag, the tag must also be
`v<version>`. Without one, the tag is taken from GITHUB_REF_NAME if it is set,
and otherwise only the lockstep is checked.
"""

from __future__ import annotations

import os
import re
import sys
import tomllib
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

REPO_ROOT = Path(__file__).resolve().parents[2]

PACKAGE_DIRS = [
    Path("packages/atomforge-core"),
    Path("packages/atomforge-runtime"),
    Path("packages/atomforge-builtins"),
    Path("packages/atomforge-testing"),
    Path("."),
]

TAG_PATTERN = re.compile(r"v(?P<version>\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?)")


def read_projects(root: Path) -> dict[str, dict]:
    """The [project] table of each package, by canonical name."""
    projects = {}
    for directory in PACKAGE_DIRS:
        with (root / directory / "pyproject.toml").open("rb") as file:
            project = tomllib.load(file)["project"]
        projects[canonicalize_name(project["name"])] = project
    return projects


def lockstep_errors(root: Path = REPO_ROOT) -> list[str]:
    projects = read_projects(root)
    versions = {name: project["version"] for name, project in projects.items()}
    if len(set(versions.values())) != 1:
        listed = ", ".join(f"{name} {version}" for name, version in versions.items())
        return [f"The packages do not share one version: {listed}"]
    version = next(iter(versions.values()))

    errors = []
    for name, project in projects.items():
        requirements = list(project.get("dependencies", []))
        for extra in project.get("optional-dependencies", {}).values():
            requirements.extend(extra)
        for text in requirements:
            requirement = Requirement(text)
            if canonicalize_name(requirement.name) not in projects:
                continue
            if str(requirement.specifier) != f"=={version}":
                errors.append(
                    f"{name} requires {text!r}; atomforge packages pin each "
                    f"other exactly: {requirement.name}=={version}"
                )
    return errors


def tag_errors(tag: str, root: Path = REPO_ROOT) -> list[str]:
    errors = lockstep_errors(root)
    match = TAG_PATTERN.fullmatch(tag)
    if match is None:
        return [*errors, f"Release tag {tag!r} is not vX.Y.Z"]
    versions = {project["version"] for project in read_projects(root).values()}
    if versions != {match["version"]}:
        listed = ", ".join(sorted(versions))
        errors.append(f"Release tag {tag} does not match the packages' {listed}")
    return errors


def main(argv: list[str]) -> int:
    tag = argv[0] if argv else os.environ.get("GITHUB_REF_NAME")
    errors = tag_errors(tag) if tag else lockstep_errors()
    for error in errors:
        print(error, file=sys.stderr)
    if errors:
        return 1
    print(f"Release tag {tag} is valid." if tag else "The packages are in lockstep.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
