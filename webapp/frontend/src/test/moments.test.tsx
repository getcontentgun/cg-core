import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { Picture } from "../ui/picture";
import { brand, MARIA } from "./samples";
import { open } from "./server";
import { startClock } from "./time";

const OWN = { "GET /api/me": MARIA, "GET /api/templates": [brand("acme")] };

it("shows a check for two seconds after copying", async () => {
  const pass = startClock();
  const { user } = await open("/templates/acme/card", OWN);
  await user.click(screen.getByRole("button", { name: "Prompt kopieren" }));
  expect(await screen.findByText("Kopiert")).toBeVisible();
  pass(1500);
  expect(screen.getByText("Kopiert")).toBeVisible();
  pass(500);
  expect(screen.queryByText("Kopiert")).not.toBeInTheDocument();
});

it("says for five seconds that something is saved, and again after the next time", async () => {
  const pass = startClock();
  const { user } = await open("/settings/profile", { ...OWN, "PUT /api/me": MARIA });
  const save = () => user.click(screen.getByRole("button", { name: "Speichern" }));
  await save();
  expect(await screen.findByText("Gespeichert")).toBeVisible();
  pass(4000);
  await save();
  expect(await screen.findByText("Gespeichert")).toBeVisible();
  pass(4000);
  expect(screen.getByText("Gespeichert")).toBeVisible();
  pass(1000);
  expect(screen.queryByText("Gespeichert")).not.toBeInTheDocument();
});

it("asks three more times for a picture that does not come", () => {
  const pass = startClock();
  render(<Picture src="/picture?revision=r1" format="4:5" alt="Vorschau" />);
  const picture = () => screen.getByRole("img", { name: "Vorschau" });
  const asked = [picture().getAttribute("src")];
  for (let retry = 1; retry <= 3; retry++) {
    fireEvent.error(picture());
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    pass(5000);
    asked.push(picture().getAttribute("src"));
  }
  expect(asked).toEqual([
    "/picture?revision=r1",
    "/picture?revision=r1&retry=1",
    "/picture?revision=r1&retry=2",
    "/picture?revision=r1&retry=3",
  ]);
  fireEvent.error(picture());
  pass(5000);
  expect(screen.queryByRole("img")).not.toBeInTheDocument();
  expect(screen.getByText("Keine Vorschau")).toBeVisible();
});
