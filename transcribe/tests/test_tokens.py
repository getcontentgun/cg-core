import pytest

from app import tokens
from app.errors import ApiError
from app.tokens import Signer

SECRET = "internal-key-of-the-test-suite-0123456789"


def test_a_token_names_its_tenant_and_id():
    signer = Signer(SECRET)
    ticket = signer.issue("acme")
    claim = signer.check(ticket.token)
    assert (claim.tenant, claim.id, claim.expires_at) == ("acme", ticket.id, ticket.expires_at)
    assert tokens.ID.fullmatch(ticket.id)


@pytest.mark.parametrize(
    "change",
    [
        lambda token: token.replace("acme", "evil", 1),
        lambda token: token[:-1] + ("A" if token[-1] != "A" else "B"),
        lambda token: token.rsplit(".", 1)[0],
        lambda token: "x" + token,
    ],
)
def test_a_changed_token_is_refused(change):
    token = Signer(SECRET).issue("acme").token
    with pytest.raises(ApiError) as raised:
        Signer(SECRET).check(change(token))
    assert raised.value.status_code == 403


def test_a_token_of_another_key_is_refused():
    token = Signer(SECRET).issue("acme").token
    with pytest.raises(ApiError):
        Signer(SECRET + "x").check(token)
