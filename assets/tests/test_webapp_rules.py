import importlib.util
from pathlib import Path

import pytest

import accounts
from app import templating, tenants

FILE = Path(__file__).resolve().parents[2] / "webapp" / "app" / "rules.py"


@pytest.fixture(scope="module")
def rules():
    # By its path, because the package of the webapp is called app as well.
    spec = importlib.util.spec_from_file_location("webapp_rules", FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_webapp_and_the_service_take_the_same_names_and_domains(rules):
    assert rules.NAME.pattern == templating.NAME.pattern
    assert rules.NAME_RULE == templating.NAME_RULE
    assert rules.DOMAIN.pattern == tenants.DOMAIN.pattern


def test_the_webapp_and_the_remote_server_take_the_same_addresses(rules):
    assert rules.ADDRESS.pattern == accounts.ADDRESS.pattern
    assert rules.DOMAIN.pattern == accounts.DOMAIN.pattern
    assert rules.MAX_ADDRESS_LENGTH == accounts.MAX_ADDRESS_LENGTH


@pytest.mark.parametrize(
    "address", ["team@acme.example", "a@localhost", "ä@acme.example", f"{'a' * 250}@acme.example"]
)
def test_both_treat_an_address_alike(rules, address):
    assert rules.is_address(address) is accounts.is_address(address)
    assert rules.mask(address) == accounts.mask(address)
    assert rules.normalize(f" {address.upper()} ") == accounts.normalize(f" {address.upper()} ")
