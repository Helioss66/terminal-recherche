import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import App from "./App";
import "./styles.css";

const container = document.getElementById("root");
if (!container) {
  throw new Error("Element #root introuvable");
}

createRoot(container).render(
  <StrictMode>
    <App />
  </StrictMode>,
);

// Service worker : Chrome et Edge proposent alors "Installer l'application".
// Le serveur de developpement Vite (port 5173) est exclu.
if ("serviceWorker" in navigator && window.location.port !== "5173") {
  window.addEventListener("load", () => {
    void navigator.serviceWorker.register("/sw.js").catch(() => undefined);
  });
}
