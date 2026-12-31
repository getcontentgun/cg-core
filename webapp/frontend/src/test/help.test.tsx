import { screen, within } from "@testing-library/react";
import { expect, it } from "vitest";
import type { MyTenant } from "../api/schema";
import { ACME, brand, MARIA } from "./samples";
import { open, refused } from "./server";

const VIDEO = "https://app.contentgun.example/media/start.mp4";

const help = (answers = {}) =>
  open("/help", { "GET /api/me": MARIA, "GET /api/templates": [brand("acme")], ...answers });

const part = (title: string) =>
  within(screen.getByRole("heading", { level: 2, name: title }).parentElement as HTMLElement);
const steps = () =>
  part("Einmal einrichten")
    .getAllByRole("heading", { level: 3 })
    .map((step) => step.textContent);

it("explains the setup for a team and for somebody alone", async () => {
  const { user } = await help();
  expect(steps()).toEqual(["Connector hinzufügen", "Bilder aus dem Chat erlauben", "Anmelden"]);
  await user.click(screen.getByRole("button", { name: "Claude Pro oder Max" }));
  expect(steps()).toEqual(["Connector hinzufügen", "Anmelden", "Bilder aus dem Chat erlauben"]);
  await user.click(
    part("Einmal einrichten").getAllByRole("button", { name: "Kopieren" })[0] as HTMLElement,
  );
  expect(await navigator.clipboard.readText()).toBe("https://mcp.contentgun.de/mcp");
});

it("has a video as soon as there is one", async () => {
  await help();
  expect(screen.queryByLabelText("Von der Verbindung zur ersten Karte")).not.toBeInTheDocument();
  expect(screen.queryByText(/Das Video zeigt/)).not.toBeInTheDocument();
});

it("shows the video", async () => {
  await help({ "GET /api/me": { ...MARIA, help_video: VIDEO } });
  expect(screen.getByLabelText("Von der Verbindung zur ersten Karte")).toHaveAttribute(
    "src",
    VIDEO,
  );
  expect(screen.getByText(/Das Video zeigt den ganzen Weg/)).toBeVisible();
});

it("shows the example carousel of the brand with its prompt", async () => {
  const { user } = await help();
  const slides = (await part("Karussell").findAllByRole("img")) as HTMLImageElement[];
  expect(slides.map(({ alt }) => alt)).toEqual([
    "Folie 1: Drei Gewohnheiten",
    "Folie 2: Klein anfangen",
  ]);
  expect(slides.map((slide) => slide.getAttribute("src"))).toEqual([
    "/api/slides/acme/1?revision=r1",
    "/api/slides/acme/2?revision=r1",
  ]);
  await user.click(screen.getByRole("button", { name: "Prompt für das Karussell kopieren" }));
  expect(await navigator.clipboard.readText()).toBe(
    "Erstelle mit ContentGun ein Karussell mit 2 Folien.\nGib es mir auch als PDF.",
  );
});

it("has a command only for whoever has the API", async () => {
  const { user } = await help();
  await user.click(await screen.findByRole("button", { name: "Befehl kopieren" }));
  expect(await navigator.clipboard.readText()).toContain('"template": "acme/card"');
});

it("leaves the API out for everybody else", async () => {
  await help({
    "GET /api/me": { ...MARIA, tenant: { ...(MARIA.tenant as MyTenant), has_api: false } },
  });
  await part("Karussell").findAllByRole("img");
  expect(screen.queryByText("API und n8n")).not.toBeInTheDocument();
});

it("is there without the templates, too", async () => {
  await help({ "GET /api/templates": refused(502, "no_templates") });
  expect(steps()).toHaveLength(3);
  expect(await part("Karussell").findByRole("alert")).toHaveTextContent(
    "Die Templates lassen sich gerade nicht laden.",
  );
});

it("shows the admin the help of a customer", async () => {
  await open("/customers/acme/help", {
    "GET /api/tenants/acme": { ...ACME, modules: ["publish"] },
    "GET /api/tenants/acme/templates": [brand("acme")],
  });
  expect(await screen.findByRole("img", { name: "Folie 1: Drei Gewohnheiten" })).toHaveAttribute(
    "src",
    "/api/tenants/acme/slides/acme/1?revision=r1",
  );
  expect(part("Im Chat").getByRole("link", { name: "Templates" })).toHaveAttribute(
    "href",
    "/customers/acme/templates",
  );
  expect(screen.queryByText("API und n8n")).not.toBeInTheDocument();
});
