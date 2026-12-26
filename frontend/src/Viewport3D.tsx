import { useEffect, useRef, useState } from "react";
import { exportFile } from "./actions";
import { t } from "./i18n";
import Icon, { type IconName } from "./Icon";
import type { Solid } from "./gearMesh";
import { gearName, partCount } from "./kinds";
import { Entries } from "./MenuBar";
import { solidsOf } from "./meshes";
import type { ViewName } from "./nav/camera";
import { formatNumber, parseNumber } from "./numbers";
import { editGear, useStore, type ViewState } from "./store";
import { createView } from "./viewer";
import { viewport } from "./viewportBridge";

/** After this time without a new context the 3D view does not come back by itself. */
const RESTORE_MS = 15_000;

const GPU_TEXT = {
  lost: "The graphics driver was reset. The 3D view comes back in a moment.",
  gone: "The 3D view did not come back after a reset of the graphics driver.",
  none: "No 3D view: this session has no graphics driver with WebGL 2.",
};

export const VIEWS: [ViewName, string][] = [
  ["front", "Front"], ["back", "Back"], ["left", "Left"], ["right", "Right"], ["top", "Top"], ["bottom", "Bottom"],
  ["iso", "Isometric"],
];

export const STYLES: [ViewState["style"], string][] = [
  ["edges", "Shaded with edges"], ["shaded", "Shaded"], ["hidden", "Hidden lines removed"], ["wire", "Wireframe"],
];

/** A gear of a train was dragged: in mesh it goes around its neighbour, a free one goes anywhere. */
function moveGear(part: number, x: number, y: number): void {
  const { project: p, design } = useStore.getState();
  if (!p || p.kind !== "train") return;
  const g = p.train[part - 1];
  if (g.link === "mesh") {
    const at = design?.placed[g.to - 1]?.at;
    if (at) editGear(part, { angle: Math.round((Math.atan2(y - at[1], x - at[0]) * 180) / Math.PI) });
  } else if (g.link === "free") editGear(part, { x: Math.round(x * 10) / 10, y: Math.round(y * 10) / 10 });
}

/** The turn of the input in degrees, shown while it changes. Outside of React's state: up to 60 times a second. */
const listeners = new Set<(degrees: number) => void>();

function Angle() {
  const [angle, setAngle] = useState(0);
  const [text, setText] = useState<string | null>(null);
  useEffect(() => {
    listeners.add(setAngle);
    return () => void listeners.delete(setAngle);
  }, []);
  const type = (s: string) => {
    setText(s);
    const v = parseNumber(s, -36000, 36000);
    if (v !== null) viewport.setAngle?.(v);
  };
  return (
    <span className="angle" title={t("Rotation of the driving gear")}>
      <input type="text" inputMode="decimal" aria-label={t("Rotation of the driving gear")} value={text ?? formatNumber(Number((angle % 360).toFixed(1)))}
        onFocus={(e) => { useStore.setState({ turning: false }); e.target.select(); }} onChange={(e) => type(e.target.value)} onBlur={() => setText(null)}
        onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }} />°
    </span>
  );
}

function Tool({ icon, title, on, disabled, onClick, children }: {
  icon?: IconName; title: string; on?: boolean; disabled?: boolean; onClick: () => void; children?: string;
}) {
  return (
    <button className={`fbtn${on ? " on" : ""}`} title={title} aria-label={children ? undefined : title} aria-pressed={on} disabled={disabled} onClick={onClick}>
      {icon && <Icon name={icon} size={15} />}
      {children && <span>{children}</span>}
    </button>
  );
}

/** A list with pictures: a <select> can only show text. */
function StylePick({ value, set }: { value: ViewState["style"]; set: (s: ViewState["style"]) => void }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    if (!open) return;
    const down = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    window.addEventListener("mousedown", down);
    window.addEventListener("keydown", key);
    return () => {
      window.removeEventListener("mousedown", down);
      window.removeEventListener("keydown", key);
    };
  }, [open]);
  const name = t(STYLES.find(([s]) => s === value)![1]);
  return (
    <span className="style" ref={box}>
      <button className="fbtn" title={t("Display style")} aria-label={`${t("Display style")}: ${name}`} aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(!open)}>
        <Icon name={value} size={16} /><span>{name}</span><i>▾</i>
      </button>
      {open && <Entries close={() => setOpen(false)} items={STYLES.map(([s, text]) => ({ icon: s, label: t(text), checked: s === value, run: () => set(s) }))} />}
    </span>
  );
}

