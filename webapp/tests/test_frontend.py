import pytest

from tests.conftest import running, settings_for


@pytest.fixture
def built(tmp_path):
    folder = tmp_path / "dist"
    (folder / "assets").mkdir(parents=True)
    (folder / "index.html").write_text("<!doctype html><title>ContentGun</title>")
    (folder / "logo.svg").write_text("<svg/>")
    (folder / "assets" / "index-abc123.js").write_text("export {}")
    (tmp_path / "secret.txt").write_text("secret")
    return folder


@pytest.mark.parametrize("path", ["/", "/customers", "/customers/acme/team", "/index.html"])
async def test_every_page_is_the_same_file(config, built, path):
    async with running(config, frontend=built) as client:
        response = await client.get(path)
    assert (response.status_code, response.text) == (200, (built / "index.html").read_text())
    assert response.headers["Content-Type"].startswith("text/html")
    # Whoever comes back after a release has to get the page that names the new files.
    assert response.headers["Cache-Control"] == "no-cache"


async def test_nothing_comes_from_another_server_and_nobody_frames_the_page(config, built):
    async with running(config, frontend=built) as client:
        response = await client.get("/")
    policy = dict(
        rule.split(" ", 1) for rule in response.headers["Content-Security-Policy"].split("; ")
    )
    assert policy["default-src"] == policy["frame-ancestors"] == policy["base-uri"] == "'none'"
    assert set(policy.values()) == {"'none'", "'self'"}
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Referrer-Policy"] == "no-referrer"


async def test_the_video_may_come_from_where_the_setting_says(tmp_path, config, built):
    video = "https://media.contentgun.example:8443/help/setup.mp4"
    async with running(settings_for(tmp_path, help_video_url=video), frontend=built) as client:
        response = await client.get("/")
    policy = response.headers["Content-Security-Policy"]
    assert "media-src 'self' https://media.contentgun.example:8443; " in policy
    assert policy.count("https://") == 1


async def test_a_file_with_a_hash_in_its_name_is_kept(config, built):
    async with running(config, frontend=built) as client:
        script = await client.get("/assets/index-abc123.js")
        logo = await client.get("/logo.svg")
        gone = await client.get("/assets/index-old.js")
    assert script.headers["Cache-Control"] == "public, max-age=31536000, immutable"
    assert (logo.text, logo.headers["Cache-Control"]) == ("<svg/>", "no-cache")
    assert "Content-Security-Policy" not in logo.headers
    assert (gone.status_code, gone.json()) == (404, {"ok": False, "error": "Not found."})


async def test_only_the_folder_of_the_frontend_is_served(config, built):
    async with running(config, frontend=built) as client:
        for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/assets/..%2f..%2fsecret.txt"):
            assert "secret" not in (await client.get(path)).text


@pytest.mark.parametrize("method", ["GET", "POST", "PUT"])
async def test_an_unknown_route_of_the_api_is_no_page(config, built, method):
    async with running(config, frontend=built) as client:
        response = await client.request(method, "/api/nothing")
    assert (response.status_code, response.json()["error"]) == (404, "Not found.")
