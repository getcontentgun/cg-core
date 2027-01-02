import { screen, within } from "@testing-library/react";
import { expect, it } from "vitest";
import type { MyTenant } from "../api/schema";
import { ACME, brand, MARIA, template, VIDEO } from "./samples";
import { open, refused, terms } from "./server";

const PROMPT = `Erstelle mit ContentGun eine Zitatkarte.
Überschrift: Vier Stunden pro Woche gespart
Zitat: Kein Beitrag geht mehr in die dritte Runde.
Name: Maria Beispiel
Rolle oder Firma: Leiterin Marketing`;

const asMaria = (brands: unknown, answers = {}) => ({
  "GET /api/me": MARIA,
  "GET /api/templates": brands,
  ...answers,
});

const part = (title: string) =>
  within(screen.getByRole("heading", { name: title }).parentElement as HTMLElement);
const namesIn = (title: string) =>
  part(title)
    .getAllByRole("heading", { level: 3 })
    .map((heading) => heading.textContent);
const picturesIn = (title: string) =>
  part(title)
    .getAllByRole("presentation")
    .map((picture) => picture.getAttribute("src"));

it("shows the cards of a brand and then the slides, each kind in one format", async () => {
  await open("/templates", asMaria([brand("acme")]));
  expect(namesIn("Karten")).toEqual(["Karte", "Zitat"]);
  expect(namesIn("Karussell")).toEqual(["Titelfolie", "Schlussfolie"]);
  expect(picturesIn("Karten")).toEqual([
    "/api/previews/acme/card/4x5?revision=r1",
    "/api/previews/acme/quote/4x5?revision=r1",
  ]);
  expect(picturesIn("Karussell")).toEqual([
    "/api/previews/acme/carousel-cover/1x1?revision=r1",
    "/api/previews/acme/carousel-closing/1x1?revision=r1",
  ]);
  expect(part("Karten").getByText("4:5 und 1:1")).toBeVisible();
});

it("shows thumbnails and videos apart from the cards, if a brand has them", async () => {
  const thumbnail = template("acme/video-thumbnail", { formats: ["4:5", "9:16"] });
  const interview = { ...VIDEO, id: "acme/interview", name: "interview" };
  const templates = [template("acme/card"), interview, VIDEO, thumbnail];
  await open("/templates", asMaria([brand("acme", { templates })]));
  expect(namesIn("Karten")).toEqual(["Karte"]);
  expect(namesIn("Video-Thumbnails")).toEqual(["Video-Thumbnail"]);
  expect(namesIn("Videos")).toEqual(["Talking Head", "interview"]);
  expect(picturesIn("Video-Thumbnails")).toEqual([
    "/api/previews/acme/video-thumbnail/9x16?revision=r1",
  ]);
  expect(screen.queryByRole("heading", { name: "Karussell" })).not.toBeInTheDocument();
});

it("says what is in a video and that the connector does not cut it", async () => {
  await open("/templates/acme/talking-head", asMaria([brand("acme", { templates: [VIDEO] })]));
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Talking Head");
  expect(screen.getByText(/auf deinem Mac, nicht über den Connector/)).toBeVisible();
  expect(terms()).toEqual({
    "Immer dabei": "Titel, Untertitel, Farblook und aufbereitete Stimme",
    Dazunehmen: "Screenshots, Fotos, Clips und Prompts als Einblendung",
    Format: "9:16",
  });
});

it("shows a template that has no German words by its own", async () => {
  const poster = template("acme/poster", { description: "Poster with a photo." });
  await open("/templates", asMaria([brand("acme", { templates: [poster] })]));
  expect(namesIn("Karten")).toEqual(["poster"]);
  expect(screen.getByText("Poster with a photo.")).toHaveAttribute("lang", "en");
  expect(screen.queryByRole("heading", { name: "Karussell" })).not.toBeInTheDocument();
});

it("says that the own design is not there yet", async () => {
  const tenant = { ...(MARIA.tenant as MyTenant), has_bundles: false };
  await open("/", asMaria([brand("demo")], { "GET /api/me": { ...MARIA, tenant } }));
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Templates");
  expect(screen.getByText(/Dein eigenes Design ist noch in Arbeit/)).toBeVisible();
});

it("asks for the templates again when they could not be loaded", async () => {
  const answers = [refused(502, "no_templates"), [brand("acme")]];
  const { user } = await open(
    "/templates",
    asMaria(() => answers.shift()),
  );
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("Die Templates lassen sich gerade nicht laden.");
  await user.click(within(alert).getByRole("button", { name: "Noch einmal versuchen" }));
  expect(await screen.findByRole("heading", { name: "Acme GmbH" })).toBeVisible();
});

