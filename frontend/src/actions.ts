/** Everything the user does to the project, apart from typing numbers (store.ts). */
import { api, ApiError, type BuildOrder } from "./api";
import { ask, mayDiscard, tell } from "./backup/session";
import { t, tr } from "./i18n";
import { buildSolid } from "./gearMesh";
import { gearName, shortName } from "./kinds";
import { forget, remember } from "./recent";
import { dataUrl, stlOf } from "./stl";
import { askText, edit, load, setLinks, useStore } from "./store";
import type { BuildJob, DrawingOptions, FileKind, Project } from "./types";
import { viewport } from "./viewportBridge";

const errorText = (e: unknown) => (e instanceof Error ? e.message : String(e));
const say = (text: string, error = false) => useStore.getState().notify(text, error);
export const baseName = (path: string) => path.split(/[\\/]/).pop() ?? path;
const folderOf = (path: string | null) => path?.replace(/[\\/][^\\/]*$/, "") ?? "";

// --- calculation ------------------------------------------------------------------------------------

let turn = 0;

/** Asks the server for the design of the present numbers; an answer that is no longer wanted is dropped. */
export async function compute(project: Project): Promise<void> {
  const mine = ++turn;
  try {
    const r = await api.compute(project);
    if (mine !== turn) return;
    useStore.setState((s) => ({ error: r.error, design: r.design ?? s.design }));
  } catch (e) {
    if (mine === turn) useStore.setState({ error: { text: errorText(e), vars: {} } });
  }
}

let timer: ReturnType<typeof setTimeout> | undefined;
useStore.subscribe((s, before) => {
  if (!s.project || s.project === before.project) return;
  clearTimeout(timer);
  const p = s.project;
  timer = setTimeout(() => void compute(p), before.project ? 60 : 0);
});

// --- project ----------------------------------------------------------------------------------------

/** A path from the Windows dialog, or typed when the app runs in a browser. */
async function pickPath(kind: "open_project" | "save_project", label: string): Promise<string | null> {
  const { desktop, path, restored, project } = useStore.getState();
  if (!desktop) return askText(t("File path"), label);
  const file = path ?? restored;
  try {
    return (await api.dialog(kind, folderOf(file), file ? baseName(file) : project?.name)).path;
  } catch (e) {
    await tell(t("File path"), errorText(e));
    return null;
  }
}

export async function start(): Promise<void> {
  const s = await api.state();
  useStore.setState({ desktop: s.desktop, materials: s.materials });
  load(s.project);
  if (s.open) await open(s.open);
  else if (s.solidworks) await takeFromSolidworks();
}

export async function newProject(): Promise<void> {
  if (!(await mayDiscard())) return;
  await start().catch((e) => say(errorText(e), true));
}

async function open(path: string, source?: string): Promise<boolean> {
  try {
    const r = await api.open(path, source);
    load(r.project, r);
    if (r.path === null) useStore.setState({ saved: null }); // a copy is unsaved work
    else remember(r.path);
    return true;
  } catch (e) {
    forget(path);
    await tell(t("The project could not be opened"), errorText(e));
    return false;
  }
}

export async function openProject(): Promise<void> {
  if (!(await mayDiscard())) return;
  const path = await pickPath("open_project", t("Path to the .vgear project:"));
  if (path) await open(path);
}

async function takeFromSolidworks(): Promise<void> {
  try {
    const r = await api.openFromSw();
    if (r.error) return await tell(t("Open from SOLIDWORKS"), tr(r.error));
    load(r.project!);
    useStore.setState({ saved: null }); // it is in the part, not in a .vgear file
    say(t("Opened from SOLIDWORKS: {name}", { name: r.project!.name }));
  } catch (e) {
    await tell(t("Open from SOLIDWORKS"), errorText(e));
  }
}

export async function openFromSolidworks(): Promise<void> {
  if (await mayDiscard()) await takeFromSolidworks();
}

export async function openRecent(path: string): Promise<void> {
  if (await mayDiscard()) await open(path);
}

/** Opens an earlier version or a recovery copy as an unsaved project. */
export async function openCopy(copy: { path: string; source: string }): Promise<boolean> {
  return (await mayDiscard()) && open(copy.path, copy.source);
}

export async function saveProject(saveAs = false): Promise<boolean> {
  const { project, path: current, rev } = useStore.getState();
  if (!project) return false;
  const path = (saveAs ? null : current) ?? (await pickPath("save_project", t("Save the project as (.vgear):")));
  if (!path) return false;
  for (let overwrite = false; ; overwrite = true) {
    try {
      const r = await api.save({ project, path, current, rev, overwrite });
      useStore.setState({ saved: project, path: r.path, rev: r.rev, restored: null });
      remember(r.path);
      say(t("Saved: {path}", { path: r.path }));
      return true;
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 409)) {
        await tell(t("The project could not be saved"), errorText(e));
        return false;
      }
    }
    const text = t("{name} was changed outside this window after it was opened, for example in a second window.\n\nOverwrite: your version replaces it; the other one stays in the backups.\nOpen the changed file: your unsaved changes are dropped.", { name: baseName(path) });
    const answer = await ask(t("File changed"), text, [
      { id: "overwrite", label: t("Overwrite") },
      { id: "reload", label: t("Open the changed file") },
    ]);
    if (answer === "reload") void open(path);
    if (answer !== "overwrite") return false;
  }
}

// --- files for others -------------------------------------------------------------------------------

/** Warnings of the design, for the report. */
export function notes(): string[] {
  const { project, design } = useStore.getState();
  return project && design ? design.issues.map((i) => (i.gear ? `${gearName(project, i.gear)}: ` : "") + tr(i)) : [];
}

