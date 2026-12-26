import { createRoot } from "react-dom/client";
import App from "./App";
import { ErrorBoundary, installGlobalErrorLogging } from "./ErrorBoundary";
import { applyTheme, loadTheme } from "./theme";
import "./styles.css";

installGlobalErrorLogging();
applyTheme(loadTheme());
createRoot(document.getElementById("root")!).render(
  <ErrorBoundary>
    <App />
  </ErrorBoundary>,
);
