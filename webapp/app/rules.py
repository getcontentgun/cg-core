"""What the name, an address and a domain of a tenant have to look like. Copied from
contentgun-assets and its MCP server, because no service imports from another; a test in
assets/tests compares them. Standard library only, so that this test can load the file alone."""

import re

NAME = re.compile(r"[a-z0-9][a-z0-9-]*")
NAME_RULE = "lowercase letters, digits and hyphens, starting with a letter or a digit"
HOST = r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+"
ADDRESS = re.compile(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@" + HOST)
DOMAIN = re.compile(HOST)
MAX_ADDRESS_LENGTH = 254


def normalize(value: str) -> str:
    return value.strip().lower()


def is_address(value: str) -> bool:
    """Whether the sign-in through claude.ai and the login of the webapp take an address."""
    return len(value) <= MAX_ADDRESS_LENGTH and ADDRESS.fullmatch(value) is not None


def mask(address: str) -> str:
    """An address as a log line may name it."""
    name, _, domain = address.partition("@")
    return f"{name[:1]}…@{domain}"