/** Asks for the file name and writes the file; the extension says what is written. `picture`: the 3D view of the preview. */
export async function exportFile(ext: FileKind, options?: DrawingOptions, picture = "", name = "", handbook = false): Promise<boolean> {
  const { project, desktop, path: file, restored, lang, busy } = useStore.getState();
  if (!project || busy) return false;
  const near = file ?? restored;
  let path: string | null;
  try {
    path = desktop
      ? (await api.dialog("export", folderOf(near), handbook ? name : (near ? baseName(near).replace(/\.vgear$/i, "") : project.name) + name, ext)).path
      : await askText(t("File path"), t("Save as (.{ext}):", { ext }));
  } catch (e) {
    await tell(t("File path"), errorText(e));
    return false;
  }
  if (!path) return false;
  if (!path.toLowerCase().endsWith(`.${ext}`)) path = `${path}.${ext}`;
  if (ext === "png") picture = viewport.picture?.(false) ?? "";
  for (let overwrite = desktop; ; overwrite = true) { // the Windows dialog has asked already
    useStore.setState({ busy: t("Writing {name}…", { name: baseName(path) }) });
    let r: Awaited<ReturnType<typeof api.export>>;
    try {
      r = await api.export({ project, path, options, lang, overwrite, notes: notes(), picture, handbook });
    } catch (e) {
      useStore.setState({ busy: null });
      await tell(t("The file could not be written"), errorText(e));
      return false;
    }
    useStore.setState({ busy: null });
    if (r.error) {
      await tell(t("The file could not be written"), tr(r.error));
      return false;
    }
    if (r.path) {
      say(t("Saved: {path}", { path: r.path }));
      const answer = await ask(t("File written"), r.path, [{ id: "open", label: t("Open the file") }, { id: "close", label: t("Close") }], false);
      if (answer === "open") await api.show(r.path).catch((e) => tell(t("File path"), errorText(e)));
      return true;
    }
    const answer = await ask(t("File path"), t("{name} already exists.", { name: r.exists ?? "" }), [{ id: "yes", label: t("Overwrite") }]);
    if (answer !== "yes") return false;
  }
}

export const exportHandbook = () => exportFile("docx", undefined, "", t("Gear design handbook"), true);

/** The worked example of a chapter as a new, unsaved project. */
export async function openExample(key: string): Promise<boolean> {
  if (!(await mayDiscard())) return false;
  try {
    load(await api.example(key, useStore.getState().lang));
    return true;
  } catch (e) {
    await tell(t("The project could not be opened"), errorText(e));
    return false;
  }
}

/** The part that is edited, for 3D printing. */
export async function exportStl(): Promise<void> {
  const { project, design, active } = useStore.getState();
  if (!project || !design) return;
  const n = Math.min(active, design.gears.length);
  try {
    const fine = (await api.compute(project, 3)).design;
    if (fine) await exportFile("stl", undefined, await dataUrl(stlOf(buildSolid(fine.gears[n - 1]).positions), "model/stl"), ` - ${shortName(project, n)}`);
  } catch (e) {
    await tell(t("The file could not be written"), errorText(e));
  }
}

/** Takes over the smallest module that carries the load. */
export async function suggestModule(): Promise<void> {
  const { project } = useStore.getState();
  if (!project) return;
  try {
    const { module } = await api.suggest(project);
    if (useStore.getState().project !== project) return;
    if (module === null) say(t("No standard module up to 25 mm carries this load"), true);
    else {
      edit({ module });
      say(t("Smallest module that carries the load: {m} mm", { m: module }));
    }
  } catch (e) {
    say(errorText(e), true);
  }
}

// --- SOLIDWORKS -------------------------------------------------------------------------------------

export async function refreshSw(): Promise<void> {
  if (useStore.getState().job) return;
  const sw = await api.swStatus().catch(() => null);
  if (sw) useStore.setState({ sw });
}

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

export async function build(order: BuildOrder): Promise<void> {
  const { project } = useStore.getState();
  if (!project) return;
  let job: BuildJob;
  try {
    job = await api.build({ project, ...order });
    useStore.setState({ job, dialog: null });
    while (job.running) {
      await wait(300);
      job = await api.job();
      useStore.setState({ job });
    }
  } catch (e) {
    useStore.setState({ job: null });
    await tell(t("SOLIDWORKS"), errorText(e));
    return;
  }
  useStore.setState({ job: null });
  void refreshSw();
  if (job.error) {
    if (job.error.text === "Cancelled") say(t("Cancelled"));
    else await tell(t("SOLIDWORKS could not build the gears"), tr(job.error));
    return;
  }
  const r = job.result!;
  if (Object.keys(r.links.parts).length && useStore.getState().project?.id === project.id) setLinks(r.links);
  const lines = r.parts.map((p) => t("{name}: volume {v} mm³, {d} % from the calculated one", {
    name: p.title, v: p.volume.toFixed(2), d: (p.deviation * 100).toFixed(3),
  }));
  if (r.assembly) lines.push(baseName(r.assembly));
  if (order.folder || order.update) {
    lines.push("", t("Saved in {path}", { path: r.links.folder || order.folder }));
    lines.push(t("Save the project too: it remembers these files, so that they can be updated later."));
  }
  if (r.warnings.length) lines.push("", ...r.warnings.map((w) => {
    const mate = /^Mate "(.*)" could not be placed$/.exec(w);
    return mate ? t("Mate \"{name}\" could not be placed", { name: mate[1] }) : t(w);
  }));
  await tell(t("Finished in SOLIDWORKS"), lines.join("\n"));
}
