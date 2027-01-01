import { screen, waitFor, within } from "@testing-library/react";
import { expect, it } from "vitest";
import type { TenantView } from "../api/schema";
import { ACME, agreed, BUNDLES, STUDIO } from "./samples";
import { open, refused, terms } from "./server";

const REFUSAL = "contentgun-assets did not load the change: No bundle 'acme'.";

const at = (tab: string, tenant: TenantView, answers = {}) =>
  open(`/customers/${tenant.name}/${tab}`, {
    [`GET /api/tenants/${tenant.name}`]: tenant,
    ...answers,
  });

const box = (name: string) => screen.findByRole("checkbox", { name: new RegExp(`^${name} `) });
const button = (name: string) => screen.getByRole("button", { name });
const dialog = () => within(screen.getByRole("dialog"));

it("begins with the setup and links the other pages", async () => {
  const { user } = await open("/customers/acme", { "GET /api/tenants/acme": ACME });
  expect(await screen.findByRole("heading", { name: "Marken und Templates" })).toBeVisible();
  expect(screen.getByText("Corporate, aktiv")).toBeVisible();
  expect(screen.getByRole("link", { name: "Technik" })).toHaveAttribute("aria-current", "page");
  await user.click(screen.getByRole("link", { name: "Plan" }));
  expect(screen.getByRole("heading", { name: "Plan" })).toBeVisible();
  expect(document.title).toBe("Acme GmbH · ContentGun");
});

it("knows a customer that is not there", async () => {
  await open("/customers/nobody/setup", {
    "GET /api/tenants/nobody": refused(404, "unknown_tenant"),
  }).catch(() => {});
  expect(await screen.findByRole("alert")).toHaveTextContent("Diesen Kunden gibt es nicht.");
});

it("gives a customer its company", async () => {
  const { user, sent } = await at("team", STUDIO, {
    "PUT /api/tenants/studio/company": { ...STUDIO, company: "Studio Blau" },
  });
  expect(screen.getByRole("heading", { name: "studio" })).toBeVisible();
  expect(screen.getByText("Kein Plan, aktiv")).toBeVisible();
  await user.click(button("Firma eintragen"));
  await user.type(dialog().getByLabelText("Name"), "Studio Blau{Enter}");
  expect(await screen.findByRole("heading", { name: "Studio Blau" })).toBeVisible();
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(sent[0]?.body).toEqual({ company: "Studio Blau" });
});

it("offers the bundles of the customer and keeps the default template among them", async () => {
  const after = { ...ACME, bundles: ["acme-events", "acme-jobs"] };
  const { user, sent } = await at("setup", ACME, { "PUT /api/tenants/acme/bundles": after });
  expect(await box("acme")).toBeChecked();
  expect(await box("acme-jobs")).not.toBeChecked();
  expect(screen.queryByText("demo")).not.toBeInTheDocument();
  const template = screen.getByRole("combobox", { name: "Default-Template" });
  expect(template).toHaveValue("acme/card");
  await user.click(await box("acme"));
  await user.click(await box("acme-jobs"));
  expect(template).toHaveValue("acme-events/card");
  await user.selectOptions(template, "acme-jobs/list");
  await user.click(button("Speichern"));
  expect(await screen.findByText("Gespeichert")).toBeVisible();
  expect(sent[0]?.body).toEqual({
    bundles: ["acme-events", "acme-jobs"],
    default_template: "acme-jobs/list",
  });
  await user.click(await box("acme-events"));
  await user.click(await box("acme-jobs"));
  expect(screen.queryByText("Gespeichert")).not.toBeInTheDocument();
  await user.click(button("Speichern"));
  expect(sent).toHaveLength(1);
});

it("says what a customer sees before anything is chosen", async () => {
  await at("setup", { ...ACME, bundles: [], default_template: null });
  expect(await screen.findByText(/Noch ist nichts freigeschaltet/)).toBeVisible();
  expect(screen.getByRole("combobox")).toBeDisabled();
});

it("shows a bundle that the bucket has lost", async () => {
  await at("setup", ACME, { "GET /api/tenants/acme/bundles": BUNDLES.slice(1) });
  expect(await screen.findByRole("checkbox", { name: "acme Fehlt im Bucket" })).toBeChecked();
  expect(screen.getByRole("combobox")).toHaveValue("acme-events/card");
});

