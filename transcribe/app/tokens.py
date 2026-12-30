import base64
import hashlib
import hmac
import re
import secrets
import time
from dataclasses import dataclass

from app.errors import ApiError
from app.tenants import NAME

ID = re.compile(r"tr_[A-Za-z0-9_-]{24}")
SIGNATURE = re.compile(r"[A-Za-z0-9_-]{43}")
SECONDS = re.compile(r"[0-9]{1,12}")
CONTEXT = b"contentgun-transcribe signed urls v1"
UPLOAD_SECONDS = 15 * 60
INVALID = "The URL is not valid."


def new_id() -> str:
    return f"tr_{secrets.token_urlsafe(18)}"


@dataclass(frozen=True)
class Ticket:
    id: str
    token: str
    expires_at: int


@dataclass(frozen=True)
class Claim:
    tenant: str
    id: str
    expires_at: int


class Signer:
    """The signed URLs that let a caller without a key upload one recording and fetch its
    transcript: <tenant>.<id>.<expiry>.<signature>. The expiry bounds the upload only."""

    def __init__(self, secret: str):
        self._key = hmac.new(secret.encode("utf-8"), CONTEXT, hashlib.sha256).digest()

    def _signature(self, message: str) -> str:
        digest = hmac.new(self._key, message.encode("ascii"), hashlib.sha256).digest()
        return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")

    def issue(self, tenant: str) -> Ticket:
        job_id = new_id()
        expires = int(time.time()) + UPLOAD_SECONDS
        message = f"{tenant}.{job_id}.{expires}"
        return Ticket(job_id, f"{message}.{self._signature(message)}", expires)

    def check(self, token: str) -> Claim:
        """The tenant and the id a token names, once its signature is checked. Whether it may
        still upload is up to the caller."""
        parts = token.split(".")
        if len(parts) != 4:
            raise ApiError(403, INVALID)
        tenant, job_id, expires, signature = parts
        if not (
            NAME.fullmatch(tenant)
            and ID.fullmatch(job_id)
            and SECONDS.fullmatch(expires)
            and SIGNATURE.fullmatch(signature)
        ):
            raise ApiError(403, INVALID)
        expected = self._signature(f"{tenant}.{job_id}.{expires}")
        if not hmac.compare_digest(expected, signature):
            raise ApiError(403, INVALID)
        return Claim(tenant, job_id, int(expires))
