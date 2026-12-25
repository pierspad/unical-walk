import { resolve } from "node:path";
import { defineConfig } from "vite";

export default defineConfig({
  base: "/unical-walk/",
  build: {
    rollupOptions: {
      input: {
        main: resolve(__dirname, "index.html"),
        survey: resolve(__dirname, "survey.html"),
      },
    },
  },
});