it("names the command as long as there is no bundle", async () => {
  await at(
    "setup",
    { ...ACME, status: "no bundle", bundles: [], default_template: null },
    { "GET /api/tenants/acme/bundles": BUNDLES.slice(3) },
  );
  expect(await screen.findByText("bin/onboard acme maria@acme.example")).toBeVisible();
  expect(screen.getByText("Corporate, Bundle fehlt")).toBeVisible();
  expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
});

it("keeps the rest of the page when the bundles cannot be loaded", async () => {
  const answers = [refused(502, "no_bundles", {}, "contentgun-assets did not answer."), BUNDLES];
  const { user } = await at("setup", ACME, {
    "GET /api/tenants/acme/bundles": () => answers.shift(),
  });
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("Die Bundles lassen sich gerade nicht laden.");
  expect(alert).toHaveTextContent("contentgun-assets did not answer.");
  expect(screen.getByRole("switch", { name: "Publish" })).toBeChecked();
  await user.click(button("Noch einmal versuchen"));
  expect(await box("acme")).toBeChecked();
});

it("switches a module at once, one change at a time", async () => {
  let answer = (_: TenantView) => {};
  const { user, sent } = await at("setup", ACME, {
    "PUT /api/tenants/acme/modules/transcribe": new Promise((resolve) => {
      answer = resolve;
    }),
  });
  await box("acme");
  const transcribe = screen.getByRole("switch", { name: "Transcribe" });
  await user.click(transcribe);
  expect(transcribe).toBeChecked();
  await user.click(transcribe);
  await user.click(screen.getByRole("switch", { name: "API" }));
  await user.click(button("Speichern"));
  await user.click(button("Sperren"));
  expect(sent).toEqual([
    { route: "PUT /api/tenants/acme/modules/transcribe", body: { on: false } },
  ]);
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  answer({ ...ACME, modules: ["api", "publish"] });
  await waitFor(() => expect(transcribe).not.toBeChecked());
  expect(transcribe).toHaveAccessibleDescription(/Weicht vom Plan ab\./);
});

it("asks before it switches publishing off, and shows a refusal word for word", async () => {
  const { user, sent } = await at("setup", ACME, {
    "PUT /api/tenants/acme/modules/publish": refused(409, "not_made", {}, REFUSAL),
  });
  const publish = screen.getByRole("switch", { name: "Publish" });
  await user.click(publish);
  expect(dialog().getByText(/Geplante Posts gehen dann nicht raus/)).toBeVisible();
  await user.click(dialog().getByRole("button", { name: "Abbrechen" }));
  expect(sent).toEqual([]);
  await user.click(publish);
  await user.click(dialog().getByRole("button", { name: "Ausschalten" }));
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent(`Die Änderung ist nicht gespeichert.${REFUSAL}`);
  expect(publish).toBeChecked();
});

it("replaces an API key only after asking, and shows it once", async () => {
  const { user, sent } = await at("setup", ACME, {
    "POST /api/tenants/acme/key": { tenant: ACME, key: "new-key" },
  });
  await user.click(button("Neuen API-Key erzeugen"));
  expect(sent).toEqual([]);
  await user.click(dialog().getByRole("button", { name: "Erzeugen" }));
  expect(await screen.findByText("new-key")).toBeVisible();
  await user.click(screen.getByRole("link", { name: "Team" }));
  await user.click(screen.getByRole("link", { name: "Technik" }));
  expect(screen.queryByText("new-key")).not.toBeInTheDocument();
});

it("makes the first API key at once, and none without the module", async () => {
  const { user } = await at(
    "setup",
    { ...ACME, has_key: false },
    {
      "POST /api/tenants/acme/key": { tenant: ACME, key: "first-key" },
      "PUT /api/tenants/acme/modules/api": { ...ACME, modules: ["publish"] },
    },
  );
  await user.click(button("API-Key erzeugen"));
  expect(await screen.findByText("first-key")).toBeVisible();
  await user.click(screen.getByRole("switch", { name: "API" }));
  await waitFor(() =>
    expect(screen.queryByRole("heading", { name: "API-Key" })).not.toBeInTheDocument(),
  );
});

it("locks a customer after asking, and unlocks it at once", async () => {
  const answers = [{ ...ACME, status: "locked" }, ACME];
  const { user, sent } = await at("setup", ACME, {
    "PUT /api/tenants/acme/lock": () => answers.shift(),
  });
  await user.click(button("Sperren"));
  await user.click(dialog().getByRole("button", { name: "Sperren" }));
  expect(await screen.findByRole("heading", { name: "Kunde ist gesperrt" })).toBeVisible();
  expect(screen.getByText("Corporate, gesperrt")).toBeVisible();
  await user.click(button("Entsperren"));
  expect(await screen.findByRole("heading", { name: "Kunde sperren" })).toBeVisible();
  expect(sent.map(({ body }) => body)).toEqual([{ locked: true }, { locked: false }]);
});

