import tailwindcss from "@tailwindcss/vite";
import vue from "@vitejs/plugin-vue";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [vue(), tailwindcss()],
  clearScreen: false, // keep Rust errors on screen in `tauri dev`
  // two pages: the subscriber's app (index.html) and the operator's console (admin.html)
  build: { rollupOptions: { input: ["index.html", "admin.html"] } },
  server: {
    port: 1420, // fixed: tauri.conf.json and the server's ALLOWED_ORIGINS name it
    strictPort: true,
    allowedHosts: [".trycloudflare.com"], // any Cloudflare quick tunnel; the leading dot means every subdomain
    host: process.env.TAURI_DEV_HOST || false,
    watch: { ignored: ["**/src-tauri/**"] },
  },
});
