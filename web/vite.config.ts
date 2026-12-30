import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

process.env.VITE_SITE ??= "https://main.d2pgnv4imf6l2c.amplifyapp.com"; // for the preview picture of a shared link
process.env.VITE_API ??= ""; // the address of the API, if it is not the one of this page

export default defineConfig({
  plugins: [react()],
  server: { port: 5199, proxy: { "/api": { target: process.env.API ?? "http://127.0.0.1:8199", changeOrigin: true } } },
});
