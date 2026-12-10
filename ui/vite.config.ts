/// <reference types="node" />
import { fileURLToPath, URL } from "node:url";

import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The dev server proxies /api to the FastAPI backend, so the browser sees a single
// origin and no CORS setup is needed. Ports are configurable because run.bat picks
// a free one when the defaults are already taken by another local service.
const apiPort = process.env.DUBLIN_API_PORT ?? "8000";
const uiPort = Number(process.env.DUBLIN_UI_PORT ?? "5173");

export default defineConfig({
  plugins: [react()],
  resolve: {
    // Must mirror the "paths" entry in tsconfig.json: Vite does not read those.
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
  server: {
    port: uiPort,
    // Fail loudly rather than silently moving to another port, so run.bat's chosen
    // port is the one actually used.
    strictPort: true,
    proxy: {
      "/api": {
        target: `http://127.0.0.1:${apiPort}`,
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: "dist",
    sourcemap: true,
  },
});
