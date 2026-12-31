import { describe, expect, it } from "vitest";
import { EUROS, euros, parseEuros, termsOf, today } from "../lib/format";
import { suggestedName } from "../lib/names";
import { includedIn, scopeOf } from "../lib/plans";
import { agreed, PLANS } from "./samples";

describe("euros", () => {
  it.each([
    ["149", 14900],
    ["148,5", 14850],
    ["148,50", 14850],
    ["1490", 149000],
    ["1.490", 149000],
    ["12.490,07", 1249007],
    [" 0 ", 0],
  ])("reads %j", (typed, cents) => {
    expect(parseEuros(typed)).toBe(cents);
  });

  it.each(["", "149.50", "1.49", "1,490", "-5", "149 €", "1e3"])("refuses %j", (typed) => {
    expect(parseEuros(typed)).toBeUndefined();
    expect(typed).not.toMatch(new RegExp(`^(${EUROS})$`, "v"));
  });

  it.each([0, 1, 2900, 14850, 299000, 1249007])("reads what it has written for %i", (cents) => {
    expect(parseEuros(euros(cents))).toBe(cents);
  });
});

describe("what there is to know about a price", () => {
  it.each([
    [{}, "seit Dezember 2026"],
    [{ starts_on: "2027-02-01" }, "ab 1. Februar 2027"],
    [{ free_months: 1 }, "seit Dezember 2026"],
    [{ free_months: 2 }, "erste 2 Monate gratis"],
    [{ starts_on: "2027-01-15", free_months: 1 }, "erster Monat gratis"],
    [{ ends_on: "2027-01-15" }, "endet am 15. Januar 2027"],
    [{ ends_on: "2027-01-14" }, "beendet am 14. Januar 2027"],
  ])("on 2027-01-15 for %j", (changes, words) => {
    expect(today()).toBe("2027-01-15");
    expect(termsOf(agreed(changes))).toBe(words);
  });
});

describe("a short name for a company", () => {
  it.each([
    ["Neue Firma GmbH", "neue-firma"],
    ["Müller & Söhne GmbH & Co. KG", "mueller-soehne"],
    ["1. FC Muster e. V.", "1-fc-muster"],
    ["Café Größe", "cafe-groesse"],
    ["AG", "ag"],
    ["  ", ""],
  ])("of %j", (company, name) => {
    expect(suggestedName(company)).toBe(name);
  });
});

describe("a plan", () => {
  it("names its limits", () => {
    expect(PLANS.map(scopeOf)).toEqual([
      "1 Marke, 1 User, 300 Renderings",
      "3 Marken, 5 User, 2.000 Renderings",
      "Unbegrenzt Marken, 10 User, 10.000 Renderings",
    ]);
  });

  it("includes what its modules bring", () => {
    const names = PLANS.map((plan) => includedIn(plan).map(({ name }) => name));
    expect(names.map((plan) => plan.includes("API"))).toEqual([false, true, true]);
    expect(names.map((plan) => plan.includes("Transkription"))).toEqual([false, true, true]);
    expect(names.map((plan) => plan.includes("Postiz-Anbindung"))).toEqual([false, false, true]);
    expect(names.every((plan) => plan.includes("Direkt veröffentlichen"))).toBe(true);
  });
});
