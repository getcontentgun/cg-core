import logging
import uuid

import httpx
import pytest

from app.errors import Refusal
from app.stripe import VERSION, Declined, Stripe, form_of, new_client, verified
from tests.conftest import NOW, settings_for
from tests.fake_stripe import KEY, SECRET, message, signed

GONE = {"code": "resource_missing", "message": "No such customer: 'cus_1'"}


@pytest.fixture
def config(tmp_path):
    return settings_for(tmp_path, stripe_secret_key=KEY)


def asked(config, *answers):
    """A Stripe that gives these answers one after the other, and the requests it got."""
    left, requests = list(answers), []

    def answer(request):
        requests.append(request)
        following = left.pop(0)
        if isinstance(following, Exception):
            raise following
        return following

    return Stripe(new_client(config, httpx.MockTransport(answer))), requests


def refusal(status_code, **error):
    return httpx.Response(status_code, json={"error": error})


def test_nested_values_become_the_names_that_stripe_takes():
    values = {
        "items": [{"id": "si_1", "price": {"amount": 9900}}, {"id": "si_2"}],
        "tax": {"enabled": True, "forced": False},
        "line2": "",
        "trial_end": None,
    }
    assert form_of(values) == {
        "items[0][id]": "si_1",
        "items[0][price][amount]": "9900",
        "items[1][id]": "si_2",
        "tax[enabled]": "true",
        "tax[forced]": "false",
        "line2": "",
    }


def test_a_request_says_whose_it_is_and_in_which_version(config):
    api, requests = asked(config, *[httpx.Response(200, json={"id": "cus_1"})] * 3)
    assert api.get("customers/cus_1", expand=["tax"]) == {"id": "cus_1"}
    api.post("customers", name="Müller & Söhne", address={"line2": ""})
    api.delete("customers/cus_1")
    assert [(request.method, str(request.url)) for request in requests] == [
        ("GET", "https://api.stripe.com/v1/customers/cus_1?expand%5B0%5D=tax"),
        ("POST", "https://api.stripe.com/v1/customers"),
        ("DELETE", "https://api.stripe.com/v1/customers/cus_1"),
    ]
    assert requests[1].content == b"name=M%C3%BCller+%26+S%C3%B6hne&address%5Bline2%5D="
    for request in requests:
        assert request.headers["Authorization"] == f"Bearer {KEY}"
        assert request.headers["Stripe-Version"] == VERSION


def test_a_request_whose_answer_gets_lost_happens_only_once(config):
    lost = httpx.RemoteProtocolError("Server disconnected")
    api, requests = asked(config, lost, httpx.Response(200, json={"id": "cus_1"}))
    assert api.post("customers", name="Acme GmbH") == {"id": "cus_1"}
    first, second = [request.headers["Idempotency-Key"] for request in requests]
    assert first == second and uuid.UUID(first)
    assert requests[0].content == requests[1].content


@pytest.mark.parametrize(
    ("answers", "sentence"),
    [
        ([httpx.ReadTimeout("")] * 2, "Stripe did not answer in time."),
        ([httpx.ConnectError("refused")] * 2, "Stripe cannot be reached: refused."),
        ([refusal(500, message="Sorry")], "Stripe says: Sorry."),
        ([refusal(429, message="Too many requests")], "Stripe says: Too many requests."),
        ([httpx.Response(502, text="<html>")], "Stripe gave an unknown answer: HTTP 502."),
        ([httpx.Response(200, text="<html>")], "Stripe gave an unknown answer: HTTP 200."),
        ([httpx.Response(400, json=[])], "Stripe gave an unknown answer: HTTP 400."),
    ],
)
def test_a_stripe_without_an_answer_is_told_from_one_that_refuses(config, answers, sentence):
    api, _ = asked(config, *answers)
    with pytest.raises(Refusal) as caught:
        api.get("customers/cus_1")
    assert (caught.value.code, str(caught.value)) == ("no_stripe", sentence)


def test_what_stripe_refuses_has_its_words_and_its_code(config):
    api, _ = asked(config, refusal(404, **GONE), refusal(400, message="Nope."), refusal(402))
    found = []
    for _ in range(3):
        with pytest.raises(Declined) as caught:
            api.get("customers/cus_1")
        found.append((caught.value.code, caught.value.reason, str(caught.value)))
    assert found == [
        ("stripe_refused", "resource_missing", "Stripe says: No such customer: 'cus_1'."),
        ("stripe_refused", "", "Stripe says: Nope."),
        ("stripe_refused", "", "Stripe says: HTTP 402."),
    ]


def test_no_message_has_the_key_in_it(config):
    api, _ = asked(
        config,
        refusal(401, message="Invalid API Key provided: sk_test_*****uite"),
        refusal(403, message=f"The provided key '{KEY}' does not have access"),
    )
    with pytest.raises(Declined, match="^Stripe does not know the key in STRIPE_SECRET_KEY.$"):
        api.get("customers")
    with pytest.raises(Declined) as caught:
        api.get("customers")
    assert "sk_test_" not in str(caught.value)


def test_the_addresses_of_the_requests_stay_out_of_the_log(config, caplog):
    caplog.set_level(logging.INFO)
    api, _ = asked(config, httpx.Response(200, json={}))
    api.get("customers/cus_1")
    assert caplog.text == ""


def header_of(body, *secrets, now=NOW):
    """The signatures of a message, one for each secret."""
    headers = [signed(body, now, secret)["headers"]["Stripe-Signature"] for secret in secrets]
    return ",".join([headers[0], *(header.partition(",")[2] for header in headers[1:])])


def test_a_message_counts_with_the_signature_of_stripe():
    body = message("invoice.paid", "cus_1")
    content = signed(body, NOW)["content"]
    assert verified(content, header_of(body, SECRET), SECRET, NOW + 300) == body
    while_it_changes = header_of(body, "whsec_old", SECRET)
    assert verified(content, while_it_changes, SECRET, NOW) == body


@pytest.mark.parametrize(
    "changes",
    [
        {"content": b'{"type":"invoice.paid","data":{"object":{"customer":"cus_2"}}}'},
        {"signature": ""},
        {"signature": f"t={NOW}"},
        {"signature": f"t={NOW},v1=,v1=ä"},
        {"signature": header_of(message("invoice.paid", "cus_1"), "whsec_other")},
        {"signature": header_of(message("invoice.paid", "cus_1"), SECRET).replace("v1", "v0")},
        {
            "signature": header_of(message("invoice.paid", "cus_1"), SECRET).replace(
                f"t={NOW}", f"t={NOW + 300}"
            )
        },
        {"secret": ""},
        {"now": NOW + 301},
    ],
)
def test_any_other_message_is_refused(changes):
    body = message("invoice.paid", "cus_1")
    values = {
        "content": signed(body, NOW)["content"],
        "signature": header_of(body, SECRET),
        "secret": SECRET,
        "now": NOW,
    }
    with pytest.raises(Refusal) as caught:
        verified(**(values | changes))
    assert caught.value.code == "invalid_signature"
