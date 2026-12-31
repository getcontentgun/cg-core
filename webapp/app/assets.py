"""What the webapp asks contentgun-assets for. The reload after a change is in tenants_file.py."""

import httpx
from pydantic import BaseModel, ValidationError

from app.config import Settings
from app.errors import Refusal, as_sentence

CONNECT_TIMEOUT_S = 10.0
TIMEOUT_S = 15.0


class Bundle(BaseModel):
    """A bundle that a tenant can be given: one of its own, or one that comes with the service."""

    name: str
    builtin: bool
    templates: list[str]


class _Bundles(BaseModel):
    bundles: list[Bundle]


def new_client(
    config: Settings, timeout: float = TIMEOUT_S, transport: httpx.BaseTransport | None = None
) -> httpx.Client:
    return httpx.Client(
        transport=transport,
        base_url=config.assets_base_url,
        headers={"Authorization": f"Bearer {config.internal_key}"},
        timeout=httpx.Timeout(timeout, connect=CONNECT_TIMEOUT_S),
        trust_env=False,
    )


def said(response: httpx.Response) -> str:
    """What contentgun-assets says about an error, in its own words."""
    try:
        return as_sentence(str(response.json()["error"]))
    except (ValueError, KeyError, TypeError):
        return f"HTTP {response.status_code}."


def bundles_of(tenant: str, config: Settings) -> list[Bundle]:
    """Every bundle that the tenant can be given, also those that it does not see yet."""
    try:
        with new_client(config) as client:
            response = client.get(f"/v1/admin/tenants/{tenant}/bundles")
    except httpx.TimeoutException:
        raise Refusal("no_bundles", "contentgun-assets did not answer in time.") from None
    except httpx.HTTPError as exc:
        raise Refusal("no_bundles", f"contentgun-assets cannot be reached: {exc}.") from None
    if response.status_code != httpx.codes.OK:
        raise Refusal("no_bundles", f"contentgun-assets has no bundles. {said(response)}")
    try:
        return _Bundles.model_validate_json(response.content).bundles
    except ValidationError:
        raise Refusal("no_bundles", "contentgun-assets gave an unknown answer.") from None
