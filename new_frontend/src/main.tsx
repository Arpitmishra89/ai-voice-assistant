import { createRoot } from "react-dom/client";

import App from "./App";
import "./index.css";

import { LanguageProvider } from "./context/LanguageContext";

const rootElement = document.getElementById("root");

if (!rootElement) {
  throw new Error("Root element not found");
}

// StrictMode intentionally removed: it double-invokes effects in dev,
// which spawns two LiveKit agents in the same room (two voices).
// The useLiveKit hook already uses destroyedRef + connectingRef guards
// so the logic is safe without StrictMode.
createRoot(rootElement).render(
  <LanguageProvider>
    <App />
  </LanguageProvider>
);
