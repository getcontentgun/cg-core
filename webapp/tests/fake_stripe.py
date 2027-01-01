"""The Stripe behind the webapp, as far as the webapp uses it. It does what a sandbox did on
2027-01-01, which is not always what the reference says."""

import calendar
import hashlib
import hmac
import json
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qsl

import httpx

from app.stripe import VERSION

KEY = "sk_test_suite"
LIVE_KEY = "sk_live_suite"
SECRET = "whsec_suite"

Values = dict[str, Any]


def utc(text: str) -> int:
    """A time such as 2027-03-01 12:00, in seconds."""
    return int(datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=UTC).timestamp())


def after(seconds: int, interval: str) -> int:
    """A month or a year later, on the same day of the month in UTC."""
    start = datetime.fromtimestamp(seconds, UTC)
    months = start.year * 12 + start.month - 1 + (1 if interval == "month" else 12)
    year, month = divmod(months, 12)
    day = min(start.day, calendar.monthrange(year, month + 1)[1])
    return int(start.replace(year=year, month=month + 1, day=day).timestamp())


def nested(form: str) -> Values:
    """What a form says: a[0][b]=c is {"a": {"0": {"b": "c"}}}."""
    values: Values = {}
    for name, value in parse_qsl(form, keep_blank_values=True):
        *outer, last = name.replace("]", "").split("[")
        place = values
        for key in outer:
            place = place.setdefault(key, {})
        place[last] = value
    return values


def message(kind: str, customer: str | None, **changes: Any) -> Values:
    """What Stripe sends when something has happened to a customer."""
    about = {"object": {"customer": customer}}
    return {"object": "event", "type": kind, "livemode": False, "data": about} | changes


def signed(body: Values, now: float, secret: str = SECRET) -> Values:
    """A message as a request, with the signature of Stripe."""
    content = json.dumps(body).encode()
    given = hmac.new(secret.encode(), f"{int(now)}.".encode() + content, hashlib.sha256)
    header = f"t={int(now)},v1={given.hexdigest()},v0=of-a-sandbox"
    return {"content": content, "headers": {"Stripe-Signature": header}}


class _Refused(Exception):
    def __init__(self, code: str | None, message: str, status_code: int = 400):
        self.answer = httpx.Response(
            status_code, json={"error": {"code": code, "message": message}}
        )


def _missing(what: str, number: str) -> _Refused:
    return _Refused("resource_missing", f"No such {what}: '{number}'", 404)


