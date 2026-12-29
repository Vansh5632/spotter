import { lazy, Suspense, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

function ApiStatus() {
  const [status, setStatus] = useState("Checking API…");

  useEffect(() => {
    const controller = new AbortController();
    async function checkHealth() {
      try {
        const response = await fetch("/api/v1/health/", {
          signal: controller.signal,
          cache: "no-store",
        });
        const body: unknown = await response.json();
        if (
          response.ok &&
          body &&
          typeof body === "object" &&
          "status" in body &&
          body.status === "ok"
        ) {
          setStatus("API and database connected");
          return;
        }
        setStatus("API or database unavailable");
      } catch {
        if (!controller.signal.aborted) setStatus("API unavailable");
      }
    }
    void checkHealth();
    return () => controller.abort();
  }, []);

  return <p role="status">{status}</p>;
}

const JourneyPreview = import.meta.env.DEV
  ? lazy(() => import("./JourneyPreview"))
  : null;

createRoot(document.getElementById("root")!).render(
  <main>
    <h1>Spotter</h1>
    <ApiStatus />
    {JourneyPreview && (
      <Suspense fallback={<p>Loading example…</p>}>
        <JourneyPreview />
      </Suspense>
    )}
  </main>,
);
