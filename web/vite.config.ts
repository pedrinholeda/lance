import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// O build vira arquivos estaticos que o server.py serve em /app. Em desenvolvimento
// (npm run dev), as rotas do lance vao para o painel rodando em 8787.
const lance = "http://127.0.0.1:8787";

export default defineConfig({
  base: "/app/",
  plugins: [react(), tailwindcss()],
  build: { outDir: "dist", emptyOutDir: true },
  server: {
    proxy: { "/api": lance, "/media": lance, "/preview": lance, "/login": lance },
  },
});
