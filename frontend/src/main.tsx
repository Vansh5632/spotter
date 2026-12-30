import { lazy, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import "@fontsource-variable/manrope";
import "@fontsource/ibm-plex-mono/latin-500.css";
import "./style.css";
import Planner from "./Planner";

const Preview =
  import.meta.env.DEV && new URLSearchParams(location.search).has("preview")
    ? lazy(() => import("./JourneyPreview"))
    : null;
const client = new QueryClient();

createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={client}>
    <Suspense fallback={<p role="status">Loading route planner…</p>}>
      {Preview ? <Preview /> : <Planner />}
    </Suspense>
  </QueryClientProvider>,
);
