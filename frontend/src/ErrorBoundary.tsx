import { Component, type ErrorInfo, type ReactNode } from "react";

interface State {
  error: Error | null;
}

/**
 * Catches errors thrown while rendering so a bug shows a message with a reload button instead of
 * unmounting the whole tree (a blank white window in the desktop shell). English only on purpose:
 * it must work even when the failing code is the i18n layer.
 */
export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("UI error", error, info.componentStack);
    // Unsaved work gets a recovery copy (src/backup/session.ts)
    (window as Window & { __vulcanAutosave?: () => boolean }).__vulcanAutosave?.();
  }

  render(): ReactNode {
    const { error } = this.state;
    if (!error) return this.props.children;
    return (
      <div
        role="alert"
        style={{
          padding: 24,
          fontFamily: "Segoe UI, sans-serif",
          color: "#ddd",
          background: "#1e1f22",
          height: "100vh",
          boxSizing: "border-box",
          overflow: "auto",
        }}
      >
        <h2 style={{ color: "#E69138", marginTop: 0 }}>Something went wrong</h2>
        <pre style={{ whiteSpace: "pre-wrap", fontSize: 12 }}>{String(error.stack || error)}</pre>
        <button type="button" onClick={() => window.location.reload()} style={{ marginRight: 8 }}>
          Reload
        </button>
        <button type="button" onClick={() => this.setState({ error: null })}>
          Try again
        </button>
      </div>
    );
  }
}

/** Log errors that escape React (async handlers, promises) instead of losing them silently. */
export function installGlobalErrorLogging(): void {
  window.addEventListener("error", (e) => console.error("Uncaught error", e.error ?? e.message));
  window.addEventListener("unhandledrejection", (e) => console.error("Unhandled rejection", e.reason));
}
