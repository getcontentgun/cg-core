import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { Payment } from "../api/schema";
import { COUNTRIES } from "../lib/countries";
import { ACME, ADMIN, STUDIO } from "./samples";
import { open, refused } from "./server";

const payment = (state: Payment["state"], changes: Partial<Payment> = {}): Payment => ({
  state,
  day: null,
  problem: null,
  ...changes,
});

const plan = (paid: Payment | null, answers = {}) =>
  open("/customers/acme/plan", {
    "GET /api/tenants/acme": { ...ACME, payment: paid },
    ...answers,
  });

const section = () =>
  within(screen.getByRole("heading", { name: "Zahlung" }).closest("section") as HTMLElement);
const make = (name = "Zahlungslink erzeugen") => screen.getByRole("button", { name });

describe("the payment of a customer", () => {
  it("is not there while payments are off, nor without a plan", async () => {
    await plan(null);
    expect(screen.queryByRole("heading", { name: "Zahlung" })).not.toBeInTheDocument();
  });

  it("is not there without a plan", async () => {
    await open("/customers/studio/plan", {
      "GET /api/tenants/studio": { ...STUDIO, payment: payment("none") },
    });
    expect(screen.queryByRole("heading", { name: "Zahlung" })).not.toBeInTheDocument();
  });

  it("begins with a link to send, which a new one replaces", async () => {
    const tenant = { ...ACME, payment: payment("none") };
    const answers = ["first", "second"].map((name) => ({
      tenant,
      url: `https://checkout.stripe.example/${name}`,
      expires_at: Date.parse("2027-01-16T10:00:00Z") / 1000,
    }));
    const { user, sent } = await plan(payment("none"), {
      "POST /api/tenants/acme/checkout": () => answers.shift(),
    });
    expect(section().getByText("Noch keine Zahlungsart")).toBeVisible();
    await user.click(make());
    expect(await screen.findByText("https://checkout.stripe.example/first")).toBeVisible();
    expect(screen.getByText(/gilt bis zum 16\. Januar 2027 um 11:00 Uhr/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Kopieren" }));
    expect(await navigator.clipboard.readText()).toBe("https://checkout.stripe.example/first");
    const opening = screen.getByRole("link", { name: "Link öffnen" });
    expect(opening).toHaveAttribute("href", "https://checkout.stripe.example/first");
    expect(opening).toHaveAttribute("target", "_blank");
    await user.click(make("Neuen Zahlungslink erzeugen"));
    expect(await screen.findByText("https://checkout.stripe.example/second")).toBeVisible();
    expect(screen.queryByText("https://checkout.stripe.example/first")).not.toBeInTheDocument();
    expect(opening).toHaveAttribute("href", "https://checkout.stripe.example/second");
    expect(sent.map(({ route }) => route)).toEqual(
      Array(2).fill("POST /api/tenants/acme/checkout"),
    );
  });

  it.each([
    ["billing_incomplete", "Trag zuerst die ganze Rechnungsadresse ein."],
    ["pays_already", "Der Kunde zahlt schon. Lade die Seite neu."],
    ["stripe_refused", "Stripe nimmt das nicht an.Stripe says: No."],
  ])("says why there is no link: %s", async (code, sentence) => {
    const { user } = await plan(payment("none"), {
      "POST /api/tenants/acme/checkout": refused(409, code, {}, "Stripe says: No."),
    });
    await user.click(make());
    expect(await screen.findByRole("alert")).toHaveTextContent(sentence);
  });

  it.each([
    [payment("trial", { day: "2027-03-01" }), "Erste Abbuchung am 1. März 2027"],
    [payment("charging"), "Abbuchung läuft"],
    [payment("paid", { day: "2027-01-31" }), "Bezahlt bis 31. Januar 2027"],
    [payment("failed"), "Zahlung gescheitert"],
    [payment("invoice_problem", { problem: "No such place." }), "No such place."],
  ])("needs no link once there is a payment method: $state", async (paid, sentence) => {
    await plan(paid);
    expect(section().getByText(sentence)).toBeVisible();
    expect(section().queryByRole("button")).not.toBeInTheDocument();
  });

  it("begins anew after its end", async () => {
    await plan(payment("ended"));
    expect(section().getByText("Beendet")).toBeVisible();
    expect(make()).toBeVisible();
  });

  it.each([
    [payment("none"), /gilt er danach nicht mehr/],
    [payment("trial", { day: "2027-03-01" }), /Bis zur ersten Abbuchung kostet/],
    [payment("paid", { day: "2027-01-31" }), /anteilig mit der nächsten Rechnung/],
  ])("says what a change of the plan costs: $state", async (paid, sentence) => {
    const { user } = await plan(paid);
    await user.click(make("Plan ändern"));
    expect(screen.getByText(sentence)).toBeVisible();
  });
});

it("thanks whoever has paid, without asking who that is", async () => {
  let asked = false;
  await open("/danke", {
    "GET /api/me": () => {
      asked = true;
      return ADMIN;
    },
  });
  expect(screen.getByRole("heading", { name: "Danke" })).toBeVisible();
  expect(screen.getByText(/Die Rechnungen kommen per Mail\./)).toBeVisible();
  expect(document.title).toBe("Danke · ContentGun");
  expect(asked).toBe(false);
});

it("offers every country by its German name, Germany first", () => {
  const names = COUNTRIES.map(({ name }) => name);
  expect(names.slice(0, 3)).toEqual(["Deutschland", "Afghanistan", "Ägypten"]);
  expect(COUNTRIES.filter(({ code, name }) => code === name)).toEqual([]);
});
