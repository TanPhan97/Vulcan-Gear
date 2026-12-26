import { useEffect, useState } from "react";
import { t } from "./i18n";

/** Custom min/max/close buttons; only in desktop mode when `winframe.py` hid the native caption. */
type WinState = { custom: boolean; maximized: boolean };
type WinApi = {
  win_state: () => Promise<WinState>;
  win_minimize: () => Promise<void>;
  win_toggle_maximize: () => Promise<void>;
  win_close: () => Promise<void>;
};
type PyWindow = Window & { pywebview?: { api?: Partial<WinApi> } };

function winApi(): WinApi | null {
  const api = (window as PyWindow).pywebview?.api;
  return api?.win_state && api.win_minimize && api.win_toggle_maximize && api.win_close ? (api as WinApi) : null;
}

export function useWinState(): WinState | null {
  const [state, setState] = useState<WinState | null>(null);
  useEffect(() => {
    let alive = true;
    const refresh = () => {
      const api = winApi();
      if (api) void api.win_state().then((s) => alive && setState(s.custom ? s : null));
    };
    refresh();
    window.addEventListener("pywebviewready", refresh);
    window.addEventListener("resize", refresh);
    return () => {
      alive = false;
      window.removeEventListener("pywebviewready", refresh);
      window.removeEventListener("resize", refresh);
    };
  }, []);
  return state;
}

const G = { width: 10, height: 10, viewBox: "0 0 10 10", fill: "none", stroke: "currentColor", strokeWidth: 1, shapeRendering: "crispEdges" } as const;

/** Close asks for unsaved work first (desktop.py, webwindow.Guard). */
export default function WindowControls({ maximized }: { maximized: boolean }) {
  const call = (fn: keyof Omit<WinApi, "win_state">) => void winApi()?.[fn]();
  return (
    <div className="winctl">
      <button className="winctl-btn" title={t("Minimize")} aria-label={t("Minimize")} onClick={() => call("win_minimize")}>
        <svg {...G}><path d="M0 5.5H10" /></svg>
      </button>
      <button className="winctl-btn" title={maximized ? t("Restore Down") : t("Maximize")} aria-label={t("Maximize")} onClick={() => call("win_toggle_maximize")}>
        {maximized ? (
          <svg {...G}><rect x="0.5" y="2.5" width="7" height="7" /><path d="M2.5 2.5V0.5H9.5V7.5H7.5" /></svg>
        ) : (
          <svg {...G}><rect x="0.5" y="0.5" width="9" height="9" /></svg>
        )}
      </button>
      <button className="winctl-btn close" title={t("Close")} aria-label={t("Close")} onClick={() => call("win_close")}>
        <svg {...G} shapeRendering="geometricPrecision"><path d="M0.5 0.5L9.5 9.5M9.5 0.5L0.5 9.5" /></svg>
      </button>
    </div>
  );
}
