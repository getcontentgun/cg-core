import hashlib
import logging
import re
import sqlite3
from contextlib import closing
from dataclasses import replace

import pytest

from app import login as login_module
from app import tenants
from app.store import User
from tests.conftest import (
    ACME,
    ADMIN,
    CONTACT,
    NOW,
    SOLO,
    USER,
    Clock,
    running,
    settings_for,
    sign_in,
    signed_in,
    tenant_of,
)

DAY = 24 * 3600
COOKIE = "__Host-session"
# What takes the access of USER away.
ENDS = {
    "locked": lambda: tenants.lock("acme", now=NOW),
    "removed": lambda: tenants.remove_user("acme", USER),
    "moved": lambda: tenants.change_user("acme", USER, new_email="ada@new.example"),
    "deleted": lambda: tenants.remove("acme"),
}


def me(email, name="", *, is_admin=False, tenant=None):
    """What the pages learn about somebody who has signed in."""
    return {
        "email": email,
        "name": name,
        "is_admin": is_admin,
        "tenant": tenant,
        "contact": CONTACT,
        "help_video": None,
    }


async def start(client, email=ADMIN):
    return await client.post("/api/login", json={"email": email})


async def finish(client, started, code):
    return await client.post("/api/login/code", json={"id": started.json()["id"], "code": code})


def wrong(code):
    return "00000000" if code != "00000000" else "11111111"


def sessions_of(store):
    with closing(sqlite3.connect(store.path)) as db:
        return db.execute("SELECT * FROM sessions").fetchall()


async def test_an_admin_signs_in_with_the_code_from_the_mail(config, store, outbox):
    async with running(config, clock=Clock()) as client:
        before = await client.get("/api/me")
        started = await start(client, "  Admin@ContentGun.example ")
        (login,) = outbox
        finished = await finish(client, started, f"{login.code[:4]} {login.code[4:]}")
        after = await client.get("/api/me")
    assert (before.status_code, before.json()["error"]) == (401, "Unauthorized.")
    assert started.json() == {"id": login.id, "reference": login.reference}
    assert re.fullmatch(r"\d{8}", login.code) and re.fullmatch(r"[A-Z2-9]{4}", login.reference)
    assert finished.json() == after.json() == me(ADMIN, is_admin=True)
    assert after.headers["Cache-Control"] == "no-store"

    name, _, rest = finished.headers["Set-Cookie"].partition("=")
    token, *attributes = rest.split("; ")
    assert name == COOKIE
    assert set(attributes) == {"HttpOnly", "Max-Age=2592000", "Path=/", "SameSite=lax", "Secure"}
    assert sessions_of(store) == [
        (hashlib.sha256(token.encode()).hexdigest(), ADMIN, NOW, NOW + 30 * DAY)
    ]


async def test_a_user_signs_in_and_learns_what_their_tenant_has(config, filled, outbox):
    filled.unlock("solo")
    async with running(config, clock=Clock()) as client:
        await sign_in(client, outbox, " Team@Acme.example ")
        acme = await client.get("/api/me")
        await sign_in(client, outbox, "team@studio.example")
        studio = await client.get("/api/me")
    assert acme.json() == me(
        USER,
        "Ada Acme",
        tenant={
            "name": "acme",
            "company": "Acme GmbH",
            "role": "owner",
            "plan": "Corporate",
            "has_api": True,
            "has_bundles": True,
        },
    )
    assert studio.json()["tenant"] == {
        "name": "studio",
        "company": "",
        "role": "owner",
        "plan": None,
        "has_api": False,
        "has_bundles": False,
    }


async def test_an_admin_can_be_a_user_as_well(config, store, outbox):
    store.add_tenant(replace(tenant_of("studio"), users=(User(ADMIN, "Kim Admin", "owner", NOW),)))
    async with signed_in(config, outbox) as client:
        seen = (await client.get("/api/me")).json()
    assert (seen["is_admin"], seen["name"], seen["tenant"]["name"]) == (True, "Kim Admin", "studio")


async def test_the_pages_learn_where_the_video_is(tmp_path, config, outbox):
    video = "https://app.contentgun.example/media/setup.mp4"
    async with signed_in(settings_for(tmp_path, help_video_url=f" {video} "), outbox) as client:
        assert (await client.get("/api/me")).json()["help_video"] == video


