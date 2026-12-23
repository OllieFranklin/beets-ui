import tailwindcss from "@tailwindcss/vite";
import vue from "@vitejs/plugin-vue";
import vueRouter from "vue-router/vite";
import { defineConfig } from "vitest/config";

// In development the Vite server proxies /api to the backend so the browser
// sees a single origin, matching production where FastAPI serves both.
const apiTarget = process.env["BEETS_UI_API_PROXY_TARGET"] ?? "http://localhost:8000";

// The router plugin writes the route types whenever Vite runs, except under
// Vitest: src/typed-router.test.ts checks the committed file, so the test run
// must not rewrite it first.
const routeTypes = process.env["VITEST"] === undefined ? "src/typed-router.d.ts" : false;

export default defineConfig({
  // The router plugin must come before vue(): it turns src/pages/ into routes.
  plugins: [vueRouter({ dts: routeTypes, caseSensitive: true }), vue(), tailwindcss()],
  // Vite bundles dependencies when it starts by scanning from index.html, but
  // the scan can't follow the router's generated routes into src/pages/. A
  // dependency only a page uses (reka-ui) was found when the page first
  // loaded, and Vite reloaded the browser at the page it was leaving. Scanning
  // the pages too finds every dependency at start.
  optimizeDeps: { entries: ["index.html", "src/pages/**/*.vue"] },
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
