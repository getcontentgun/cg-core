import { screen, within } from "@testing-library/react";
import { expect, it } from "vitest";
import { ACCOUNT, brand, MARIA } from "./samples";
import { open, refused, terms } from "./server";

const settings = (page: string, answers = {}) =>
  open(`/settings/${page}`, {
    "GET /api/me": MARIA,
    "GET /api/templates": [brand("acme")],
    "GET /api/account": ACCOUNT,
    ...answers,
  });

const mail = (subject: string) =>
  `mailto:hello@contentgun.example?subject=${encodeURIComponent(subject)}`;

it("changes the own name, also in the menu", async () => {
  const { user, sent } = await settings("profile", {
    "PUT /api/me": { ...MARIA, name: "Maria Muster" },
  });
  const name = screen.getByLabelText("Name");
  expect(screen.getByLabelText("E-Mail")).toHaveAttribute("readonly");
  await user.clear(name);
  await user.type(name, "Maria Muster{Enter}");
  expect(await screen.findByText("Gespeichert")).toBeVisible();
  expect(screen.getByRole("button", { name: "Angemeldet als Maria Muster" })).toBeVisible();
  expect(sent).toEqual([{ route: "PUT /api/me", body: { name: "Maria Muster" } }]);
  await user.type(name, "!");
  expect(screen.queryByText("Gespeichert")).not.toBeInTheDocument();
});

it("shows the team and whom to write to for somebody new", async () => {
  await settings("team");
  expect(await screen.findByText("2 von 5 Usern")).toBeVisible();
  const rows = screen.getAllByRole("row").slice(1);
  expect(rows).toHaveLength(2);
  expect(within(rows[0] as HTMLElement).getByText("Maria Beispiel")).toBeVisible();
  expect(within(rows[1] as HTMLElement).getByText("Kein Name")).toBeVisible();
  expect(screen.queryByRole("button", { name: /bearbeiten|entfernen/ })).not.toBeInTheDocument();
  expect(screen.getByText(/jede Adresse von acme\.example/)).toBeVisible();
  expect(screen.getByRole("link", { name: "Schreib uns die Adresse" })).toHaveAttribute(
    "href",
    mail("Neuer User, Acme GmbH"),
  );
});

it("shows the plan and whom to write to for another one", async () => {
  await settings("plan");
  expect(await screen.findByText("149 € im Monat, zzgl. MwSt.")).toBeVisible();
  expect(terms()).toMatchObject({ Marken: "2 von 3", User: "2 von 5" });
  expect(screen.getByRole("heading", { name: "In deinem Plan enthalten" })).toBeVisible();
  expect(screen.getByRole("link", { name: "Plan ändern oder kündigen" })).toHaveAttribute(
    "href",
    mail("Plan, Acme GmbH"),
  );
});

it("says so when no plan is entered", async () => {
  await settings("plan", { "GET /api/account": { ...ACCOUNT, plan: null, subscription: null } });
  expect(await screen.findByText("Kein Plan")).toBeVisible();
  expect(screen.getByRole("link", { name: "Schreib uns" })).toBeVisible();
  expect(screen.queryByRole("term")).not.toBeInTheDocument();
});

it("saves the own billing address, and still has it after another page", async () => {
  const address = {
    company: "Acme GmbH",
    addition: "",
    street: "Beispielweg 12",
    zip: "12345",
    city: "Musterstadt",
    country: "Deutschland",
    vat_id: "",
    email: "rechnung@acme.example",
  };
  const billing = { ...address, changed_at: 0, changed_by: "maria@acme.example" };
  const { user, sent } = await settings("billing", {
    "PUT /api/account/billing": { ...ACCOUNT, billing },
  });
  expect(await screen.findByText("Noch ist keine gespeichert.")).toBeVisible();
  await user.type(screen.getByLabelText("Straße und Hausnummer"), "Beispielweg 12");
  await user.type(screen.getByLabelText("PLZ"), "12345");
  await user.type(screen.getByLabelText("Ort"), "Musterstadt");
  await user.type(screen.getByLabelText("E-Mail für Rechnungen"), "rechnung@acme.example{Enter}");
  expect(await screen.findByText("Gespeichert")).toBeVisible();
  expect(sent).toEqual([{ route: "PUT /api/account/billing", body: address }]);
  await user.click(screen.getByRole("link", { name: "Plan" }));
  await user.click(screen.getByRole("link", { name: "Rechnungsadresse" }));
  expect(screen.getByLabelText("Ort")).toHaveValue("Musterstadt");
});

it("asks for the account again when it could not be loaded", async () => {
  const answers = [refused(500, "", {}, "Something is wrong."), ACCOUNT];
  const { user } = await settings("team", { "GET /api/account": () => answers.shift() });
  await user.click(await screen.findByRole("button", { name: "Noch einmal versuchen" }));
  expect(await screen.findByText("2 von 5 Usern")).toBeVisible();
});
