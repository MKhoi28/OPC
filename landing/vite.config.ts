import { defineConfig } from "vite";

// relative links, so the built page works at any address, also in a subfolder (GitHub Pages)
export default defineConfig({ base: "./", server: { port: 1430, strictPort: true } });
