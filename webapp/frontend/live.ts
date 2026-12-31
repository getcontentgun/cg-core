import type { Plugin, ProxyOptions } from "vite";

const HERE = "live-session";
const THERE = "__Host-session";
const WRITES = ["POST /api/login", "POST /api/login/code", "POST /api/logout"];

/** The session of the live service out of the cookies of this host, and none of the others. */
function sessionIn(cookies = ""): string | undefined {
  const pair = cookies.split("; ").find((cookie) => cookie.startsWith(`${HERE}=`));
  return pair && `${THERE}${pair.slice(HERE.length)}`;
}

/** Lets nothing through that changes live data, and makes the rest look like the live pages. */
export function readOnly(live: string): Plugin {
  return {
    name: "live-read-only",
    configureServer(server) {
      server.middlewares.use((request, response, next) => {
        const { method = "", url = "", headers } = request;
        if (!["GET", "HEAD"].includes(method) && !WRITES.includes(`${method} ${url}`)) {
          response.writeHead(403, { "Content-Type": "application/json" });
          response.end(
            JSON.stringify({ ok: false, error: "Live data is read-only here.", code: "not_made" }),
          );
          return;
        }
        if (url.startsWith("/api")) {
          const session = sessionIn(headers.cookie);
          delete headers.cookie;
          if (session) {
            headers.cookie = session;
          }
          if (headers.origin === `http://${headers.host}`) {
            headers.origin = new URL(live).origin;
          }
        }
        next();
      });
    },
  };
}

/** Hands a request on to the live service. Its cookie is for https only, so it is renamed here. */
export function liveProxy(live: string): ProxyOptions {
  return {
    target: live,
    changeOrigin: true,
    configure(proxy) {
      proxy.on("proxyRes", ({ headers }) => {
        const cookies = headers["set-cookie"];
        if (cookies) {
          headers["set-cookie"] = cookies.map((cookie) =>
            cookie.replace(`${THERE}=`, `${HERE}=`).replace(/; *secure/i, ""),
          );
        }
      });
    },
  };
}
