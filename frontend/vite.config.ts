import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  // Expose the polling-interval knobs to the client alongside the usual VITE_ vars.
  envPrefix: ["VITE_", "AGENTS_", "GPU_", "THREATS_", "PIPELINE_"],
  server: {
    host: "0.0.0.0",
    port: 3000,
  },
});
