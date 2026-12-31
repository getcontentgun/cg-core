import { render, screen } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";
import { App } from "../app";
import { ADMIN, BUNDLES, PLANS } from "./samples";

export const refused = (status: number, code: string, details: object = {}, error = "Refused.") =>
  Response.json({ ok: false, error, code, ...details }, { status });

export const UNAUTHORIZED = () =>
  Response.json({ ok: false, error: "Unauthorized." }, { status: 401 });

type Answers = Record<string, unknown>;

const SIGNED_IN: Answers = {
  "GET /api/me": ADMIN,
  "GET /api/plans": PLANS,
  "GET /api/tenants/acme/bundles": BUNDLES,
};

/** Opens a page while the API answers what is given here, by method and address. An answer that is
 * a function is asked each time. Returns the requests that change something. */
export async function open(path: string, answers: Answers) {
  const known = { ...SIGNED_IN, ...answers };
  const sent: { route: string; body: unknown }[] = [];
  vi.stubGlobal("fetch", async (address: string, { method, body }: RequestInit) => {
    const route = `${method} ${address}`;
    if (method !== "GET") {
      sent.push({ route, body: body ? JSON.parse(String(body)) : undefined });
    }
    if (!(route in known)) {
      throw new Error(`The test has no answer for ${route}.`);
    }
    const given = known[route];
    const answer = await (typeof given === "function" ? given() : given);
    return answer instanceof Response ? answer : Response.json(answer);
  });
  const user = userEvent.setup();
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
  await screen.findByRole("heading", { level: 1 });
  return { user, sent };
}

/** The lists on a page that say what something has, by the words in front. */
export const terms = () =>
  Object.fromEntries(
    screen
      .getAllByRole("term")
      .map((term) => [term.textContent, term.nextElementSibling?.textContent]),
  );