async def test_an_address_that_may_not_sign_in_sees_the_same(config, store, outbox):
    store.add_tenant(ACME)
    store.add_tenant(SOLO)
    answers = []
    async with running(config, clock=Clock()) as client:
        # A user of a locked tenant, somebody at a domain, nobody, and an admin who gets no more
        # codes.
        for email in ("team@solo.example", "new@acme.example", "nobody@studio.example"):
            answers.append(await start(client, email))
        assert outbox == []
        for _ in range(3):
            await start(client)
        answers.append(held_back := await start(client))
        assert len(outbox) == 3
        checked = [await finish(client, answer, "12345678") for answer in answers]
        dashes = await finish(client, held_back, "--------")
    assert {answer.status_code for answer in answers} == {200}
    assert {tuple(answer.json()) for answer in answers} == {("id", "reference")}
    assert {len(answer.content) for answer in answers} == {len(answers[0].content)}
    assert {(answer.status_code, answer.json()["attempts_left"]) for answer in checked} == {
        (400, 4)
    }
    assert dashes.json()["code"] == "invalid_code"


async def test_what_is_no_address_is_refused(config, outbox):
    async with running(config) as client:
        answers = [await start(client, email) for email in ("admin", "a" * 300, "")]
    assert [answer.status_code for answer in answers] == [400, 400, 400]
    assert answers[0].json()["code"] == "invalid_email"
    assert outbox == []


async def test_a_code_works_once_and_for_a_quarter_of_an_hour(config, outbox):
    clock = Clock()
    async with running(config, clock=clock) as client:
        first = await start(client)
        assert (await finish(client, first, outbox[0].code)).status_code == 200
        used = await finish(client, first, outbox[0].code)
        second = await start(client)
        clock.advance(15 * 60)
        expired = await finish(client, second, outbox[1].code)
        unknown = await finish(client, second, "")
    for answer in (used, expired, unknown):
        assert (answer.status_code, answer.json()["code"]) == (410, "login_expired")


async def test_five_wrong_codes_end_a_sign_in(config, outbox):
    async with running(config, clock=Clock()) as client:
        started = await start(client)
        code = outbox[0].code
        answers = [await finish(client, started, wrong(code)) for _ in range(5)]
        late = await finish(client, started, code)
        me = await client.get("/api/me")
    assert [answer.status_code for answer in answers] == [400, 400, 400, 400, 429]
    assert [answer.json().get("attempts_left") for answer in answers] == [4, 3, 2, 1, None]
    assert answers[4].json()["code"] == "login_locked"
    assert (late.status_code, me.status_code) == (410, 401)


async def test_an_address_gets_three_codes_in_a_quarter_of_an_hour_and_ten_a_day(
    config, outbox, caplog
):
    clock = Clock()
    async with running(config, clock=clock) as client:
        counts = []
        for _ in range(5):
            for _ in range(4):
                await start(client)
            counts.append(len(outbox))
            clock.advance(15 * 60)
        clock.advance(DAY)
        await start(client)
    assert (counts, len(outbox)) == ([3, 6, 9, 10, 10], 11)
    assert "Held back a sign-in code for a…@contentgun.example: too many codes" in caplog.text


async def test_thirty_codes_a_minute_go_out_to_all_addresses(tmp_path, config, outbox):
    admins = [f"admin{number}@contentgun.example" for number in range(32)]
    clock = Clock()
    async with running(
        settings_for(tmp_path, admin_emails=",".join(admins)), clock=clock
    ) as client:
        for email in admins[:31]:
            await start(client, email)
        assert len(outbox) == 30
        clock.advance(60)
        await start(client, admins[31])
        # Who was held back once must not keep the next sign-in from starting.
        await start(client, admins[30])
    assert [login.address for login in outbox[30:]] == [admins[31], admins[30]]


async def test_too_many_sign_ins_push_out_the_ones_without_a_code(config, outbox, monkeypatch):
    monkeypatch.setattr(login_module, "MAX_LOGINS", 3)
    async with running(config, clock=Clock()) as client:
        mine = await start(client)
        for number in range(5):
            await start(client, f"nobody{number}@studio.example")
        assert (await finish(client, mine, outbox[0].code)).status_code == 200


async def test_a_session_ends_after_thirty_days(config, store, outbox):
    clock = Clock()
    async with running(config, clock=clock) as client:
        await sign_in(client, outbox)
        clock.advance(30 * DAY - 1)
        assert (await client.get("/api/me")).status_code == 200
        clock.advance(1)
        assert (await client.get("/api/me")).status_code == 401
        await sign_in(client, outbox)
    assert len(sessions_of(store)) == 1


