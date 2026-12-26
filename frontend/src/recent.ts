/** The project files that were opened or saved last; kept in the browser storage of the window. */
const KEY = "vgear.recent";
const MOST = 8;

export function recent(): string[] {
  try {
    const list = JSON.parse(localStorage.getItem(KEY) ?? "[]") as unknown;
    return Array.isArray(list) ? list.filter((p): p is string => typeof p === "string").slice(0, MOST) : [];
  } catch {
    return [];
  }
}

const store = (list: string[]) => {
  try { localStorage.setItem(KEY, JSON.stringify(list.slice(0, MOST))); } catch { /* storage blocked */ }
};
const without = (path: string) => recent().filter((p) => p.toLowerCase() !== path.toLowerCase());

export const remember = (path: string) => store([path, ...without(path)]);
/** It could not be opened any more. */
export const forget = (path: string) => store(without(path));