class FakeStripe:
    """Answers as Stripe does. asked has every request. instead has what to say to some of them, by
    how they begin, such as POST customers: a status with the error, or no answer at all."""

    def __init__(self, now: int):
        self.now = now
        self.key = KEY
        self.instead: dict[str, tuple[int, Values] | Exception] = {}
        self.asked: list[tuple[str, str, Values]] = []
        self.customers: dict[str, Values] = {}
        self.tax_ids: dict[str, dict[str, str]] = {}
        self.products: dict[str, Values] = {}
        self.links: dict[str, Values] = {}
        self.subscriptions: dict[str, Values] = {}
        self.invoices: list[Values] = []
        self._count = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.stripe.com"
        assert request.headers["Authorization"] == f"Bearer {self.key}"
        assert request.headers["Stripe-Version"] == VERSION
        sent = request.url.query if request.method == "GET" else request.content
        path, values = request.url.path.removeprefix("/v1/"), nested(sent.decode())
        self.asked.append((request.method, path, values))
        for beginning, answer in self.instead.items():
            if f"{request.method} {path}".startswith(beginning):
                if isinstance(answer, Exception):
                    raise answer
                return httpx.Response(answer[0], json={"error": answer[1]})
        try:
            return httpx.Response(200, json=self._answer(request.method, path.split("/"), values))
        except _Refused as refusal:
            return refusal.answer

    def changes(self) -> list[str]:
        """Every request that was to change something, without what it said."""
        return [f"{method} {path}" for method, path, _ in self.asked if method != "GET"]

    def _answer(self, method: str, path: list[str], values: Values) -> Values:
        match method, path:
            case "POST", ["customers"]:
                return self._new_customer(values)
            case "GET", ["customers", "search"]:
                name = values["query"].split("'")[3]
                return self._page(
                    one for one in self.customers.values() if one["metadata"] == {"tenant": name}
                )
            case "POST", ["customers", number]:
                customer = self._of(self.customers, "customer", number)
                self._check_place(values)
                customer.update(values)
                return customer
            case _, ["customers", number, "tax_ids", *rest]:
                self._of(self.customers, "customer", number)
                return self._tax_ids(method, self.tax_ids[number], values, *rest)
            case "GET", ["products", number]:
                return self._of(self.products, "product", number)
            case "POST", ["products"]:
                self.products[values["id"]] = values
                return values
            case "POST", ["checkout", "sessions"]:
                return self._new_link(values)
            case "GET", ["checkout", "sessions"]:
                self._of(self.customers, "customer", values["customer"])
                return self._page(
                    one
                    for one in self.links.values()
                    if (one["customer"], one["status"]) == (values["customer"], values["status"])
                )
            case "GET", ["checkout", "sessions", number]:
                return self._of(self.links, "checkout.session", number)
            case "POST", ["checkout", "sessions", number, "expire"]:
                link = self._of(self.links, "checkout.session", number)
                if link["status"] != "open":
                    raise _Refused(None, 'Only Checkout Sessions with a status in ["open"]')
                link["status"] = "expired"
                return link
            case "GET", ["subscriptions"]:
                return self._listed_subscriptions(values)
            case "POST", ["subscriptions", number]:
                return self._change(self._of(self.subscriptions, "subscription", number), values)
            case "DELETE", ["subscriptions", number]:
                subscription = self._of(self.subscriptions, "subscription", number)
                if subscription["status"] == "canceled":
                    raise _missing("subscription", number)
                subscription["status"] = "canceled"
                return subscription
            case "GET", ["invoices"]:
                found = [
                    one
                    for one in self.invoices
                    if (one["subscription"], one["status"])
                    == (values["subscription"], values["status"])
                ]
                return self._page(found[: int(values["limit"])])
        raise AssertionError(f"Nobody has told this Stripe what to do with {method} {path}.")

    def _number(self, kind: str) -> str:
        self._count += 1
        return f"{kind}_{self._count}"

    @staticmethod
    def _of(things: dict[str, Values], what: str, number: str) -> Values:
        if number not in things:
            raise _missing(what, number)
        return things[number]

    @staticmethod
    def _page(found: Any) -> Values:
        return {"object": "list", "data": list(found)}

    def _check_place(self, values: Values) -> None:
        if "address" in values:
            assert values["tax"] == {"validate_location": "immediately"}
            if values["address"]["postal_code"] == "00000":
                raise _Refused("customer_tax_location_invalid", "The location isn't recognized.")

    def _new_customer(self, values: Values) -> Values:
        self._check_place(values)
        given = values.pop("tax_id_data", {}).values()
        listed = {self._tax_id(one): one["value"] for one in given}
        number = self._number("cus")
        self.tax_ids[number] = listed
        self.customers[number] = {"id": number, **values}
        return self.customers[number]

    def _tax_id(self, values: Values) -> str:
        assert values["type"] == "eu_vat"
        if len(values["value"]) < 8:
            raise _Refused("tax_id_invalid", "Invalid value for eu_vat.")
        return self._number("txi")

    def _tax_ids(
        self, method: str, listed: dict[str, str], values: Values, number: str = ""
    ) -> Values:
        if method == "DELETE":
            del listed[number]
            return {"id": number, "deleted": True}
        if method == "POST":
            number = self._tax_id(values)
            listed[number] = values["value"]
            return {"id": number}
        return self._page(
            {"id": one, "type": "eu_vat", "value": value} for one, value in listed.items()
        )

    def _new_link(self, values: Values) -> Values:
        self._of(self.customers, "customer", values["customer"])
        item = values["line_items"]["0"]
        self._of(self.products, "product", item["price_data"]["product"])
        trial_end = values.get("subscription_data", {}).get("trial_end")
        if trial_end and int(trial_end) < self.now + 48 * 3600:
            raise _Refused(None, "The `trial_end` date has to be at least 2 days in the future.")
        number = self._number("cs")
        self.links[number] = {
            **values,
            "id": number,
            "status": "open",
            "url": f"https://checkout.stripe.example/{number}",
            "expires_at": self.now + 24 * 3600,
        }
        return self.links[number]

    def _listed_subscriptions(self, values: Values) -> Values:
        self._of(self.customers, "customer", values["customer"])
        assert (values["status"], values["expand"]) == ("all", {"0": "data.latest_invoice"})
        return self._page(
            one | {"latest_invoice": self.latest(one["id"])}
            for one in reversed(self.subscriptions.values())
            if one["customer"] == values["customer"]
        )

    def latest(self, subscription: str) -> Values | None:
        """The last invoice of a subscription."""
        found = (one for one in self.invoices if one["subscription"] == subscription)
        return next(found, None)

    def _invoice(self, subscription: Values, lines: list[tuple[int, int, int]], paid: bool) -> None:
        listed = [
            {"amount": amount, "period": {"start": start, "end": end}}
            for amount, start, end in lines
        ]
        invoice = {
            "subscription": subscription["id"],
            "status": "paid" if paid else "open",
            "last_finalization_error": None,
            "lines": {"data": listed},
        }
        self.invoices.insert(0, invoice)

    def _charge(self, subscription: Values, paid: bool, back: int = 0) -> None:
        """Begins a period. What is given back is for the rest of the one before."""
        item = subscription["items"]["data"][0]
        price, rest = item["price"], item.get("end", self.now)
        item["end"] = after(self.now, price["recurring"]["interval"])
        lines = [(-back, self.now, rest)] if back else []
        lines.append((price["unit_amount"], self.now, item["end"]))
        self._invoice(subscription, lines, paid)

    def pay(self, by: str = "card") -> Values:
        """Somebody enters a payment method on the open link. A card is charged at once, a direct
        debit is on its way for days."""
        (link,) = [one for one in self.links.values() if one["status"] == "open"]
        link["status"] = "complete"
        trial_end = link.get("subscription_data", {}).get("trial_end")
        number = self._number("sub")
        subscription = self.subscriptions[number] = {
            "id": number,
            "customer": link["customer"],
            "status": "trialing" if trial_end else "active",
            "cancel_at": None,
            "trial_end": trial_end and int(trial_end),
            "automatic_tax": {"enabled": link["automatic_tax"]["enabled"] == "true"},
            "items": {"data": [{"id": self._number("si")}]},
        }
        self._put_price(subscription, link["line_items"]["0"]["price_data"])
        if trial_end:
            self._invoice(subscription, [(0, self.now, int(trial_end))], paid=True)
        else:
            self._charge(subscription, paid=by == "card")
        return subscription

    def _put_price(self, subscription: Values, given: Values) -> None:
        assert (given["currency"], given["tax_behavior"]) == ("eur", "exclusive")
        self._of(self.products, "product", given["product"])
        subscription["items"]["data"][0]["price"] = {
            "product": given["product"],
            "unit_amount": int(given["unit_amount"]),
            "recurring": given["recurring"],
        }

    def _change(self, subscription: Values, values: Values) -> Values:
        trialing = subscription["status"] == "trialing"
        anchor = values.get("billing_cycle_anchor")
        if trialing and anchor:
            raise _Refused("subscription_update_trial_after_billing_cycle_anchor", "Trial end")
        if "items" in values:
            item, before = values["items"]["0"], subscription["items"]["data"][0]["price"]
            assert item["id"] == subscription["items"]["data"][0]["id"]
            assert values["proration_behavior"] == "create_prorations"
            self._put_price(subscription, item["price_data"])
            if anchor:
                assert anchor == {"type": "now"}
                self._charge(subscription, paid=True, back=before["unit_amount"])
        if "trial_end" in values:
            ends_now = values["trial_end"] == "now"
            subscription["trial_end"] = self.now if ends_now else int(values["trial_end"])
            if ends_now:
                subscription["status"] = "active"
                self._charge(subscription, paid=True)
        if "cancel_at" in values:
            assert values["proration_behavior"] == "none"
            over = int(values["cancel_at"]) if values["cancel_at"] else None
            if over is not None and over <= self.now:
                raise _Refused(None, "`cancel_at` can only be set to a date in the future.")
            subscription["cancel_at"] = over
        if "automatic_tax" in values:
            enabled = values["automatic_tax"]["enabled"] == "true"
            subscription["automatic_tax"] = {"enabled": enabled}
        return subscription
