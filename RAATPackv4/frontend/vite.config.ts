import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// Version 3 uses 5173 and 8765, so both versions can run at the same time.
export default defineConfig({
  plugins: [react()],
  server: { port: 5174, strictPort: true, fs: { allow: [".", "../docs"] }, proxy: { "/api": "http://127.0.0.1:8766" } },
  build: { outDir: "dist", sourcemap: false, chunkSizeWarningLimit: 4000 },
  test: { include: ["src/**/*.test.ts"] },
});
