/**
 * Theme sáng/tối — cùng bảng màu với Vulcan Plastic (`ui/theme.py`), token theo `docs/vulcan_ui_standard.md` §1.
 * Một bảng dict -> CSS variables (`--window`, `--panel`, …) + nền viewport + thanh tiêu đề desktop.
 */
export const ACCENT = "#E69138";

export type ThemeName = "dark" | "light";
export type ThemeKey =
  | "window" | "base" | "alt" | "panel" | "raised" | "text" | "muted" | "border" | "hover"
  | "accent" | "accent_text" | "accent_hover" | "selection" | "danger" | "warn" | "ok"
  | "view_top" | "view_bottom" | "cube_face" | "cube_edge" | "cube_label" | "mesh" | "grid";

export const THEMES: Record<ThemeName, Record<ThemeKey, string>> = {
  dark: {
    window: "#1d2025", base: "#16191d", alt: "#1b1e23", panel: "#23272e", raised: "#2b3038",
    text: "#e4e7eb", muted: "#939ca7", border: "#363c45", hover: "#323843", accent: ACCENT,
    accent_text: "#1b1b1b", accent_hover: "#f0a04c", selection: "#4a3724", danger: "#d64545",
    warn: "#d9a13b", ok: "#6aa84f", view_top: "#2f353e", view_bottom: "#121417",
    cube_face: "#3a414b", cube_edge: "#2f353e", cube_label: "#e4e7eb", mesh: "#c9ced5", grid: "#3a414b",
  },
  light: {
    window: "#eef0f3", base: "#ffffff", alt: "#f6f7f9", panel: "#ffffff", raised: "#f3f4f6",
    text: "#1d2228", muted: "#5d5d60", border: "#cfd4da", hover: "#e6e9ee", accent: ACCENT,
    accent_text: "#ffffff", accent_hover: "#d98328", selection: "#f9e4cd", danger: "#c93636",
    warn: "#b9831f", ok: "#4f8f38", view_top: "#ffffff", view_bottom: "#d9dee5",
    cube_face: "#f4f4f4", cube_edge: "#c8ced6", cube_label: "#444444", mesh: "#b4bcc6", grid: "#d5d9df",
  },
};

const KEY = "vgear.theme";

/** Parts after the first two (accent and grey). */
const PARTS = ["#7ba7cc", "#93b573", "#c28bb4", "#d3bd62", "#73bdb4", "#c98a6f"];

/** Colour of part n (from 1) as long as the user has not chosen one. */
export function partColor(n: number, theme: ThemeName): string {
  return n === 1 ? colors(theme).accent : n === 2 ? colors(theme).mesh : PARTS[(n - 3) % PARTS.length];
}

export function colors(name: ThemeName): Record<ThemeKey, string> {
  return THEMES[name] ?? THEMES.dark;
}

/** CSS variables của theme (thuần, có test): `accent_text` -> `--accent-text`. */
export function themeVars(name: ThemeName): Record<string, string> {
  return Object.fromEntries(Object.entries(colors(name)).map(([k, v]) => [`--${k.replaceAll("_", "-")}`, v]));
}

export function loadTheme(): ThemeName {
  try {
    return localStorage.getItem(KEY) === "light" ? "light" : "dark"; // mặc định tối như Plastic
  } catch {
    return "dark";
  }
}

type PyWindow = Window & { pywebview?: { api?: { set_theme?: (n: string) => Promise<void> } } };

/** Áp theme cho toàn trang; lưu lựa chọn; báo cửa sổ desktop đổi thanh tiêu đề. */
export function applyTheme(name: ThemeName) {
  const root = document.documentElement;
  for (const [k, v] of Object.entries(themeVars(name))) root.style.setProperty(k, v);
  root.style.colorScheme = name; // select/scrollbar/date native theo theme
  root.dataset.theme = name;
  try {
    localStorage.setItem(KEY, name);
  } catch {
    /* storage bị chặn */
  }
  const w = window as PyWindow;
  const notify = () => void w.pywebview?.api?.set_theme?.(name);
  if (w.pywebview?.api?.set_theme) notify();
  else window.addEventListener("pywebviewready", notify, { once: true });
}
