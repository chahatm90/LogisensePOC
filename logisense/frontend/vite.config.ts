import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Locally, /api calls are proxied to the FastAPI backend on port 8000,
// so no CORS setup is needed during development.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": "http://localhost:8000" },
  },
});
