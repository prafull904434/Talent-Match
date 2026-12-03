import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The backend serves its API at the root (e.g. /jobs, /auth/login). The SPA uses hash routing
// (/#/jobs), so in dev we simply proxy these API prefixes to FastAPI.
const API_PREFIXES = ["/auth", "/candidates", "/companies", "/jobs", "/chat", "/insights", "/notifications", "/audit", "/health"];
const target = process.env.API_URL || "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: Object.fromEntries(API_PREFIXES.map((p) => [p, { target, changeOrigin: true }])),
  },
  build: { outDir: "dist", emptyOutDir: true },
});
