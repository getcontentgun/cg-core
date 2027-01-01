"""Stripe's API, as thin as the webapp needs it: a request, what Stripe says about one that it
refuses, and the signature of its messages. What the webapp wants from Stripe is in payments.py."""

import hashlib
import hmac
import json
import logging
import re
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Any

import httpx

from app.config import Settings
from app.errors import Refusal, as_sentence

# It logs the address of every request, and those have the numbers of the customers in them.
logging.getLogger("httpx").setLevel(logging.WARNING)

BASE_URL = "https://api.stripe.com/v1/"
# Stripe takes and gives everything in the shape of this version, whatever the account is set to.
VERSION = "2026-12-16.endive"
TIMEOUT_S = 20.0
CONNECT_TIMEOUT_S = 10.0
# Stripe signs a message anew whenever it sends it again, so only a copy of an old one is older.
MAX_AGE_S = 300

KEY = re.compile(r"(?:sk|rk)_(?:test|live)_\S+")

Answer = dict[str, Any]


class Declined(Refusal):
    """What Stripe does not do, in its own words. reason is the code it has for that."""

    def __init__(self, reason: str, message: str):
        super().__init__("stripe_refused", message)
        self.reason = reason


def new_client(config: Settings, transport: httpx.BaseTransport | None = None) -> httpx.Client:
    return httpx.Client(
        transport=transport,
        base_url=BASE_URL,
        headers={
            "Authorization": f"Bearer {config.stripe_secret_key}",
            "Stripe-Version": VERSION,
        },
        timeout=httpx.Timeout(TIMEOUT_S, connect=CONNECT_TIMEOUT_S),
        trust_env=False,
    )


def form_of(values: Mapping[str, Any]) -> dict[str, str]:
    """Nested values the way Stripe takes them, a[b] and a[0][b]. None is left out, and an empty
    string takes away what was there."""
    form: dict[str, str] = {}

    def put(name: str, value: Any) -> None:
        if isinstance(value, Mapping):
            for key, inner in value.items():
                put(f"{name}[{key}]", inner)
        elif isinstance(value, list):
            for position, inner in enumerate(value):
                put(f"{name}[{position}]", inner)
        elif isinstance(value, bool):
            form[name] = str(value).lower()
        elif value is not None:
            form[name] = str(value)

    for name, value in values.items():
        put(name, value)
    return form


class Stripe:
    def __init__(self, client: httpx.Client):
        self._client = client

    def get(self, path: str, **values: Any) -> Answer:
        return self._ask("GET", path, params=form_of(values))

    def post(self, path: str, **values: Any) -> Answer:
        # With the key, Stripe does only once what it is asked for twice.
        headers = {"Idempotency-Key": str(uuid.uuid4())}
        return self._ask("POST", path, data=form_of(values), headers=headers)

    def delete(self, path: str) -> Answer:
        return self._ask("DELETE", path)

    def _ask(self, method: str, path: str, **content: Any) -> Answer:
        """What Stripe answers. A request whose answer gets lost goes out once more."""
        try:
            try:
                response = self._client.request(method, path, **content)
            except httpx.TransportError:
                response = self._client.request(method, path, **content)
        except httpx.TimeoutException:
            raise Refusal("no_stripe", "Stripe did not answer in time.") from None
        except httpx.TransportError as exc:
            raise Refusal("no_stripe", f"Stripe cannot be reached: {exc}.") from None
        return _checked(response)


def _checked(response: httpx.Response) -> Answer:
    try:
        body = response.json()
        error = {} if response.is_success else body["error"]
        message = error.get("message") or f"HTTP {response.status_code}"
    except (ValueError, KeyError, TypeError, AttributeError):
        raise Refusal(
            "no_stripe", f"Stripe gave an unknown answer: HTTP {response.status_code}."
        ) from None
    if response.is_success:
        return body
    if response.status_code == httpx.codes.UNAUTHORIZED:
        raise Declined("unauthorized", "Stripe does not know the key in STRIPE_SECRET_KEY.")
    # What Stripe says about a key has most of it blacked out, but not all.
    message = f"Stripe says: {as_sentence(KEY.sub('the key', message))}"
    if response.status_code == httpx.codes.TOO_MANY_REQUESTS or response.is_server_error:
        raise Refusal("no_stripe", message)
    raise Declined(error.get("code") or "", message)


@contextmanager
def connect(config: Settings) -> Iterator[Stripe]:
    with new_client(config) as client:
        yield Stripe(client)


def verified(content: bytes, signature: str, secret: str, now: float) -> Answer:
    """A message that Stripe has sent, once its signature proves that. While the secret is being
    replaced there are several signatures, one for each."""
    parts = [part.strip().partition("=") for part in signature.split(",")]
    sent = next((value for name, _, value in parts if name == "t"), "")
    signed = f"{sent}.".encode() + content
    expected = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest().encode()
    given = [value.encode() for name, _, value in parts if name == "v1"]
    if not any(hmac.compare_digest(expected, one) for one in given):
        raise Refusal("invalid_signature", "This message does not have the signature of Stripe.")
    if now - int(sent) > MAX_AGE_S:
        raise Refusal("invalid_signature", "This message of Stripe is too old.")
    return json.loads(content)
