import { screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { ACME, agreed, STUDIO, user as userOf } from "./samples";
import { open } from "./server";

const SOLO = {
  ...ACME,
  name: "solo",
  company: "Solo Kanal",
  status: "no bundle" as const,
  users: [userOf("kim@solo.example")],
  subscription: agreed({
    plan: "agency",
    period: "year",
    price_cents: 299000,
    starts_on: "2027-01-01",
    free_months: 1,
  }),
};
const LIST = { "GET /api/tenants": [STUDIO, SOLO, ACME] };

const rows = () =>
  screen
    .getAllByRole("row")
    .slice(1)
    .map((row) => [...row.children].map((cell) => cell.textContent?.replaceAll("\u00a0", " ")));

it("lists every customer with what is agreed", async () => {
  await open("/", LIST);
  await screen.findByRole("table");
  expect(rows()).toEqual([
    [
      "Acme GmbHacme",
      "Corporate",
      "149 € im Monatseit Dezember 2026",
      "maria@acme.example",
      "Aktiv",
    ],
    [
      "Solo Kanalsolo",
      "Agency",
      "2.990 € im Jahrerster Monat gratis",
      "kim@solo.example",
      "Bundle fehlt",
    ],
    ["studio", "Kein Plan", "", "team@studio.example", "Aktiv"],
  ]);
  expect(screen.getByRole("link", { name: "Acme GmbH" })).toHaveAttribute(
    "href",
    "/customers/acme",
  );
});

it("finds a customer by company, short name and every address", async () => {
  const { user } = await open("/customers", LIST);
  const search = await screen.findByRole("searchbox", { name: "Kunden suchen" });
  for (const [typed, found] of [
    ["KANAL", ["Solo Kanalsolo"]],
    ["studio", ["studio"]],
    ["jonas@", ["Acme GmbHacme"]],
    ["o", ["Acme GmbHacme", "Solo Kanalsolo", "studio"]],
  ] as const) {
    await user.clear(search);
    await user.type(search, typed);
    expect(rows().map(([name]) => name)).toEqual(found);
  }
  await user.type(search, "xyz");
  expect(screen.getByText("Kein Kunde passt dazu.")).toBeVisible();
});

it("says so when there is nobody yet", async () => {
  await open("/customers", { "GET /api/tenants": [] });
  expect(await screen.findByText("Es gibt noch keinen Kunden.")).toBeVisible();
});

it("tries again after a failure", async () => {
  const answers = [new Response("Bad gateway", { status: 502 }), [ACME]];
  const { user } = await open("/customers", { "GET /api/tenants": () => answers.shift() });
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("Das hat nicht geklappt.HTTP 502.");
  await user.click(screen.getByRole("button", { name: "Noch einmal versuchen" }));
  expect(await screen.findByRole("table")).toBeVisible();
});

it("knows no other page", async () => {
  await open("/nothing", {});
  expect(screen.getByRole("heading", { name: "Diese Seite gibt es nicht" })).toBeVisible();
});