it("has the prompt of a template to copy, and says what else it can do", async () => {
  const { user } = await open("/templates", asMaria([brand("acme")]));
  await user.click(screen.getByRole("link", { name: "Zitat" }));
  expect(screen.getByRole("heading", { level: 1, name: "Zitat" })).toHaveFocus();
  await user.click(screen.getByRole("button", { name: "Prompt kopieren" }));
  expect(await navigator.clipboard.readText()).toBe(PROMPT);
  expect(terms()).toEqual({
    Weglassen: "Überschrift, Name, Rolle oder Firma",
    Dazunehmen: "Porträtfoto, Handle (z. B. @acme)",
    Format: "4:5, auf Wunsch 1:1",
    "Name für die API": "acme/quote",
  });
});

it("switches the format of the picture", async () => {
  const { user } = await open("/templates/acme/quote", asMaria([brand("acme")]));
  const picture = () => screen.getByRole("img", { name: "Vorschau: Zitat" });
  expect(picture()).toHaveAttribute("src", "/api/previews/acme/quote/4x5?revision=r1");
  await user.click(screen.getByRole("button", { name: "1:1" }));
  expect(picture()).toHaveAttribute("src", "/api/previews/acme/quote/1x1?revision=r1");
  expect(screen.getByRole("button", { name: "1:1" })).toHaveAttribute("aria-pressed", "true");
  await user.click(screen.getByRole("link", { name: "Alle Templates" }));
  await user.click(screen.getByRole("link", { name: "Karte" }));
  expect(screen.queryByRole("group", { name: "Format" })).not.toBeInTheDocument();
});

it("leads from a slide to the prompt for the whole carousel", async () => {
  await open("/templates/acme/carousel-cover", asMaria([brand("acme")]));
  const hint = within(screen.getByText(/Den Prompt für ein ganzes Karussell/));
  expect(hint.getByRole("link")).toHaveAttribute("href", "/help#carousel");
});

it("names the bundle in the prompt of a customer with several brands", async () => {
  await open("/templates/acme-events/card", asMaria([brand("acme"), brand("acme-events")]));
  expect(
    screen.getByText(/^Erstelle mit ContentGun und den Vorlagen acme-events eine Karte\./),
  ).toBeVisible();
  expect(screen.getByRole("link", { name: "Alle Templates von Acme Events" })).toHaveAttribute(
    "href",
    "/templates/acme-events",
  );
});

it.each(["/templates/studio", "/templates/acme/poster", "/templates/studio/card"])(
  "has nothing at %s",
  async (path) => {
    await open(path, asMaria([brand("acme")]));
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "Diese Seite gibt es nicht",
    );
  },
);

it("shows the admin the templates of a customer, below its name", async () => {
  const { user } = await open("/customers/acme/templates", {
    "GET /api/tenants/acme": ACME,
    "GET /api/tenants/acme/templates": [brand("acme"), brand("acme-events")],
  });
  const brands = await screen.findByRole("navigation", { name: "Marken" });
  expect(within(brands).getByRole("link", { name: "Acme" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await user.click(within(brands).getByRole("link", { name: "Acme Events" }));
  expect(picturesIn("Karten")[0]).toBe(
    "/api/tenants/acme/previews/acme-events/card/4x5?revision=r1",
  );
  await user.click(screen.getByRole("link", { name: "Karte" }));
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Acme GmbH");
  expect(screen.getByRole("heading", { level: 2, name: "Karte" })).toBeVisible();
  await user.click(screen.getByRole("link", { name: "Alle Templates von Acme Events" }));
  expect(namesIn("Karten")).toEqual(["Karte", "Zitat"]);
});

it("keeps the brand of a customer that the admin has opened last", async () => {
  const { user } = await open("/customers/acme/templates/acme-events", {
    "GET /api/tenants/acme": ACME,
    "GET /api/tenants/acme/templates": [brand("acme"), brand("acme-events")],
  });
  await screen.findByRole("navigation", { name: "Marken" });
  await user.click(screen.getByRole("link", { name: "Team" }));
  await user.click(screen.getByRole("link", { name: "Templates" }));
  const brands = await screen.findByRole("navigation", { name: "Marken" });
  expect(within(brands).getByRole("link", { name: "Acme Events" })).toHaveAttribute(
    "aria-current",
    "page",
  );
});
