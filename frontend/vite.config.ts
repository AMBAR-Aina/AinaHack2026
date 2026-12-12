import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: {
    rolldownOptions: {
      input: {
        landing: "index.html",
        studio: "studio/index.html",
        tauler: "tauler/index.html",
        privacy: "privacitat/index.html",
      },
    },
  },
  server: {
    fs: { allow: [".", "../Brand"] },
    proxy: { "/v1": "http://localhost:8000" },
  },
});
