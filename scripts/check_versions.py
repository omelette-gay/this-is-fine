"""Check that versions are consistent, and, given a base ref, that a change to what's released has a new version.

Usage: python scripts/check_versions.py [BASE_REF]

- The version is a plain X.Y.Z, and pyproject.toml's version and the chart's version and appVersion are the same.
- The Python version in the Dockerfile matches .python-version.
- With BASE_REF (in a pull request, the branch it merges into): the version doesn't go backwards, and if anything
  that's released changed since BASE_REF, the version hasn't been released yet (it has no v<version> tag).

Run it from anywhere in the repository. It needs the tags, e.g. a checkout with fetch-depth: 0. See docs/design.md.
"""

import contextlib
import re
import subprocess
import sys
import tomllib
from pathlib import Path

CHART = "charts/this-is-fine"
# Changes to these are released. The chart's README isn't part of what it installs, and pyproject.toml is compared
# separately, as only some of it is released. A new Python minor version is released too, so that an image's tags
# never quietly move to a new Python.
RELEASED_PATHS = ["src", CHART, f":(exclude){CHART}/README.md", ".python-version"]
# The parts of pyproject.toml that are released: not the dev dependencies or tool settings, nor [build-system], which,
# like the Dockerfile's uv, only builds the image, so a change to it rebuilds the image instead (see plan_release.py)
RELEASED_PYPROJECT_TABLES = ("project",)


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


ROOT = Path(git("rev-parse", "--show-toplevel").strip())


def pyproject_version(text: str) -> str:
    version: str = tomllib.loads(text)["project"]["version"]
    return version


def parse(version: str) -> tuple[int, int, int]:
    """Parse an X.Y.Z version. Raises ValueError for anything else, such as a pre-release."""
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", version)
    if not match:
        raise ValueError(f"{version!r} isn't a version in the form X.Y.Z")
    return int(match[1]), int(match[2]), int(match[3])


def current_version() -> str:
    return pyproject_version((ROOT / "pyproject.toml").read_text())


def released_versions() -> list[tuple[int, int, int]]:
    versions = []
    for tag in git("tag", "--list", "v*").split():
        with contextlib.suppress(ValueError):  # not a release tag
            versions.append(parse(tag.removeprefix("v")))
    return sorted(versions)


def consistency_problems() -> list[str]:
    problems = []
    version = current_version()
    try:
        parse(version)
    except ValueError as error:
        problems.append(f"{error}: this project only releases X.Y.Z versions")

    chart = (ROOT / CHART / "Chart.yaml").read_text()
    for field in ("version", "appVersion"):
        match = re.search(rf"^{field}:\s*\"?([^\"\s]+)\"?\s*$", chart, re.MULTILINE)
        if not match or match[1] != version:
            problems.append(f"The chart's {field} must match pyproject.toml's version, {version}")

    python_version = (ROOT / ".python-version").read_text().strip()
    for image in re.findall(r"^FROM python:(\S+)", (ROOT / "Dockerfile").read_text(), re.MULTILINE):
        if not image.startswith(f"{python_version}-"):
            problems.append(f"The Dockerfile's python:{image} must match .python-version, {python_version}")
    return problems


def changed_pyproject_tables(base: str, tables: tuple[str, ...]) -> list[str]:
    """Which of these pyproject.toml tables have changed since base."""
    base_pyproject = tomllib.loads(git("show", f"{base}:pyproject.toml"))
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text())
    return [f"pyproject.toml's [{table}]" for table in tables if base_pyproject.get(table) != pyproject.get(table)]


def released_changes(base: str) -> list[str]:
    """What's changed since base that would be released."""
    changes = git("diff", "--name-only", f"{base}...HEAD", "--", *RELEASED_PATHS).split()
    return changes + changed_pyproject_tables(base, RELEASED_PYPROJECT_TABLES)


def change_problems(base: str) -> list[str]:
    """Problems with the changes since base. Assumes the versions are consistent."""
    problems = []
    version = current_version()
    base_version = pyproject_version(git("show", f"{base}:pyproject.toml"))
    if parse(version) < parse(base_version):
        problems.append(f"The version can't go backwards, from {base_version} to {version}")
    changes = released_changes(base)
    if changes and parse(version) in released_versions():
        problems.append(
            f"{version} has been released, and these changes would be too, so bump the version in pyproject.toml and "
            f"{CHART}/Chart.yaml (see CONTRIBUTING.md): {', '.join(changes)}"
        )
    return problems


def report(problems: list[str]) -> None:
    """Print the problems as GitHub Actions errors, and exit if there are any."""
    for problem in problems:
        print(f"::error::{problem}")
    if problems:
        sys.exit(1)


def main() -> None:
    report(consistency_problems())
    if len(sys.argv) > 1:
        report(change_problems(sys.argv[1]))
    print(f"Versions are consistent: {current_version()}")


if __name__ == "__main__":
    main()
