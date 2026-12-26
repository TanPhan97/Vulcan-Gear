import { type ReactNode, useEffect } from "react";
import { baseName, exportFile, exportStl, newProject, openFromSolidworks, openProject, openRecent, refreshSw, saveProject } from "./actions";
import { BackupDialogs } from "./backup/BackupUI";
import { closeWindow, useBackup } from "./backup/session";
import Dialogs, { JobOverlay } from "./Dialogs";
import { t } from "./i18n";
import Icon, { type IconName } from "./Icon";
import Inputs from "./Inputs";
import MenuBar, { type Menu, type MenuItem } from "./MenuBar";
import { gearName, partCount } from "./kinds";
import { startGear } from "./projectBackup";
import { recent } from "./recent";
import Results from "./Results";
import { type DialogName, isDirty, redo, undo, useStore } from "./store";
import Viewport3D, { STYLES, VIEWS } from "./Viewport3D";
import { viewport } from "./viewportBridge";
import { useWinState } from "./WindowControls";

const SW_POLL_MS = 10_000;

const show = (dialog: DialogName) => useStore.setState({ dialog, chapter: "" });
const flipTheme = () => {
  const { theme, setTheme } = useStore.getState();
  setTheme(theme === "light" ? "dark" : "light");
};
const turn = () => useStore.setState((s) => ({ turning: !s.turning }));
const flipProjection = () => { const { view, setView } = useStore.getState(); setView({ projection: view.projection === "ortho" ? "persp" : "ortho" }); };
const measure = () => { const { view, setView } = useStore.getState(); setView({ tool: view.tool === "measure" ? "turn" : "measure" }); };
/** SOLIDWORKS is building, or a dialog is open: no shortcut may work behind it. */
const waiting = () => {
  const s = useStore.getState();
  const b = useBackup.getState();
  return !!(s.job || s.busy || s.dialog || s.textQuestion || b.question || b.recovery.length || b.historyOpen);
};

function onKey(e: KeyboardEvent) {
  const el = e.target as HTMLElement;
  const typing = el.matches?.("input:not([type=checkbox]):not([type=radio]), textarea");
  const ctrl = e.ctrlKey || e.metaKey;
  const k = e.key.toLowerCase();
  const act = ((): (() => unknown) | null => {
    if (ctrl && k === "s") return () => saveProject(e.shiftKey);
    if (ctrl && k === "n") return newProject;
    if (ctrl && k === "o") return openProject;
    if (ctrl && k === "t") return flipTheme;
    if (ctrl && k === "b") return () => show("build");
    const paper = ctrl && !e.shiftKey ? ({ d: "drawing", r: "report", e: "sheet" } as const)[k] : undefined;
    if (paper) return () => { const s = useStore.getState(); if (s.design && !s.error) show(paper); };
    if (k === "f1") return () => show("handbook");
    if (ctrl && k === ",") return () => show("settings");
    if (ctrl && k >= "1" && k <= "7" && k.length === 1) return () => viewport.view?.(VIEWS[Number(k) - 1][0]);
    // numbers are stored while they are typed, so the app's undo is the one for the fields too
    if (ctrl && k === "z") return () => { if (typing) el.blur(); (e.shiftKey ? redo : undo)(); };
    if (ctrl && k === "y") return () => { if (typing) el.blur(); redo(); };
    if (!ctrl && !e.altKey && !typing && k === "p") return flipProjection;
    if (!ctrl && !e.altKey && !typing && k === "m") return measure;
    if (k === "escape" && !typing && useStore.getState().view.tool === "measure") return () => viewport.clearMeasure?.();
    if (k === " " && !typing && !el.matches?.("button, select, summary, input")) return turn;
    return null;
  })();
  if (!act) return;
  e.preventDefault();
  if (!waiting()) void act();
}

/** `known`: the picture is enough in a narrow window. */
function ToolButton({ icon, label, title, known, primary, disabled, onClick }: {
  icon: IconName; label?: string; title?: string; known?: boolean; primary?: boolean; disabled?: boolean; onClick: () => unknown;
}) {
  return (
    <button className={`tbtn${known ? " known" : ""}${primary ? " primary" : ""}`} title={title} aria-label={label ?? title} disabled={disabled} onClick={() => void onClick()}>
      <Icon name={icon} />
      {label && <span>{label}</span>}
    </button>
  );
}