it("adds a user, unless the plan is full", async () => {
  const kim = { email: "kim@acme.example", name: "Kim Acme", role: "owner", created_at: 0 };
  const answers = [
    refused(409, "user_limit", { limit: 5 }),
    { ...ACME, users: [...ACME.users, kim] },
  ];
  const { user, sent } = await at("team", ACME, {
    "POST /api/tenants/acme/users": () => answers.shift(),
  });
  expect(screen.getByText("2 von 5 Usern")).toBeVisible();
  expect(screen.getByText(/Im Plan sind fünf enthalten/)).toBeVisible();
  expect(screen.getByText(/jede Adresse von acme\.example/)).toBeVisible();
  await user.click(button("User eintragen"));
  await user.type(dialog().getByLabelText("Name"), "Kim Acme");
  await user.type(dialog().getByLabelText("E-Mail"), "kim@acme.example{Enter}");
  expect(await dialog().findByRole("alert")).toHaveTextContent("Im Plan sind 5 User enthalten.");
  await user.click(dialog().getByRole("button", { name: "Eintragen" }));
  expect(await screen.findByText("3 von 5 Usern")).toBeVisible();
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(sent[1]?.body).toEqual({ name: "Kim Acme", email: "kim@acme.example" });
});

it("changes the name and the address of a user", async () => {
  const kim = { email: "kim@acme.example", name: "Kim Acme", role: "owner", created_at: 0 };
  const answers = [refused(409, "email_taken", { tenant: "studio" }), { ...ACME, users: [kim] }];
  const { user, sent } = await at("team", ACME, {
    "POST /api/tenants/acme/users/change": () => answers.shift(),
  });
  await user.click(button("maria@acme.example bearbeiten"));
  const [name, email] = [dialog().getByLabelText("Name"), dialog().getByLabelText("E-Mail")];
  expect(name).toHaveValue("Maria Beispiel");
  expect(email).toHaveValue("maria@acme.example");
  await user.clear(name);
  await user.type(name, "Kim Acme");
  await user.clear(email);
  await user.type(email, "kim@acme.example{Enter}");
  expect(await dialog().findByText("Diese Adresse gehört schon zum Kunden studio.")).toBeVisible();
  await user.click(dialog().getByRole("button", { name: "Speichern" }));
  expect(await screen.findByRole("button", { name: "kim@acme.example bearbeiten" })).toBeVisible();
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(sent[1]?.body).toEqual({
    email: "maria@acme.example",
    new_email: "kim@acme.example",
    name: "Kim Acme",
  });
});

it("begins with an empty form for the next user", async () => {
  const { user } = await at("team", ACME);
  await user.click(button("maria@acme.example bearbeiten"));
  await user.click(dialog().getByRole("button", { name: "Abbrechen" }));
  await user.click(button("User eintragen"));
  expect(dialog().getByLabelText("Name")).toHaveValue("");
  expect(dialog().getByLabelText("E-Mail")).toHaveValue("");
});

it("removes a user after asking, and says who can still get in", async () => {
  const { user, sent } = await at("team", ACME, {
    "POST /api/tenants/acme/users/remove": { ...ACME, users: ACME.users.slice(0, 1) },
  });
  await user.click(button("jonas@acme.example entfernen"));
  expect(dialog().getByText(/Nur am Connector geht es weiter/)).toBeVisible();
  await user.click(dialog().getByRole("button", { name: "Entfernen" }));
  expect(await screen.findByText("1 von 5 Usern")).toBeVisible();
  expect(sent[0]?.body).toEqual({ email: "jonas@acme.example" });
});

it("shows what is agreed and what the plan has", async () => {
  const subscription = agreed({ price_cents: 9950, free_months: 2, ends_on: "2027-06-30" });
  await at("plan", { ...ACME, modules: ["publish"], subscription });
  expect(screen.getByText("99,50 € im Monat, zzgl. MwSt.")).toBeVisible();
  expect(terms()).toEqual({
    Seit: "1. Dezember 2026",
    "Endet am": "30. Juni 2027",
    Zahlweise: "Monatlich, monatlich kündbar",
    Gratis: "2 Monate ab Beginn",
    Marken: "2 von 3",
    User: "2 von 5",
    Templates: "5 Custom-Templates",
    Renderings: "2.000 im Monat (Fair Use)",
  });
  const note = within(screen.getByText(/Die Module weichen vom Plan ab/));
  expect(note.getByRole("link", { name: "Technik" })).toHaveAttribute(
    "href",
    "/customers/acme/setup",
  );
});

