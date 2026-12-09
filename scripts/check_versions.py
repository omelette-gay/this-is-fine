"""Check that versions are consistent, and, given a base ref, that a change to what's released bumps the version.

Usage: python scripts/check_versions.py [BASE_REF]

- pyproject.toml's version, and the chart's version and appVersion, are the same.
- The Python version in the Dockerfile matches .python-version.
- With BASE_REF (in a pull request, the branch it merges into): the version doesn't go backwards, and if anything
  that's released changed since BASE_REF (the code or the chart), the version hasn't been released yet (it has no
  v<version> tag). See docs/design.md. Needs the tags, e.g. a checkout with fetch-depth: 0.
"""

import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHART = "charts/this-is-fine"
# Changes to these are released, so need a new version. The chart's README isn't part of what it installs.
RELEASED_PATHS = ["src", "pyproject.toml", CHART, f":(exclude){CHART}/README.md"]


def pyproject_version(text: str) -> str:
    version: str = tomllib.loads(text)["project"]["version"]
    return version


def chart_field(text: str, field: str) -> str:
    match = re.search(rf"^{field}:\s*\"?([^\"\s]+)\"?\s*$", text, re.MULTILINE)
    if not match:
        sys.exit(f"Couldn't find {field} in {CHART}/Chart.yaml")
    return match[1]


def parse(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout


def main() -> None:
    problems = []

    version = pyproject_version((ROOT / "pyproject.toml").read_text())
    chart = (ROOT / CHART / "Chart.yaml").read_text()
    for field in ("version", "appVersion"):
        if chart_field(chart, field) != version:
            problems.append(f"The chart's {field} must match pyproject.toml's version, {version}")

    python_version = (ROOT / ".python-version").read_text().strip()
    for image in re.findall(r"^FROM python:(\S+)", (ROOT / "Dockerfile").read_text(), re.MULTILINE):
        if not image.startswith(f"{python_version}-"):
            problems.append(f"The Dockerfile's python:{image} must match .python-version, {python_version}")

    if len(sys.argv) > 1:
        base = sys.argv[1]
        base_version = pyproject_version(git("show", f"{base}:pyproject.toml"))
        if parse(version) < parse(base_version):
            problems.append(f"The version can't go backwards, from {base_version} to {version}")
        released_changes = git("diff", "--name-only", f"{base}...HEAD", "--", *RELEASED_PATHS).split()
        if released_changes and git("tag", "--list", f"v{version}"):
            problems.append(
                f"{version} has been released, and these changes would be too, so bump the version in "
                f"pyproject.toml and {CHART}/Chart.yaml (see CONTRIBUTING.md): {', '.join(released_changes)}"
            )

    for problem in problems:
        print(f"::error::{problem}")
    if problems:
        sys.exit(1)
    print(f"Versions are consistent: {version}")


if __name__ == "__main__":
    main()
