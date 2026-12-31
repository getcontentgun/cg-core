import { cleanup, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { ACME } from "./samples";
import { open, refused, UNAUTHORIZED } from "./server";

const LOGIN = {
  "GET /api/me": UNAUTHORIZED,
  "POST /api/login": { id: "login-1", reference: "K7QX" },
  "POST /api/login/code": { email: "admin@contentgun.example" },
  "GET /api/tenants/acme": ACME,
};

type User = Awaited<ReturnType<typeof open>>["user"];

async function askForCode(user: User) {
  await user.type(screen.getByLabelText("E-Mail-Adresse"), "admin@contentgun.example");
  await user.click(screen.getByRole("button", { name: "Code anfordern" }));
  return screen.findByLabelText("Code aus der Mail");
}

it("signs in with the code and then shows the page that was asked for", async () => {
  const { user, sent } = await open("/customers/acme/team", LOGIN);
  const code = await askForCode(user);
  expect(screen.getByText(/Kennung dieser Anmeldung: K7QX/)).toBeVisible();
  await user.type(code, "1234 5678{Enter}");
  expect(await screen.findByRole("heading", { name: "Acme GmbH" })).toBeVisible();
  expect(screen.getByRole("heading", { name: "Team" })).toBeVisible();
  expect(sent).toEqual([
    { route: "POST /api/login", body: { email: "admin@contentgun.example" } },
    { route: "POST /api/login/code", body: { id: "login-1", code: "1234 5678" } },
  ]);
});

it("counts the attempts, and begins again when the sign-in is over", async () => {
  const refusals = [
    refused(400, "invalid_code", { attempts_left: 1 }),
    refused(429, "login_locked"),
  ];
  const { user } = await open("/", { ...LOGIN, "POST /api/login/code": () => refusals.shift() });
  const code = await askForCode(user);
  await user.type(code, "11111111{Enter}");
  expect(await screen.findByText("Der Code stimmt nicht. Noch 1 Versuch.")).toBeVisible();
  expect(code).toHaveFocus();
  expect(code).toBeInvalid();
  await user.type(code, "{Enter}");
  expect(await screen.findByRole("alert")).toHaveTextContent("Zu viele falsche Codes.");
  expect(screen.getByLabelText("E-Mail-Adresse")).toBeVisible();
});

it("goes on with the code after a reload, or back to another address", async () => {
  const { user } = await open("/", LOGIN);
  await askForCode(user);
  cleanup();
  await open("/", LOGIN);
  expect(screen.getByLabelText("Code aus der Mail")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Andere Adresse verwenden" }));
  expect(screen.getByLabelText("E-Mail-Adresse")).toHaveValue("");
  cleanup();
  await open("/", LOGIN);
  expect(screen.getByLabelText("E-Mail-Adresse")).toBeVisible();
});

it("says what is wrong with an address at its field", async () => {
  const { user } = await open("/", { ...LOGIN, "POST /api/login": refused(400, "invalid_email") });
  await user.type(screen.getByLabelText("E-Mail-Adresse"), "admin@localhost{Enter}");
  expect(await screen.findByText("Das ist keine gültige E-Mail-Adresse.")).toBeVisible();
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});

it("asks for a new sign-in as soon as the session is over", async () => {
  const { user } = await open("/customers/acme/setup", {
    ...LOGIN,
    "GET /api/me": { email: "admin@contentgun.example" },
    "PUT /api/tenants/acme/modules/api": UNAUTHORIZED,
  });
  await user.click(await screen.findByRole("switch", { name: "API" }));
  await user.type(await askForCode(user), "12345678{Enter}");
  expect(await screen.findByRole("heading", { name: "Acme GmbH" })).toBeVisible();
});

it("signs out", async () => {
  const { user, sent } = await open("/customers", {
    "GET /api/tenants": [ACME],
    "POST /api/logout": { ok: true },
  });
  const menu = screen.getByRole("button", { name: "Angemeldet als admin@contentgun.example" });
  await user.click(menu);
  await user.keyboard("{Escape}");
  expect(screen.queryByRole("button", { name: "Abmelden" })).not.toBeInTheDocument();
  expect(menu).toHaveFocus();
  await user.click(menu);
  await user.click(screen.getByRole("button", { name: "Abmelden" }));
  expect(await screen.findByRole("heading", { name: "Anmelden" })).toBeVisible();
  expect(sent).toEqual([{ route: "POST /api/logout", body: undefined }]);
});
