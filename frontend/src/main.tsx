import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router";
import { Layout } from "./components/Layout";
import { AskSessionProvider } from "./components/AskSessionProvider";
import { useLang } from "./i18n";
import "./index.css";
import { AskPage } from "./pages/AskPage";
import { ForumPage } from "./pages/ForumPage";
import { ForumTopicPage } from "./pages/ForumTopicPage";
import { HomePage } from "./pages/HomePage";
import { ImpactPage } from "./pages/ImpactPage";
import { NetworkPage } from "./pages/NetworkPage";
import { OpsPage } from "./pages/OpsPage";

// Answers cost LLM quota: never re-send a question on its own.
const queryClient = new QueryClient({
  defaultOptions: { mutations: { retry: false }, queries: { retry: 1 } },
});

/**
 * The routes, remounted when the language changes: every page reads its texts again.
 * Above them, the question session and the query cache survive the switch.
 */
function Routed() {
  const lang = useLang();
  return (
      <BrowserRouter key={lang}>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<HomePage />} />
            <Route path="perguntas" element={<AskPage />} />
            <Route path="forum" element={<ForumPage />} />
            <Route path="forum/:id" element={<ForumTopicPage />} />
            <Route path="impacto" element={<ImpactPage />} />
            <Route path="rede" element={<NetworkPage />} />
            <Route path="operacao" element={<OpsPage />} />
          </Route>
        </Routes>
      </BrowserRouter>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      {/* Above the routes: the question and its answer survive a visit to Operação. */}
      <AskSessionProvider>
        <Routed />
      </AskSessionProvider>
    </QueryClientProvider>
  </StrictMode>,
);
