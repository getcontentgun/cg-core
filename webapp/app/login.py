"""The sign-ins that have begun: an address, then the code that went to it by mail. Taken from
login.py of contentgun-mcp, with the same limits. They are kept in memory: a restart ends them,
which costs nobody more than a new code."""

import hmac
import logging
import secrets
import threading
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from app.errors import Refusal
from app.rules import mask

logger = logging.getLogger(__name__)

LOGIN_SECONDS = 15 * 60
MAX_LOGINS = 2000
MAX_ATTEMPTS = 5
CODE_DIGITS = 6
REFERENCE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
REFERENCE_LENGTH = 4
DAY_SECONDS = 24 * 3600
ADDRESS_LIMITS = ((3, 15 * 60), (10, DAY_SECONDS))
GLOBAL_LIMIT = (30, 60)


@dataclass
class Login:
    """A sign-in. It has a code only if a mail with it goes out."""

    id: str
    address: str
    reference: str
    expires: float
    code: str | None = None
    attempts: int = 0


class Logins:
    def __init__(self, clock: Callable[[], float]):
        self._clock = clock
        self._lock = threading.Lock()
        self._pending: dict[str, Login] = {}
        self._sent: dict[str, deque[float]] = {}
        self._recent: deque[float] = deque()

    def start(self, address: str, *, allowed: bool) -> Login:
        """Begins a sign-in. One without a code, because the address may not sign in or too many
        codes went out, must look like any other to whoever has typed the address."""
        with self._lock:
            now = self._clock()
            self._sweep(now)
            if len(self._pending) >= MAX_LOGINS:
                self._evict()
            login = Login(
                id=secrets.token_urlsafe(24),
                address=address,
                reference="".join(
                    secrets.choice(REFERENCE_ALPHABET) for _ in range(REFERENCE_LENGTH)
                ),
                expires=now + LOGIN_SECONDS,
            )
            if allowed and self._may_send(address, now):
                login.code = "".join(secrets.choice("0123456789") for _ in range(CODE_DIGITS))
            self._pending[login.id] = login
            return login

    def check(self, login_id: str, typed: str) -> str:
        """The address that a code belongs to. A code works once."""
        with self._lock:
            login = self._pending.get(login_id)
            if login is None or login.expires <= self._clock():
                raise Refusal("login_expired", "This sign-in has expired. Start a new one.")
            login.attempts += 1
            candidate = "".join(typed.split()).replace("-", "")
            # A sign-in without a mail compares against a value no typed code can match, so it
            # behaves exactly like a wrong code.
            expected = login.code or "-" * CODE_DIGITS
            if hmac.compare_digest(candidate.encode(), expected.encode()):
                del self._pending[login.id]
                return login.address
            left = MAX_ATTEMPTS - login.attempts
            if not left:
                del self._pending[login.id]
                raise Refusal("login_locked", "Too many wrong codes. Start a new sign-in.")
            raise Refusal("invalid_code", "The code is not right.", attempts_left=left)

    def _sweep(self, now: float) -> None:
        for login in [login for login in self._pending.values() if login.expires <= now]:
            del self._pending[login.id]
        for address in [
            address for address, times in self._sent.items() if times[-1] <= now - DAY_SECONDS
        ]:
            del self._sent[address]

    def _evict(self) -> None:
        """Drops the oldest sign-in, one without a code if there is any."""
        oldest = next(iter(self._pending))
        without = (login.id for login in self._pending.values() if login.code is None)
        del self._pending[next(without, oldest)]

    def _may_send(self, address: str, now: float) -> bool:
        """Whether a code may go out to an address, which then counts against the limits."""
        count, window = GLOBAL_LIMIT
        while self._recent and self._recent[0] <= now - window:
            self._recent.popleft()
        times = self._sent.get(address, deque())
        while times and times[0] <= now - DAY_SECONDS:
            times.popleft()
        reason = None
        if len(self._recent) >= count:
            reason = "too many codes went out for all addresses"
        elif any(
            sum(moment > now - window for moment in times) >= count
            for count, window in ADDRESS_LIMITS
        ):
            reason = "too many codes went out for this address"
        if reason is not None:
            logger.warning("Held back a sign-in code for %s: %s.", mask(address), reason)
            return False
        times.append(now)
        self._sent[address] = times
        self._recent.append(now)
        return True
