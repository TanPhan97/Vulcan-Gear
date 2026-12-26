import { useEffect, useRef, useState } from "react";
import Icon, { type IconName } from "./Icon";
import WindowControls, { useWinState } from "./WindowControls";

export type MenuItem =
  | { sep: true }
  | { label: string; run: () => unknown; hint?: string; title?: string; disabled?: boolean; checked?: boolean; icon?: IconName };

export type Menu = { label: string; items: () => MenuItem[] };

export function Entries({ items, close }: { items: MenuItem[]; close: () => void }) {
  return (
    <div className="menu" role="menu">
      {items.map((it, i) =>
        "sep" in it ? (
          <div key={i} className="menu-sep" />
        ) : (
          <button
            key={i}
            className={`menu-item${it.checked ? " on" : ""}`}
            disabled={it.disabled}
            title={it.title}
            role={it.checked === undefined ? "menuitem" : "menuitemcheckbox"}
            aria-checked={it.checked}
            onClick={() => { close(); void it.run(); }}
          >
            <span className="mi-icon">{it.icon ? <Icon name={it.icon} size={15} /> : it.checked ? "✓" : ""}</span>
            <span className="mi-label">{it.label}</span>
            <span className="mi-hint">{it.hint ?? ""}{it.icon && it.checked ? " ✓" : ""}</span>
          </button>
        ),
      )}
    </div>
  );
}

/**
 * Menu bar as in Vulcan Instruct (Qt-like: click opens, hover switches while open, outside click / Esc
 * closes). Desktop with the custom frame (`winframe.py`): the menu bar IS the 32 px title bar - its empty
 * area drags the window (double-click maximises, Snap), with the centred title and the caption buttons.
 */
export default function MenuBar({ menus, title, disabled }: { menus: Menu[]; title: string; disabled?: boolean }) {
  const [open, setOpen] = useState<number | null>(null);
  const ref = useRef<HTMLElement>(null);
  const win = useWinState();
  useEffect(() => {
    if (open === null) return;
    const down = (e: MouseEvent) => {
      if (!ref.current?.contains(e.target as Node)) setOpen(null);
    };
    const key = (e: KeyboardEvent) => e.key === "Escape" && setOpen(null);
    window.addEventListener("mousedown", down);
    window.addEventListener("keydown", key);
    return () => {
      window.removeEventListener("mousedown", down);
      window.removeEventListener("keydown", key);
    };
  }, [open]);
  useEffect(() => { if (disabled) setOpen(null); }, [disabled]);
  return (
    <nav className={`menubar${win ? " titlebar" : ""}`} ref={ref}>
      <img className="app-logo" src="/logo.svg" alt="Vulcan Gear" title="Vulcan Gear" draggable={false} />
      {menus.map((m, i) => (
        <div key={m.label} className="menubar-entry">
          <button
            className={`menubar-item${open === i ? " open" : ""}`}
            disabled={disabled}
            onClick={() => setOpen(open === i ? null : i)}
            onMouseEnter={() => open !== null && setOpen(i)}
          >
            {m.label}
          </button>
          {open === i ? <Entries items={m.items()} close={() => setOpen(null)} /> : null}
        </div>
      ))}
      <div className="titlebar-title" title={title}>{title}</div>
      {win ? <WindowControls maximized={win.maximized} /> : null}
    </nav>
  );
}
