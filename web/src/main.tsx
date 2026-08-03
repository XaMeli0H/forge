import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import { SettingsProvider } from "./settings/SettingsContext";
import "./theme.css";

const qc = new QueryClient();
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={qc}>
      <SettingsProvider>
        <BrowserRouter><App /></BrowserRouter>
      </SettingsProvider>
    </QueryClientProvider>
  </StrictMode>,
);
