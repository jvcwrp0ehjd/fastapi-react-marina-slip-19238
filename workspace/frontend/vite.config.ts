import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/slips": "http://localhost:8000",
      "/owners": "http://localhost:8000",
      "/reservations": "http://localhost:8000",
      "/health": "http://localhost:8000",
    },
  },
});
