import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

// Dev: `npm run dev` (:5173) + `uv run vulcan-gear serve --no-browser` (:8769)
export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": "http://127.0.0.1:8769" } },
  test: { css: { include: [/styles\.css/] } }, // read by i18n.test.ts (theme colours)
});
