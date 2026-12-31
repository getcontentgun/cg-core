import { createServer as createService, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import { createServer, type ViteDevServer } from "vite";
import { afterAll, beforeAll, beforeEach, expect, it } from "vitest";
import { liveProxy, readOnly } from "../../live";

let service: Server;
let vite: ViteDevServer;
let live: string;
let here: string;
let asked: { request: string; origin?: string; host?: string; cookie?: string }[] = [];

const addressOf = (server: Pick<Server, "address">) =>
  `http://127.0.0.1:${(server.address() as AddressInfo).port}`;

beforeAll(async () => {
  service = createService(({ method, url, headers }, response) => {
    const { origin, host, cookie } = headers;
    asked.push({ request: `${method} ${url}`, origin, host, cookie });
    response.setHeader("Set-Cookie", "__Host-session=new; HttpOnly; Path=/; SameSite=lax; Secure");
    response.end("{}");
  });
  await new Promise<void>((done) => service.listen(0, "127.0.0.1", done));
  live = addressOf(service);
  vite = await createServer({
    configFile: false,
    logLevel: "silent",
    optimizeDeps: { noDiscovery: true },
    plugins: [readOnly(live)],
    server: { host: "127.0.0.1", port: 0, ws: false, proxy: { "/api": liveProxy(live) } },
  });
  await vite.listen();
  here = addressOf(vite.httpServer as Server);
});

afterAll(async () => {
  await vite?.close();
  service?.close();
});

beforeEach(() => {
  asked = [];
});

it("signs in at the live service as its own page would", async () => {
  const answer = await fetch(`${here}/api/login/code`, {
    method: "POST",
    headers: { Origin: here },
    body: "{}",
  });
  expect(answer.headers.get("Set-Cookie")).toBe("live-session=new; HttpOnly; Path=/; SameSite=lax");
  expect(asked).toEqual([
    { request: "POST /api/login/code", origin: live, host: new URL(live).host, cookie: undefined },
  ]);
});

it("sends the live session and no other cookie of this host", async () => {
  await fetch(`${here}/api/me`, { headers: { Cookie: "session=local; live-session=mine; a=b" } });
  await fetch(`${here}/api/me`, { headers: { Cookie: "session=local" } });
  expect(asked.map(({ cookie }) => cookie)).toEqual(["__Host-session=mine", undefined]);
});

it.each([
  "PUT /api/me",
  "PUT /api/tenants/acme/lock",
  "POST /api/tenants/acme/key",
  "POST /api/tenants",
  "DELETE /api/login",
])("keeps %s from the live service", async (request) => {
  const [method, path] = request.split(" ");
  const answer = await fetch(`${here}${path}`, { method, headers: { Origin: here } });
  expect(answer.status).toBe(403);
  expect(await answer.json()).toMatchObject({ code: "not_made" });
  expect(asked).toEqual([]);
});

it("leaves the origin of another site for the service to refuse", async () => {
  await fetch(`${here}/api/logout`, { method: "POST", headers: { Origin: "https://a.example" } });
  expect(asked[0]?.origin).toBe("https://a.example");
});