it("changes the terms, and takes the price of another plan from the catalog", async () => {
  const discounted = { ...ACME, subscription: agreed({ price_cents: 9900 }) };
  const { user, sent } = await at("plan", discounted, {
    "PUT /api/tenants/acme/plan": {
      ...ACME,
      subscription: agreed({ plan: "agency", price_cents: 29900 }),
    },
  });
  await user.click(button("Plan ändern"));
  const price = screen.getByLabelText("Preis im Monat, netto in €");
  const start = screen.getByLabelText("Beginn");
  expect([price, start].map((field) => (field as HTMLInputElement).value)).toEqual([
    "99",
    "2026-12-01",
  ]);
  await user.click(screen.getByRole("radio", { name: /Agency/ }));
  expect(price).toHaveValue("299");
  expect(start).toHaveValue("2027-01-15");
  await user.type(screen.getByLabelText("Ende (optional)"), "2027-12-31");
  await user.click(button("Speichern"));
  expect(await screen.findByText("Agency, aktiv")).toBeVisible();
  expect(sent[0]?.body).toEqual({
    plan: "agency",
    period: "month",
    price_cents: 29900,
    starts_on: "2027-01-15",
    free_months: 0,
    ends_on: "2027-12-31",
  });
});

it("asks for the plan of a customer that has none", async () => {
  const { user } = await at("plan", STUDIO);
  expect(screen.getByText("Was vereinbart ist, trägst du hier ein.")).toBeVisible();
  await user.click(button("Plan eintragen"));
  expect(screen.getByRole("radio", { name: /Corporate/ })).toBeChecked();
  await user.click(button("Abbrechen"));
  expect(button("Plan eintragen")).toBeVisible();
});

it("saves the billing address", async () => {
  const address = {
    company: "Acme GmbH",
    addition: "",
    street: "Beispielweg 12",
    zip: "12345",
    city: "Musterstadt",
    country: "AT",
    vat_id: "ATU12345678",
    email: "rechnung@acme.example",
  };
  const answers = [
    refused(400, "invalid_email"),
    refused(409, "vat_id_missing"),
    { ...ACME, billing: { ...address, changed_at: 0, changed_by: "admin@contentgun.example" } },
  ];
  const { user, sent } = await at("billing", ACME, {
    "PUT /api/tenants/acme/billing": () => answers.shift(),
  });
  expect(screen.getByLabelText("Firma")).toHaveValue("Acme GmbH");
  expect(screen.getByRole("option", { name: "Deutschland", selected: true })).toBeVisible();
  await user.selectOptions(screen.getByLabelText("Land"), "Österreich");
  await user.type(screen.getByLabelText("Straße und Hausnummer"), "Beispielweg 12");
  await user.type(screen.getByLabelText("PLZ"), "12345");
  await user.type(screen.getByLabelText("Ort"), "Musterstadt");
  await user.type(screen.getByLabelText("E-Mail für Rechnungen"), "rechnung@acme.example{Enter}");
  expect(await screen.findByText("Das ist keine gültige E-Mail-Adresse.")).toBeVisible();
  expect(screen.getByLabelText("E-Mail für Rechnungen")).toBeInvalid();
  await user.click(button("Speichern"));
  expect(await screen.findByText(/geht es nicht ohne USt-IdNr\./)).toBeVisible();
  const vatId = screen.getByLabelText("USt-IdNr. (optional)");
  expect(vatId).toHaveFocus();
  await user.type(vatId, "ATU12345678{Enter}");
  expect(await screen.findByText("Gespeichert")).toBeVisible();
  expect(sent[2]?.body).toEqual(address);
  await user.type(screen.getByLabelText("Ort"), "!");
  expect(screen.queryByText("Gespeichert")).not.toBeInTheDocument();
});

it("has somebody choose a country in place of one that it does not know", async () => {
  const billing = {
    company: "Acme GmbH",
    addition: "",
    street: "Beispielweg 12",
    zip: "12345",
    city: "Musterstadt",
    country: "Atlantis",
    vat_id: "",
    email: "rechnung@acme.example",
    changed_at: 0,
    changed_by: "console",
  };
  const { user, sent } = await at("billing", { ...ACME, billing });
  expect(screen.getByLabelText("Land")).toHaveValue("");
  await user.click(button("Speichern"));
  expect(sent).toEqual([]);
});
