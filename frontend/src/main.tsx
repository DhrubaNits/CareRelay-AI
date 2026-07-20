import React, { useCallback, useEffect, useState } from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import { checkHealth } from "./api";
import "./styles.css";

function ServiceGate() {
  const [state, setState] = useState<"preparing" | "ready" | "failed">("preparing");
  const [attempt, setAttempt] = useState(0);
  const tryAgain = useCallback(() => { setState("preparing"); setAttempt(value => value + 1); }, []);

  useEffect(() => {
    let cancelled = false;
    const deadline = Date.now() + 15000;
    const poll = async () => {
      if (await checkHealth()) { if (!cancelled) setState("ready"); return; }
      if (Date.now() >= deadline) { if (!cancelled) setState("failed"); return; }
      if (!cancelled) window.setTimeout(poll, 1000);
    };
    void poll();
    return () => { cancelled = true; };
  }, [attempt]);

  if (state === "ready") return <App />;
  return <main className="service-status" aria-live="polite">
    {state === "preparing" ? <p>Preparing the coordination service…</p> : <>
      <p>The coordination service could not be started.</p><p>Please try again.</p>
      <button className="primary-button" onClick={tryAgain}>Try Again</button>
    </>}
  </main>;
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ServiceGate />
  </React.StrictMode>,
);
