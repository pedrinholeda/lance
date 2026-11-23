import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import "@fontsource/space-grotesk/latin-700.css";
import "./index.css";
import { applyTheme, savedTheme } from "./theme";

// tema antes do primeiro desenho: sem piscar claro antes do escuro
applyTheme(savedTheme());

const client = new QueryClient({ defaultOptions: { queries: { retry: 1 } } });

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>
  </StrictMode>,
);
