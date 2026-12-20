import vue from "@vitejs/plugin-vue";
import { defineConfig } from "vitest/config";

// In development the Vite server proxies /api to the backend so the browser
// sees a single origin, matching production where FastAPI serves both.
const apiTarget = process.env["BEETS_UI_API_PROXY_TARGET"] ?? "http://localhost:8000";

export default defineConfig({
  plugins: [vue()],
  server: {
    host: true,
    port: 5173,
    strictPort: true,
    proxy: { "/api": apiTarget },
  },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.ts"],
    restoreMocks: true,
    unstubGlobals: true,
  },
});
