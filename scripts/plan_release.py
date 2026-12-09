"""Decide what the release workflow publishes, from what's already been published rather than from the last push.

Usage: python scripts/plan_release.py [--published-revision SHA] [--force-rebuild]

--published-revision is the commit the published latest image was built from (its org.opencontainers.image.revision
label). Leave it out if that isn't known, and the image is rebuilt.

Writes version, release and rebuild to $GITHUB_OUTPUT:

- release: the version has no v<version> tag, so release it. It must be higher than every released version.
- rebuild: the version has been released, and the image's inputs (the Dockerfile and pyproject.toml's [build-system])
  have changed since the published image was built, or a rebuild was forced. Rebuild the image under the version's tags.

Refuses (exits 1) if the versions aren't consistent, or if the version has been released but something released has
changed since, as a rebuild would then publish unreleased changes under an existing version. See docs/design.md.
"""

import argparse
import os
import subprocess

from check_versions import (
    change_problems,
    changed_pyproject_tables,
    consistency_problems,
    current_version,
    parse,
    released_versions,
    report,
)

# What builds the image, but isn't released code, so changing it rebuilds the image under the same version
IMAGE_INPUTS = ["Dockerfile"]
IMAGE_INPUT_PYPROJECT_TABLES = ("build-system",)


def is_commit(revision: str) -> bool:
    return subprocess.run(["git", "cat-file", "-e", f"{revision}^{{commit}}"], capture_output=True).returncode == 0


def image_inputs_changed_since(revision: str) -> bool:
    # git diff --quiet exits 1 if there are changes, and anything other than 0 or 1 is an error
    result = subprocess.run(["git", "diff", "--quiet", revision, "HEAD", "--", *IMAGE_INPUTS])
    if result.returncode not in (0, 1):
        raise RuntimeError(f"git diff failed, exiting {result.returncode}")
    return result.returncode == 1 or bool(changed_pyproject_tables(revision, IMAGE_INPUT_PYPROJECT_TABLES))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--published-revision", default="")
    parser.add_argument("--force-rebuild", action="store_true")
    args = parser.parse_args()

    report(consistency_problems())
    version = current_version()
    released = released_versions()
    release = rebuild = False

    if parse(version) not in released:
        if released and parse(version) < released[-1]:
            report([f"{version} is lower than the latest release, {'.'.join(map(str, released[-1]))}"])
        release = True
        print(f"::notice::Releasing {version}")
    else:
        report(change_problems(f"v{version}"))
        if args.force_rebuild:
            rebuild = True
            print(f"::notice::Rebuilding the image for {version}, as asked")
        elif not is_commit(args.published_revision):
            rebuild = True
            print(f"::notice::Rebuilding the image for {version}, as what it was built from isn't known")
        elif image_inputs_changed_since(args.published_revision):
            rebuild = True
            print(f"::notice::Rebuilding the image for {version}, as its inputs have changed since it was built")
        else:
            print(f"::notice::{version} has been released and its image is up to date, so there's nothing to do")

    with open(os.environ["GITHUB_OUTPUT"], "a") as output:
        output.write(f"version={version}\nrelease={str(release).lower()}\nrebuild={str(rebuild).lower()}\n")


if __name__ == "__main__":
    main()