function Shell({ children }: { children: ReactNode }) {
  const lang = useStore((s) => s.lang);
  return (
    <div className="shell">
      {children}
      <JobOverlay />
      <Dialogs />
      <BackupDialogs lang={lang} />
    </div>
  );
}

function SwState() {
  const sw = useStore((s) => s.sw);
  if (!sw) return null;
  const [state, text] = !sw.supported
    ? ["bad", sw.running ? t("SOLIDWORKS {version} is too old, 2026 or later is needed", { version: sw.version }) : t("SOLIDWORKS 2026 or later is not installed")]
    : sw.running
      ? ["on", sw.version ? t("Connected to SOLIDWORKS {version}", { version: sw.version }) : t("SOLIDWORKS is busy")]
      : ["off", t("SOLIDWORKS {year} is not running, it is started when needed", { year: sw.installed.at(-1) ?? "" })];
  return <span className={`sw ${state}`}><i />{text}</span>;
}

export default function App() {
  const s = useStore();
  const { project, message, design, error } = s;
  const working = !!(s.job || s.busy);
  const win = useWinState();

  useEffect(() => {
    startGear().catch((e: Error) => s.notify(e.message, true));
    void refreshSw();
    const timer = setInterval(() => { if (!document.hidden) void refreshSw(); }, SW_POLL_MS);
    window.addEventListener("keydown", onKey);
    return () => {
      clearInterval(timer);
      window.removeEventListener("keydown", onKey);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (!project) {
    return (
      <Shell>
        <MenuBar menus={[]} title="Vulcan Gear" />
        <div className="boot">{message?.text ?? t("Loading…")}</div>
      </Shell>
    );
  }
  const file = s.path ?? s.restored;
  const title = `${file ? baseName(file) : project.name}${isDirty(s) ? " •" : ""} — Vulcan Gear`;
  const drawn = !!design && !error;
  const ready = drawn && !design.issues.some((i) => i.level === "error");

  const files = recent().filter((p) => p !== s.path);
  const menus: Menu[] = [
    {
      label: t("File"),
      items: (): MenuItem[] => [
        { icon: "new", label: t("New"), hint: "Ctrl+N", run: newProject },
        { icon: "open", label: t("Open…"), hint: "Ctrl+O", run: openProject },
        { icon: "solidworks", label: t("Open from SOLIDWORKS"), run: openFromSolidworks, disabled: !s.sw?.running || !s.sw.supported },
        { icon: "save", label: t("Save"), hint: "Ctrl+S", run: () => saveProject() },
        { icon: "saveas", label: t("Save As…"), hint: "Ctrl+Shift+S", run: () => saveProject(true) },
        { icon: "history", label: t("Restore from backup…"), run: () => useBackup.setState({ historyOpen: true }) },
        { sep: true },
        ...files.map((p, i): MenuItem => ({ label: baseName(p), hint: String(i + 1), title: p, run: () => openRecent(p) })),
        ...(files.length ? [{ sep: true } as const] : []),
        { icon: "solidworks", label: t("Create in SOLIDWORKS…"), hint: "Ctrl+B", run: () => show("build"), disabled: !ready },
        { icon: "drawing", label: t("Drawing (DXF, DWG)…"), hint: "Ctrl+D", run: () => show("drawing"), disabled: !drawn },
        { icon: "report", label: t("Calculation report (Word)…"), hint: "Ctrl+R", run: () => show("report"), disabled: !drawn },
        { icon: "sheet", label: t("Data sheet (Excel, PDF)…"), hint: "Ctrl+E", run: () => show("sheet"), disabled: !drawn },
        { icon: "camera", label: t("Save the 3D view as a picture (PNG)…"), run: () => exportFile("png"), disabled: !drawn },
        { icon: "video", label: t("Save a video of the turning gears (MP4, GIF)…"), run: () => show("video"), disabled: !drawn },
        { icon: "stl", label: t("{name} as STL (3D printing)…", { name: gearName(project, Math.min(s.active, partCount(project))) }), run: exportStl, disabled: !drawn },
        { sep: true },
        { icon: "settings", label: t("Settings…"), hint: "Ctrl+,", run: () => show("settings") },
        ...(s.desktop ? [{ icon: "exit", label: t("Exit"), hint: "Alt+F4", run: closeWindow } satisfies MenuItem] : []),
      ],
    },
    {
      label: t("Edit"),
      items: (): MenuItem[] => [
        { icon: "undo", label: t("Undo"), hint: "Ctrl+Z", run: undo, disabled: !s.past.length },
        { icon: "redo", label: t("Redo"), hint: "Ctrl+Y", run: redo, disabled: !s.future.length },
      ],
    },
    {
      label: t("View"),
      items: (): MenuItem[] => [
        { icon: "fit", label: t("Fit"), hint: "F", run: () => viewport.fit?.() },
        ...VIEWS.map(([name, label], i): MenuItem => ({ icon: name, label: t(label), hint: `Ctrl+${i + 1}`, run: () => viewport.view?.(name) })),
        { sep: true },
        { icon: "persp", label: t("Perspective"), hint: "P", run: flipProjection, checked: s.view.projection === "persp" },
        ...STYLES.map(([style, label]): MenuItem => ({ icon: style, label: t(label), run: () => s.setView({ style }), checked: s.view.style === style })),
        { sep: true },
        { icon: "play", label: t("Rotate the gears"), hint: t("Space"), run: turn, checked: s.turning },
        { icon: "measure", label: t("Measure"), hint: "M", run: measure, checked: s.view.tool === "measure" },
        { icon: "caliper", label: t("Check a made gear…"), run: () => show("measured"), disabled: !drawn },
        { sep: true },
        { icon: "theme", label: t("Toggle theme"), hint: "Ctrl+T", run: flipTheme },
      ],
    },
    {
      label: t("Help"),
      items: (): MenuItem[] => [
        { icon: "handbook", label: t("Handbook: gears and how they are calculated"), hint: "F1", run: () => show("handbook") },
        { icon: "keys", label: t("Mouse & keyboard"), run: () => show("keys") },
        { sep: true },
        { icon: "about", label: t("About Vulcan Gear"), run: () => show("about") },
      ],
    },
  ];

  return (
    <Shell>
      <MenuBar menus={menus} title={title} disabled={working} />
      <nav className="toolbar" inert={working}>
        <ToolButton icon="new" label={t("New")} title={`${t("New")} (Ctrl+N)`} known onClick={newProject} />
        <ToolButton icon="open" label={t("Open")} title={`${t("Open")} (Ctrl+O)`} known onClick={openProject} />
        <ToolButton icon="save" label={t("Save")} title={`${t("Save")} (Ctrl+S)`} known onClick={() => saveProject()} />
        <span className="sep" />
        <ToolButton icon="undo" title={`${t("Undo")} (Ctrl+Z)`} onClick={undo} disabled={!s.past.length} />
        <ToolButton icon="redo" title={`${t("Redo")} (Ctrl+Y)`} onClick={redo} disabled={!s.future.length} />
        <span className="sep" />
        <ToolButton icon="solidworks" label={t("Create in SOLIDWORKS")} primary disabled={!ready}
          title={ready ? `${t("Create in SOLIDWORKS")} (Ctrl+B)` : t("Correct the errors first")} onClick={() => show("build")} />
        <span className="sep" />
        <ToolButton icon="drawing" label={t("Drawing")} title={`${t("Drawing (DXF, DWG)…")} (Ctrl+D)`} disabled={!drawn} onClick={() => show("drawing")} />
        <ToolButton icon="report" label={t("Word report")} title={`${t("How every number is calculated, with formulas")} (Ctrl+R)`} disabled={!drawn} onClick={() => show("report")} />
        <ToolButton icon="sheet" label={t("Data sheet")} title={`${t("Data sheet (Excel, PDF)…")} (Ctrl+E)`} disabled={!drawn} onClick={() => show("sheet")} />
        <span className="sep" />
        <ToolButton icon="handbook" label={t("Handbook")} title={`${t("Handbook: gears and how they are calculated")} (F1)`} onClick={() => show("handbook")} />
      </nav>
      <main className="body" inert={working}>
        <Inputs key={s.doc} project={project} />
        <Viewport3D />
        <Results />
      </main>
      <footer className="status">
        <span className={message?.error ? "err" : ""} title={message?.text}>{message?.text ?? s.path ?? t("unsaved")}</span>
        <SwState />
      </footer>
      {win ? null : <title>{title}</title>}
    </Shell>
  );
}
