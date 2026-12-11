import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // A real studio/index.html, because Vercel serves the build as static files without an index.html fallback.
  build: {
    rolldownOptions: {
      input: { landing: "index.html", studio: "studio/index.html" },
    },
  },
  server: {
    fs: { allow: [".", "../Brand"] },
    proxy: { "/v1": "http://localhost:8000" },
  },
});
