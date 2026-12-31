import { screen, within } from "@testing-library/react";
import { expect, it } from "vitest";
import type { NewKey } from "../api/schema";
import { ACME, user as userOf } from "./samples";
import { open, refused } from "./server";

const KEY = "0123456789abcdef".repeat(4);
const FRESH: NewKey = {
  tenant: {
    ...ACME,
    name: "neue-firma",
    company: "Neue Firma GmbH",
    status: "no bundle",
    users: [userOf("alex@neue-firma.example", "Alex Beispiel")],
  },
  key: KEY,
};

const section = (title: string) =>
  within(screen.getByRole("heading", { name: title, level: 2 }).parentElement as HTMLElement);

async function openForm(answer: unknown = FRESH) {
  const opened = await open("/new-customer", { "POST /api/tenants": answer });
  await screen.findByRole("heading", { name: "Firma" });
  return opened;
}

type User = Awaited<ReturnType<typeof open>>["user"];

async function fillIn(user: User) {
  await user.type(section("Firma").getByLabelText("Name"), "Neue Firma GmbH");
  await user.type(section("Erster Owner").getByLabelText("Name"), "Alex Beispiel");
  await user.type(section("Erster Owner").getByLabelText("E-Mail"), "alex@neue-firma.example");
}

const submit = (user: User) => user.click(screen.getByRole("button", { name: "Kunde anlegen" }));

it("adds a customer with what its plan says, and shows the key once", async () => {
  const { user, sent } = await openForm();
  await fillIn(user);
  expect(section("Firma").getByLabelText("Kürzel")).toHaveValue("neue-firma");
  expect(screen.getByText("Corporate, 149 € im Monat, zzgl. MwSt.")).toBeVisible();
  await submit(user);
  expect(await screen.findByText(KEY)).toBeVisible();
  expect(screen.getByText("bin/onboard neue-firma alex@neue-firma.example")).toBeVisible();
  expect(screen.getByText(/Alex Beispiel kann sich am Connector anmelden/)).toBeVisible();
  expect(sent).toEqual([
    {
      route: "POST /api/tenants",
      body: {
        name: "neue-firma",
        company: "Neue Firma GmbH",
        owner_name: "Alex Beispiel",
        owner_email: "alex@neue-firma.example",
        agreement: {
          plan: "corporate",
          period: "month",
          price_cents: 14900,
          starts_on: "2027-01-15",
          free_months: 0,
          ends_on: null,
        },
        modules: ["publish", "transcribe", "api"],
      },
    },
  ]);
});

it("takes a discount and modules that the plan does not have", async () => {
  const { user, sent } = await openForm({ ...FRESH, key: null });
  await fillIn(user);
  await user.click(screen.getByRole("switch", { name: "Transcribe" }));
  await user.click(screen.getByRole("radio", { name: /Creative/ }));
  expect(screen.queryByText("Weicht vom Plan ab.")).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Jährlich" }));
  const price = screen.getByLabelText("Preis im Jahr, netto in €");
  expect(price).toHaveValue("290");
  await user.clear(price);
  await user.type(price, "249,50");
  await user.click(screen.getByRole("switch", { name: "API" }));
  expect(screen.getByRole("switch", { name: "API" })).toHaveAccessibleDescription(
    "Eigener API-Key für Workflows. Weicht vom Plan ab.",
  );
  expect(screen.getByText("Creative, 249,50 € im Jahr, zzgl. MwSt.")).toBeVisible();
  await submit(user);
  await screen.findByText(/ist angelegt/);
  expect(screen.queryByRole("heading", { name: "API-Key" })).not.toBeInTheDocument();
  expect(sent[0]?.body).toMatchObject({
    agreement: { plan: "creative", period: "year", price_cents: 24950 },
    modules: ["publish", "api"],
  });
});

it("says at the field why a short name does not go", async () => {
  const { user } = await openForm(refused(409, "name_taken"));
  await fillIn(user);
  const name = section("Firma").getByLabelText("Kürzel");
  await user.clear(name);
  await user.type(name, "acme");
  await submit(user);
  expect(await screen.findByText("Dieses Kürzel ist schon vergeben.")).toBeVisible();
  expect(name).toHaveFocus();
  expect(name).toHaveValue("acme");
  expect(screen.getByRole("button", { name: "Kunde anlegen" })).toBeEnabled();
});

it("names the customer that has an address already", async () => {
  const { user } = await openForm(refused(409, "email_taken", { tenant: "acme" }));
  await fillIn(user);
  await submit(user);
  expect(await screen.findByText("Diese Adresse gehört schon zum Kunden acme.")).toBeVisible();
});

it("sends nothing as long as something is missing or no price", async () => {
  const { user, sent } = await openForm();
  await submit(user);
  await fillIn(user);
  const price = screen.getByLabelText("Preis im Monat, netto in €");
  await user.clear(price);
  await user.type(price, "149.50");
  await submit(user);
  expect(sent).toEqual([]);
});