async def test_a_session_that_was_ended_is_of_no_use_to_whoever_kept_the_cookie(config, outbox):
    async with running(config, clock=Clock()) as client:
        await sign_in(client, outbox)
        kept = client.cookies[COOKIE]
        ended = await client.post("/api/logout")
        assert COOKIE not in client.cookies
        with_the_cookie = await client.get("/api/me", headers={"Cookie": f"{COOKIE}={kept}"})
    assert (ended.status_code, with_the_cookie.status_code) == (200, 401)


async def test_who_is_no_admin_any_more_is_signed_out_by_the_next_start(
    tmp_path, config, store, outbox
):
    async with signed_in(config, outbox) as client:
        cookies = client.cookies
    others = settings_for(tmp_path, admin_emails="other@contentgun.example")
    async with running(others, clock=Clock()) as client:
        client.cookies = cookies
        assert sessions_of(store) == []
        assert (await client.get("/api/me")).status_code == 401


@pytest.mark.parametrize("name", ENDS)
async def test_who_loses_the_access_is_signed_out_for_good(config, filled, outbox, name):
    async with running(config, clock=Clock()) as client:
        for email in (ADMIN, "max@acme.example", USER):
            await sign_in(client, outbox, email)
        assert (await client.get("/api/me")).status_code == 200
        tenants.make(ENDS[name](), filled, config)
        assert (await client.get("/api/me")).status_code == 401
    left = {row[1] for row in sessions_of(filled)}
    assert left == ({ADMIN, "max@acme.example"} if name in ("removed", "moved") else {ADMIN})


@pytest.mark.parametrize("name", ENDS)
async def test_a_code_opens_nothing_once_the_access_is_gone(config, filled, outbox, name):
    async with running(config, clock=Clock()) as client:
        started = await start(client, USER)
        tenants.make(ENDS[name](), filled, config)
        finished = await finish(client, started, outbox[0].code)
    assert (finished.status_code, finished.json()["code"]) == (410, "login_expired")
    assert "Set-Cookie" not in finished.headers


async def test_a_user_changes_the_own_name_and_nothing_else(config, filled, assets, outbox):
    async with signed_in(config, outbox, USER) as client:
        renamed = await client.put("/api/me", json={"name": " Ada Miller "})
        refused = [
            await client.put("/api/me", json=body)
            for body in ({"name": "  "}, {"name": "Ada", "email": "ada@new.example"}, {})
        ]
        assert (await client.get("/api/me")).json() == renamed.json()
    assert (renamed.status_code, renamed.json()["name"]) == (200, "Ada Miller")
    assert [answer.status_code for answer in refused] == [400, 400, 400]
    ada, kim = ACME.users
    assert filled.tenant("acme").users == (replace(ada, name="Ada Miller"), kim)
    assert assets.loaded == []


@pytest.mark.parametrize(
    "origin", ["https://files.contentgun.example", "https://evil.example", "null", ""]
)
async def test_nothing_changes_for_the_page_of_another_host(config, outbox, origin):
    async with running(config, clock=Clock()) as client:
        await sign_in(client, outbox)
        client.headers["Origin"] = origin
        for path in ("/api/login", "/api/login/code", "/api/logout", "/api/tenants/acme/key"):
            response = await client.post(path, json={})
            assert (response.status_code, response.json()["error"]) == (
                403,
                "This request comes from another site.",
            )
        assert (await client.get("/api/me")).status_code == 200


async def test_a_form_of_another_site_is_no_json(config, outbox):
    async with running(config) as client:
        response = await client.post(
            "/api/login",
            content=f'{{"email": "{ADMIN}"}}',
            headers={"Content-Type": "text/plain"},
        )
    assert (response.status_code, outbox) == (400, [])


async def test_a_browser_keeps_the_cookie_of_a_local_service(config, outbox):
    async with running(config, clock=Clock()) as client:
        client.base_url = "http://127.0.0.1:5173"
        client.headers["Origin"] = "http://127.0.0.1:5173"
        started = await start(client)
        finished = await finish(client, started, outbox[0].code)
        assert finished.headers["Set-Cookie"].startswith("session=")
        assert "Secure" not in finished.headers["Set-Cookie"]
        assert (await client.get("/api/me")).json() == me(ADMIN, is_admin=True)


async def test_the_log_names_nobody_in_full(config, caplog):
    caplog.set_level(logging.INFO)
    async with running(config) as client:
        started = await start(client)
        code = re.search(r"The code for the sign-in \w{4} is (\d{8})\.", caplog.text).group(1)
        await finish(client, started, code)
        await start(client, "nobody@studio.example")
    assert "a…@contentgun.example has signed in." in caplog.text
    assert ADMIN not in caplog.text and "studio.example" not in caplog.text