/** Below the 3D view, as in Vulcan Instruct: how it looks and what the mouse does. */
function ViewBar() {
  const v = useStore((s) => s.view);
  const set = useStore((s) => s.setView);
  const turning = useStore((s) => s.turning);
  const project = useStore((s) => s.project!);
  const hidden = useStore((s) => s.hidden);
  const active = useStore((s) => s.active);
  const many = partCount(project) > 1;
  const tool = (name: ViewState["tool"]) => set({ tool: v.tool === name ? "turn" : name });
  return (
    <div className="viewbars">
      <div className="viewbar">
        <span className="seg">
          <Tool icon="iso" title={`${t("Isometric")} (7)`} onClick={() => viewport.view?.("iso")} />
          {VIEWS.slice(0, 6).map(([name, text], i) => <Tool key={name} icon={name} title={`${t(text)} (${i + 1})`} onClick={() => viewport.view?.(name)}>{t(text)}</Tool>)}
        </span>
        <Tool icon="fit" title={t("Fit (F, middle double-click)")} onClick={() => viewport.fit?.()} />
        <Tool icon={v.projection === "ortho" ? "ortho" : "persp"} title={t("Orthographic or perspective (P)")}
          onClick={() => set({ projection: v.projection === "ortho" ? "persp" : "ortho" })}>{v.projection === "ortho" ? t("Ortho") : t("Persp")}</Tool>
        <StylePick value={v.style} set={(style) => set({ style })} />
        <Tool icon="circles" title={t("Pitch circles (blue), base circles (green) and axes (red)")} on={v.circles} onClick={() => set({ circles: !v.circles })} />
        <Tool icon="grid" title={t("Grid")} on={v.grid} onClick={() => set({ grid: !v.grid })} />
        <Tool icon="camera" title={t("Save the 3D view as a picture (PNG)…")} onClick={() => void exportFile("png")} />
        <Tool icon="video" title={t("Save a video of the turning gears (MP4, GIF)…")} onClick={() => useStore.setState({ dialog: "video" })} />
      </div>
      <div className="viewbar">
        <span className="seg">
          <Tool icon={turning ? "pause" : "play"} title={t("Rotate the gears (Space)")} on={turning} onClick={() => useStore.setState({ turning: !turning })} />
          <Angle />
        </span>
        <input type="range" min={0.1} max={10} step={0.1} value={v.speed} title={t("Speed: {n} teeth per second", { n: v.speed })} aria-label={t("Speed")} onChange={(e) => set({ speed: Number(e.target.value) })} />
        <Tool icon="hand" title={t("Drag a gear: the whole set turns with it")} on={v.tool === "turn"} onClick={() => set({ tool: "turn" })} />
        {project.kind === "train" && <Tool icon="move" title={t("Drag a gear to a new position")} on={v.tool === "move"} onClick={() => tool("move")} />}
        <Tool icon="measure" title={t("Measure between two points (M, Esc)")} on={v.tool === "measure"} onClick={() => tool("measure")} />
        <span className="sep" />
        <Tool icon="section" title={t("Section")} on={!!v.section} onClick={() => set({ section: v.section ? "" : "x" })} />
        {v.section && (
          <>
            <span className="seg">
              {(["x", "y", "z"] as const).map((a) => <Tool key={a} title={t("Section normal to {axis}", { axis: a.toUpperCase() })} on={v.section === a} onClick={() => set({ section: a })}>{a.toUpperCase()}</Tool>)}
              <Tool icon="flip" title={t("Flip side")} on={v.flip} onClick={() => set({ flip: !v.flip })} />
            </span>
            <input type="range" min={0} max={1} step={0.005} value={v.cut} aria-label={t("Section position")} title={t("Section position")} onChange={(e) => set({ cut: Number(e.target.value) })} />
          </>
        )}
        <span className="slider" title={t("Explode")}>
          <Icon name="explode" size={15} />
          <input type="range" min={0} max={1} step={0.01} value={v.explode} aria-label={t("Explode")} onChange={(e) => set({ explode: Number(e.target.value) })} />
        </span>
        {many && (
          <>
            <span className="sep" />
            <Tool icon="ghost" title={t("Make the other gears transparent")} on={v.others} onClick={() => set({ others: !v.others })} />
            <Tool icon="eye" title={hidden.includes(active) ? t("Show {name}", { name: gearName(project, active) }) : t("Hide {name}", { name: gearName(project, active) })} on={hidden.includes(active)}
              onClick={() => useStore.setState({ hidden: hidden.includes(active) ? hidden.filter((n) => n !== active) : [...hidden, active] })} />
            {(project.kind === "belt" || project.kind === "chain") && (
              <Tool icon={project.kind} title={project.kind === "belt" ? t("Show the belt") : t("Show the chain")} on={!hidden.includes(0)}
                onClick={() => useStore.setState({ hidden: hidden.includes(0) ? hidden.filter((n) => n !== 0) : [...hidden, 0] })} />
            )}
            {hidden.length > 0 && <Tool title={t("Show all")} onClick={() => useStore.setState({ hidden: [] })}>{t("Show all")}</Tool>}
          </>
        )}
        <span className="bar-hint" title={t("Drag a gear to turn the set · Middle drag: rotate (Ctrl: pan, Shift: zoom, Alt: roll) · Wheel: zoom")}>{t("Drag a gear to turn the set · Middle drag: rotate (Ctrl: pan, Shift: zoom, Alt: roll) · Wheel: zoom")}</span>
      </div>
    </div>
  );
}

