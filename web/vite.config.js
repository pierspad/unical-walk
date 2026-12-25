import { resolve } from "node:path";
import { defineConfig } from "vite";

export default defineConfig({
  base: "/unical-walk/",
  build: {
    chunkSizeWarningLimit: 600,
    rollupOptions: {
      input: {
        main: resolve(__dirname, "index.html"),
        survey: resolve(__dirname, "survey.html"),
      },
      output: {
        manualChunks(id) {
          if (id.includes("node_modules/three/examples/")) return "three-extras";
          if (id.includes("node_modules/three-mesh-bvh")) return "three-bvh";
          if (id.includes("node_modules/three/")) return "three-core";
        },
      },
    },
  },
});
