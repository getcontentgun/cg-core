import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = ROOT.parent
WORKFLOW = (REPOSITORY / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
IMAGES = ("assets", "mcp", "publish", "transcribe", "webapp")
SMOKE_TESTS = {
    "assets": "assets/bin/smoke assets",
    "mcp": "assets/bin/smoke mcp",
    "publish": "publish/bin/smoke",
    "transcribe": "transcribe/bin/smoke",
    "webapp": "webapp/bin/smoke",
}
VERSION_FILES = (
    "assets/app/__init__.py",
    "mcp/version.py",
    "publish/app/__init__.py",
    "transcribe/app/__init__.py",
    "webapp/app/__init__.py",
)


def job(name: str) -> str:
    match = re.search(rf"^  {name}:\n(.*?)(?=^  \S|\Z)", WORKFLOW, re.M | re.S)
    assert match is not None, name
    return match.group(1)


def test_the_tests_run_in_the_playwright_image_of_the_pin():
    pin = re.search(r"^playwright==(\S+)$", (ROOT / "requirements.txt").read_text(), re.M)
    image = re.search(
        r"^\s+image: mcr\.microsoft\.com/playwright/python:v(\S+)-noble$",
        job("test-assets"),
        re.M,
    )
    assert pin is not None
    assert image is not None
    assert image.group(1) == pin.group(1)


@pytest.mark.parametrize("name", ["publish", "transcribe", "webapp"])
def test_the_other_tests_run_in_the_base_image_of_their_service(name):
    dockerfile = (REPOSITORY / name / "Dockerfile").read_text(encoding="utf-8")
    base = re.search(r"^FROM (\S+)$", dockerfile, re.M)
    image = re.search(r"^\s+image: (\S+)$", job(f"test-{name}"), re.M)
    assert base is not None
    assert image is not None
    assert image.group(1) == base.group(1)


def test_the_frontend_is_tested_in_the_image_that_builds_it():
    dockerfile = (REPOSITORY / "webapp" / "Dockerfile").read_text(encoding="utf-8")
    base = re.search(r"^FROM (\S+) AS frontend$", dockerfile, re.M)
    image = re.search(r"^\s+image: (\S+)$", job("test-frontend"), re.M)
    assert base is not None
    assert image is not None
    assert image.group(1) == base.group(1)


def test_the_packages_of_the_frontend_come_from_its_lockfile_and_run_no_scripts():
    dockerfile = (REPOSITORY / "webapp" / "Dockerfile").read_text(encoding="utf-8")
    for steps in (dockerfile, job("test-frontend")):
        assert re.findall(r"npm (?:ci|install|i)\b.*", steps) == ["npm ci --ignore-scripts"]


@pytest.mark.parametrize(
    ("name", "folder"),
    [
        ("assets", "assets"),
        ("publish", "publish"),
        ("transcribe", "transcribe"),
        ("webapp", "webapp"),
        ("frontend", "webapp/frontend"),
    ],
)
def test_every_test_job_runs_in_its_folder(name, folder):
    assert re.search(rf"^        working-directory: {folder}$", job(f"test-{name}"), re.M)


def test_the_render_tests_must_not_be_skipped_in_ci():
    assert re.search(r"pytest .*--require-chromium", job("test-assets"))


def test_the_recording_tests_must_not_be_skipped_in_ci():
    assert re.search(r"pytest .*--require-ffmpeg", job("test-transcribe"))


def test_ruff_checks_the_mcp_folder_with_the_assets():
    steps = job("test-assets")
    for command in ("ruff check", "ruff format --check"):
        assert re.search(rf"{command} \. \.\./mcp$", steps, re.M), command


def test_every_action_is_pinned_by_commit():
    uses = re.findall(r"uses: (\S+)", WORKFLOW)
    assert uses
    for action in uses:
        assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", action), action


def test_no_image_is_tagged_latest():
    assert "latest" not in WORKFLOW


def test_only_the_release_writes_packages():
    assert WORKFLOW.count("packages: write") == 1
    assert "packages: write" in job("release")
    assert re.search(r"^permissions:\n  contents: read$", WORKFLOW, re.M)


def test_the_release_runs_on_tags_after_every_test_job():
    release = job("release")
    tests = re.findall(r"^  (test-\S+):$", WORKFLOW, re.M)
    assert tests == [
        "test-assets",
        "test-publish",
        "test-transcribe",
        "test-webapp",
        "test-frontend",
    ]
    assert "if: github.ref_type == 'tag'" in release
    assert f"    needs: [{', '.join(tests)}]\n" in release


def test_the_tag_has_to_name_the_version_of_every_service():
    release = job("release")
    assert f"for file in {' '.join(VERSION_FILES)}; do" in release
    assert 'GITHUB_REF_NAME}" != "v${version}"' in release


def test_every_service_has_the_same_version():
    versions = {}
    for file in VERSION_FILES:
        text = (REPOSITORY / file).read_text(encoding="utf-8")
        match = re.search(r'^__version__ = "(.*)"$', text, re.M)
        assert match is not None, file
        versions[file] = match.group(1)
    assert len(set(versions.values())) == 1, versions


def test_no_version_is_published_twice():
    release = job("release")
    assert f"for name in {' '.join(IMAGES)}; do" in release
    check = release.index('docker manifest inspect "${REGISTRY}/${name}:${VERSION}"')
    assert check < release.index("docker push")


@pytest.mark.parametrize("name", IMAGES)
def test_every_image_is_built_from_the_folder_of_its_service(name):
    assert re.search(rf"docker build -t contentgun-{name} {name}$", job("images"), re.M)
    tag = re.escape(f'"${{REGISTRY}}/{name}:${{VERSION}}"')
    assert re.search(rf"docker build --platform linux/amd64 -t {tag} {name}$", job("release"), re.M)


@pytest.mark.parametrize("name", IMAGES)
def test_every_image_names_this_repository_as_its_source(name):
    dockerfile = (REPOSITORY / name / "Dockerfile").read_text(encoding="utf-8")
    source = 'org.opencontainers.image.source="https://github.com/getcontentgun/cg-core"'
    assert f"\nLABEL {source}\n" in dockerfile


def test_every_image_is_smoke_tested_before_the_first_one_is_pushed():
    release = job("release")
    pushed = re.findall(r'docker push "\$\{REGISTRY\}/(\w+):\$\{VERSION\}"', release)
    assert pushed == list(IMAGES)
    first_push = release.index("docker push")
    for name in IMAGES:
        smoke = release.index(f'{SMOKE_TESTS[name]} "${{REGISTRY}}/{name}:${{VERSION}}"')
        assert smoke < first_push, name
        assert f"{SMOKE_TESTS[name]} contentgun-{name}\n" in job("images"), name
