"""The release scripts, run against a small throwaway git repository shaped like this one."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
BASE_IMAGE = "python:3.15-slim-trixie@sha256:" + "a" * 64


class Repo:
    def __init__(self, path: Path) -> None:
        self.path = path

    def write(self, name: str, text: str) -> None:
        path = self.path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def git(self, *args: str) -> str:
        return subprocess.run(["git", *args], cwd=self.path, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, message: str = "change") -> str:
        self.git("add", "--all")
        self.git("commit", "--quiet", "--message", message)
        return self.git("rev-parse", "HEAD")

    def set_version(
        self, version: str, dev_dependencies: str = '"pytest>=9"', build_backend: str = '"uv_build>=0.13,<0.14"'
    ) -> None:
        self.write(
            "pyproject.toml",
            f'[project]\nname = "app"\nversion = "{version}"\ndependencies = []\n\n'
            f"[dependency-groups]\ndev = [{dev_dependencies}]\n\n"
            f'[build-system]\nrequires = [{build_backend}]\nbuild-backend = "uv_build"\n',
        )

        self.write("charts/this-is-fine/Chart.yaml", f'apiVersion: v2\nversion: {version}\nappVersion: "{version}"\n')

    def set_python(self, version: str) -> None:
        self.write(".python-version", f"{version}\n")
        self.write("Dockerfile", self.path.joinpath("Dockerfile").read_text().replace("3.15-", f"{version}-"))

    def run(self, script: str, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, f"scripts/{script}", *args], cwd=self.path, capture_output=True, text=True
        )

    def plan(self, *args: str) -> dict[str, str]:
        """Run plan_release.py, and return the outputs it gives the release workflow."""
        output = self.path.parent / "github-output"
        output.write_text("")
        result = subprocess.run(
            [sys.executable, "scripts/plan_release.py", *args],
            cwd=self.path,
            capture_output=True,
            text=True,
            env={"GITHUB_OUTPUT": str(output), "PATH": "/usr/bin:/bin"},
        )
        assert result.returncode == 0, result.stdout + result.stderr
        return dict(line.split("=", 1) for line in output.read_text().splitlines())


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    repo = Repo(tmp_path / "repo")
    repo.path.mkdir()
    repo.git("init", "--quiet", "--initial-branch", "main")
    repo.git("config", "user.email", "test@example.com")
    repo.git("config", "user.name", "Test")
    shutil.copytree(SCRIPTS, repo.path / "scripts")
    repo.set_version("0.1.0")
    repo.write(".python-version", "3.15\n")
    repo.write("Dockerfile", f"FROM {BASE_IMAGE} AS build\nFROM {BASE_IMAGE}\n")
    repo.write("src/app.py", "print('hello')\n")
    repo.write("README.md", "# app\n")
    repo.commit("first")
    return repo


def released(repo: Repo, version: str) -> str:
    """Tag the current commit as a release, returning its commit."""
    repo.git("tag", f"v{version}")
    return repo.git("rev-parse", "HEAD")


# check_versions.py: what pull requests are checked against


def test_consistent_versions_pass(repo: Repo) -> None:
    assert repo.run("check_versions.py").returncode == 0


def test_the_chart_version_must_match(repo: Repo) -> None:
    repo.write("charts/this-is-fine/Chart.yaml", 'apiVersion: v2\nversion: 0.2.0\nappVersion: "0.1.0"\n')

    result = repo.run("check_versions.py")

    assert result.returncode == 1
    assert "version must match" in result.stdout


@pytest.mark.parametrize("version", ["1.0.0-rc.1", "1.0", "v1.0.0"])
def test_only_plain_semantic_versions_are_allowed(repo: Repo, version: str) -> None:
    repo.set_version(version)

    result = repo.run("check_versions.py")

    assert result.returncode == 1
    assert "X.Y.Z" in result.stdout


def test_a_released_change_needs_an_unreleased_version(repo: Repo) -> None:
    released(repo, "0.1.0")
    repo.git("switch", "--quiet", "--create", "change")
    repo.write("src/app.py", "print('changed')\n")
    repo.commit()

    result = repo.run("check_versions.py", "main")
    assert result.returncode == 1
    assert "src/app.py" in result.stdout

    repo.set_version("0.2.0")
    repo.commit("bump")
    assert repo.run("check_versions.py", "main").returncode == 0


def test_docs_and_dev_dependency_changes_need_no_new_version(repo: Repo) -> None:
    released(repo, "0.1.0")
    repo.git("switch", "--quiet", "--create", "change")
    repo.write("README.md", "# app, documented\n")
    repo.set_version("0.1.0", dev_dependencies='"pytest>=10"')
    repo.commit()

    assert repo.run("check_versions.py", "main").returncode == 0


def test_a_new_python_minor_version_needs_a_new_version(repo: Repo) -> None:
    # The image's tags must not quietly move to a new Python
    released(repo, "0.1.0")
    repo.git("switch", "--quiet", "--create", "change")
    repo.set_python("3.16")
    repo.commit()

    result = repo.run("check_versions.py", "main")
    assert result.returncode == 1
    assert ".python-version" in result.stdout

    repo.set_version("0.2.0")
    repo.commit("bump")
    assert repo.run("check_versions.py", "main").returncode == 0


def test_a_build_backend_update_needs_no_new_version(repo: Repo) -> None:
    # Like the Dockerfile's uv, it only builds the image, so the image is rebuilt instead
    released(repo, "0.1.0")
    repo.git("switch", "--quiet", "--create", "change")
    repo.set_version("0.1.0", build_backend='"uv_build>=0.14,<0.15"')
    repo.commit()

    assert repo.run("check_versions.py", "main").returncode == 0


# plan_release.py: what the release workflow does on main


def test_an_unreleased_version_is_released(repo: Repo) -> None:
    released(repo, "0.1.0")
    repo.set_version("0.2.0")
    repo.commit()

    assert repo.plan() == {"version": "0.2.0", "release": "true", "rebuild": "false"}


def test_nothing_to_do_when_nothing_released_has_changed(repo: Repo) -> None:
    published = released(repo, "0.1.0")
    repo.write("README.md", "# app, documented\n")
    repo.commit()

    assert repo.plan("--published-revision", published) == {"version": "0.1.0", "release": "false", "rebuild": "false"}


def test_the_image_is_rebuilt_when_its_inputs_changed_since_it_was_built(repo: Repo) -> None:
    published = released(repo, "0.1.0")
    repo.write("Dockerfile", repo.path.joinpath("Dockerfile").read_text().replace("a" * 64, "b" * 64))
    repo.commit("new base image")
    repo.write("README.md", "# app, documented\n")
    repo.commit("a later change, which must not hide the base image change")

    assert repo.plan("--published-revision", published)["rebuild"] == "true"


def test_the_image_is_rebuilt_when_the_build_backend_changed(repo: Repo) -> None:
    published = released(repo, "0.1.0")
    repo.set_version("0.1.0", build_backend='"uv_build>=0.14,<0.15"')
    repo.commit("new build backend")

    assert repo.plan("--published-revision", published)["rebuild"] == "true"


def test_the_image_is_not_rebuilt_for_dev_dependency_changes(repo: Repo) -> None:
    published = released(repo, "0.1.0")
    repo.set_version("0.1.0", dev_dependencies='"pytest>=10"')
    repo.commit("new dev dependency")

    assert repo.plan("--published-revision", published)["rebuild"] == "false"


def test_an_image_rebuilt_since_its_inputs_changed_is_not_rebuilt_again(repo: Repo) -> None:
    released(repo, "0.1.0")
    repo.write("Dockerfile", repo.path.joinpath("Dockerfile").read_text().replace("a" * 64, "b" * 64))
    rebuilt = repo.commit("new base image")

    assert repo.plan("--published-revision", rebuilt)["rebuild"] == "false"


@pytest.mark.parametrize("args", [[], ["--published-revision", "f" * 40]])
def test_the_image_is_rebuilt_if_what_it_was_built_from_is_unknown(repo: Repo, args: list[str]) -> None:
    released(repo, "0.1.0")

    assert repo.plan(*args)["rebuild"] == "true"


def test_a_rebuild_can_be_forced(repo: Repo) -> None:
    published = released(repo, "0.1.0")

    assert repo.plan("--published-revision", published, "--force-rebuild")["rebuild"] == "true"


def test_released_changes_without_a_new_version_are_refused(repo: Repo) -> None:
    published = released(repo, "0.1.0")
    repo.write("src/app.py", "print('changed')\n")
    repo.commit()

    result = repo.run("plan_release.py", "--published-revision", published)

    assert result.returncode == 1
    assert "src/app.py" in result.stdout


def test_a_version_lower_than_the_latest_release_is_refused(repo: Repo) -> None:
    repo.set_version("0.2.0")
    repo.commit()
    released(repo, "0.2.0")
    repo.set_version("0.1.5")
    repo.commit()

    result = repo.run("plan_release.py")

    assert result.returncode == 1
    assert "0.2.0" in result.stdout