export default function Viewport3D() {
  const host = useRef<HTMLDivElement>(null);
  const live = useRef<ReturnType<typeof createView> | null>(null);
  const design = useStore((s) => s.design);
  const doc = useStore((s) => s.doc);
  const view = useStore((s) => s.view);
  const active = useStore((s) => s.active);
  const hidden = useStore((s) => s.hidden);
  const turning = useStore((s) => s.turning);
  const theme = useStore((s) => s.theme);
  const [gpu, setGpu] = useState<"ok" | keyof typeof GPU_TEXT>("ok");

  useEffect(() => {
    let made: ReturnType<typeof createView>;
    try {
      made = createView(host.current!, useStore.getState().theme, {
        gpu: setGpu, pick: (part) => useStore.setState({ active: part }), move: moveGear,
        angle: (a) => { for (const f of listeners) f((a * 180) / Math.PI); },
      });
    } catch {
      setGpu("none"); // remote desktop, no driver; the rest of the app works without it
      return;
    }
    live.current = made;
    const bridge = { fit: made.fit, view: made.view, picture: made.picture, film: made.film, setAngle: made.setAngle, clearMeasure: made.clearMeasure };
    Object.assign(viewport, bridge);
    return () => {
      for (const k of Object.keys(bridge)) delete viewport[k as keyof typeof viewport];
      live.current = null;
      made.dispose();
    };
  }, []);

  useEffect(() => {
    if (gpu !== "lost") return;
    const timer = setTimeout(() => setGpu("gone"), RESTORE_MS);
    return () => clearTimeout(timer);
  }, [gpu]);

  useEffect(() => live.current?.setTheme(theme), [theme]);
  useEffect(() => live.current?.set(view, active, hidden), [view, active, hidden]);
  // a new project arrives together with its design, a moment later
  useEffect(() => {
    if (!design) return;
    let wanted = true;
    const show = (solids: Solid[]) => { if (wanted) live.current?.fill(design, useStore.getState().doc, design.kind, solids); };
    const solids = solidsOf(design.gears);
    if (Array.isArray(solids)) show(solids);
    else solids.then(show, (e: Error) => { if (wanted) useStore.getState().notify(e.message, true); });
    return () => { wanted = false; };
  }, [design]);
  useEffect(() => live.current?.turn(turning), [turning, doc]);

  return (
    <section className="middle">
      <div className="viewport">
        <div ref={host} className="viewport-canvas" />
        {gpu !== "ok" && (
          <div className="viewport-empty gpu" role="alert">
            <div>{t(GPU_TEXT[gpu])}</div>
            {gpu === "gone" && <button onClick={() => window.location.reload()}>{t("Reload the window")}</button>}
          </div>
        )}
      </div>
      <ViewBar />
    </section>
  );
}
