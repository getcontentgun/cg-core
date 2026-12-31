import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";
import { liveProxy, readOnly } from "./live.ts";

const api = process.env.API ?? "http://127.0.0.1:8060";
const live = process.env.LIVE;

export default defineConfig({
  plugins: [react(), tailwindcss(), live ? readOnly(live) : null],
  // The content security policy allows no data: addresses.
  build: { assetsInlineLimit: 0 },
  server: {
    host: "127.0.0.1",
    strictPort: true,
    // The service compares Origin with Host, so both have to stay those of the browser.
    proxy: { "/api": live ? liveProxy(live) : { target: api, changeOrigin: false } },
  },
  test: {
    environment: "jsdom",
    setupFiles: "src/test/setup.ts",
    unstubGlobals: true,
    // Without it, every failure prints the whole page.
    env: { DEBUG_PRINT_LIMIT: "0" },
  },
});
