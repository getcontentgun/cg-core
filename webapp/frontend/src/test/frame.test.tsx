import { cleanup, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";
import type { Me, MyTenant } from "../api/schema";
import { ACCOUNT, ACME, ADMIN, brand, MARIA, template } from "./samples";
import { open } from "./server";

const TENANT = MARIA.tenant as MyTenant;
const MEMBER: Me = { ...MARIA, tenant: { ...TENANT, role: "member" } };
const SEVERAL = { "GET /api/templates": [brand("acme"), brand("acme-events")] };

const as = (me: Me, answers = {}) => ({
  "GET /api/me": me,
  "GET /api/templates": [brand("acme")],
  "GET /api/account": ACCOUNT,
  "GET /api/tenants": [ACME],
  "GET /api/tenants/acme": ACME,
  ...answers,
});

const linksIn = (place: HTMLElement) =>
  within(place)
    .queryAllByRole("link")
    .map((link) => link.textContent);
const menu = () => screen.getByRole("navigation", { name: "Hauptmenü" });
const below = (label: string) => screen.getByRole("list", { name: label });
const link = (name: string) => within(menu()).getByRole("link", { name });
const partsOfPage = () =>
  screen.getAllByRole("heading", { level: 2 }).map((heading) => heading.textContent);

it("begins with the templates for a user and with the customers for the admin", async () => {
  await open("/", as(MARIA));
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Acme GmbH");
  expect(linksIn(menu())).toEqual(["Templates", "Karten", "Karussell", "Hilfe"]);
  cleanup();
  await open("/", as(ADMIN));
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Kunden");
  expect(linksIn(menu())).toEqual(["Kunden"]);
});

it("shows both to an admin who is a user as well", async () => {
  await open("/", as({ ...ADMIN, tenant: TENANT }));
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Kunden");
  expect(linksIn(menu())).toEqual(["Kunden", "Templates", "Hilfe"]);
});

it.each([
  ["a user", "/customers", MARIA, "Zu den Templates"],
  ["a user", "/customers/acme/setup", MARIA, "Zu den Templates"],
  ["a user", "/new-customer", MARIA, "Zu den Templates"],
  ["somebody who is no owner", "/settings/team", MEMBER, "Zu den Templates"],
  ["somebody who is no owner", "/settings/billing", MEMBER, "Zu den Templates"],
  ["the admin", "/templates", ADMIN, "Zu den Kunden"],
  ["the admin", "/help", ADMIN, "Zu den Kunden"],
  ["the admin", "/settings/profile", ADMIN, "Zu den Kunden"],
])("has nothing for %s at %s", async (_, path, me, way) => {
  await open(path, as(me));
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Diese Seite gibt es nicht");
  expect(screen.getByRole("link", { name: way })).toBeVisible();
});

it("has the pages of a customer in the menu as long as it is open", async () => {
  const { user } = await open("/customers/acme/team", as(ADMIN));
  expect(linksIn(below("Acme GmbH"))).toEqual([
    "Technik",
    "Team",
    "Plan",
    "Rechnungsadresse",
    "Templates",
    "Hilfe",
  ]);
  expect(link("Team")).toHaveAttribute("aria-current", "page");
  await user.click(link("Kunden"));
  expect(await screen.findByRole("heading", { name: "Kunden" })).toBeVisible();
  expect(screen.queryByRole("list", { name: "Acme GmbH" })).not.toBeInTheDocument();
});

it("has the settings in the menu as long as they are open", async () => {
  const { user } = await open("/settings", as(MARIA));
  expect(await screen.findByRole("heading", { name: "Profil" })).toBeVisible();
  expect(linksIn(below("Einstellungen"))).toEqual(["Profil", "Team", "Plan", "Rechnungsadresse"]);
  expect(link("Profil")).toHaveAttribute("aria-current", "page");
  await user.click(link("Hilfe"));
  expect(screen.queryByRole("list", { name: "Einstellungen" })).not.toBeInTheDocument();
});

it("shows the settings of the organisation to its owner only", async () => {
  const { user } = await open("/settings/profile", as(MEMBER));
  expect(linksIn(below("Einstellungen"))).toEqual(["Profil"]);
  await user.click(screen.getByRole("button", { name: "Angemeldet als Maria Beispiel" }));
  expect(screen.getByRole("button", { name: "Abmelden" })).toBeVisible();
  expect(screen.queryByRole("link", { name: "Organisation" })).not.toBeInTheDocument();
});

it("leads to the settings from the menu below the name", async () => {
  const { user } = await open("/templates", as(MARIA));
  const button = screen.getByRole("button", { name: "Angemeldet als Maria Beispiel" });
  expect(button).toHaveTextContent("MB");
  expect(button).toHaveTextContent("Acme GmbH, Corporate");
  await user.click(button);
  expect(screen.getByText("maria@acme.example")).toBeVisible();
  await user.click(screen.getByRole("link", { name: "Organisation" }));
  expect(await screen.findByRole("heading", { name: "Team" })).toBeVisible();
  expect(screen.queryByRole("button", { name: "Abmelden" })).not.toBeInTheDocument();
  await user.click(button);
  await user.click(screen.getAllByRole("link", { name: "Einstellungen" }).at(-1) as HTMLElement);
  expect(screen.getByRole("heading", { name: "Profil" })).toBeVisible();
});

it("has the parts of the help in the menu, as far as there are any", async () => {
  await open("/help", as(MARIA));
  await screen.findByRole("img", { name: "Folie 1: Drei Gewohnheiten" });
  expect(linksIn(below("Hilfe"))).toEqual(["Einrichten", "Im Chat", "Karussell", "API und n8n"]);
  cleanup();
  const me = { ...MARIA, tenant: { ...TENANT, has_api: false } };
  await open("/help", as(me, { "GET /api/templates": [brand("acme", { carousel: null })] }));
  expect(linksIn(below("Hilfe"))).toEqual(["Einrichten", "Im Chat"]);
});

it("shows a part of the templates alone after a click on it in the menu", async () => {
  const { user } = await open("/templates", as(MARIA));
  expect(linksIn(below("Templates"))).toEqual(["Karten", "Karussell"]);
  expect(link("Templates")).toHaveAttribute("aria-current", "page");
  await user.click(link("Karussell"));
  expect(partsOfPage()).toEqual(["Karussell"]);
  expect(link("Karussell")).toHaveAttribute("aria-current", "page");
  expect(link("Templates")).not.toHaveAttribute("aria-current");
  await user.click(link("Karten"));
  expect(partsOfPage()).toEqual(["Karten"]);
  await user.click(link("Templates"));
  expect(partsOfPage()).toEqual(["Karten", "Karussell"]);
  await user.click(link("Hilfe"));
  expect(screen.queryByRole("list", { name: "Templates" })).not.toBeInTheDocument();
});

it("shows the same part of another brand, or all that it has without that part", async () => {
  const cardsOnly = brand("acme-jobs", { templates: [template("acme-jobs/card")] });
  const three = { "GET /api/templates": [brand("acme"), brand("acme-events"), cardsOnly] };
  const { user } = await open("/templates?only=carousel", as(MARIA, three));
  await user.click(link("Acme Events"));
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Acme Events");
  expect(partsOfPage()).toEqual(["Karussell"]);
  await user.click(link("Acme Jobs"));
  expect(partsOfPage()).toEqual(["Karten"]);
  expect(linksIn(below("Templates"))).toEqual(["Karten"]);
  expect(link("Templates")).toHaveAttribute("aria-current", "page");
});

it("has the brands in the menu once there are several", async () => {
  const { user } = await open("/templates", as(MARIA, SEVERAL));
  expect(linksIn(below("Marken"))).toEqual(["Acme", "Acme Events"]);
  expect(link("Acme")).toHaveAttribute("aria-current", "page");
  await user.click(link("Acme Events"));
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Acme Events");
  expect(link("Acme")).not.toHaveAttribute("aria-current");
  cleanup();
  await open("/templates", as(MARIA));
  expect(screen.queryByRole("list", { name: "Marken" })).not.toBeInTheDocument();
});

it("keeps the brand that was opened last, on every page and for the next visit", async () => {
  const { user } = await open("/templates", as(MARIA, SEVERAL));
  await user.click(link("Acme Events"));
  await user.click(link("Hilfe"));
  expect(link("Acme Events")).toHaveAttribute("aria-current", "true");
  expect(link("Acme")).not.toHaveAttribute("aria-current");
  await user.click(link("Templates"));
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Acme Events");
  await user.click(link("Karten"));
  expect(link("Acme Events")).toHaveAttribute("aria-current", "page");
  cleanup();
  await open("/", as(MARIA, SEVERAL));
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Acme Events");
  expect(link("Acme Events")).toHaveAttribute("aria-current", "page");
});

it("begins with the first brand again when the one that was opened last is gone", async () => {
  await open("/templates/acme-events", as(MARIA, SEVERAL));
  cleanup();
  const others = { "GET /api/templates": [brand("acme"), brand("acme-jobs")] };
  await open("/templates", as(MARIA, others));
  expect(link("Acme")).toHaveAttribute("aria-current", "page");
});
