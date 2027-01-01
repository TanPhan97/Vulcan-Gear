import { type Lang, t, trError } from "./i18n";
import type { BuildJob, Chapter, Design, DrawingOptions, FileKind, Material, MeasuredKey, MeasuredResult, Message, Project, SwStatus } from "./types";

/** The server refused; 409: the file changed outside this window. */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

async function call<T>(url: string, body?: unknown, method = "POST"): Promise<T> {
  const r = await fetch(url, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  }).catch(() => {
    throw new Error(t("Vulcan Gear does not answer. Close the window and start it again; unsaved work is offered again."));
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new ApiError(typeof data.detail === "string" ? trError(data.detail) : `HTTP ${r.status}`, r.status);
  return data as T;
}

export interface Opened {
  project: Project;
  path: string | null;
  restored: string | null;
  rev: string | null;
}

export interface BuildOrder {
  folder: string;
  gears: number[];
  assembly: boolean;
  keys: boolean;
  /** belt or chain too */
  loop: boolean;
  /** ... of single teeth or links that follow the wheels */
  moving: boolean;
  /** into the files of project.links */
  update: boolean;
  step: boolean;
}

export const api = {
  health: () => call<{ version: string }>("/api/health", undefined, "GET"),
  /** `open`: the file that the program was started with, `solidworks`: it was started from there; told once. */
  state: () => call<{ desktop: boolean; project: Project; materials: Material[]; open: string | null; solidworks: boolean }>("/api/state", undefined, "GET"),
  /** `detail`: how fine curves are; 0 = as the 3D view needs it, 4 = for files. */
  compute: (project: Project, detail = 0) => call<{ error: Message | null; design: Design | null }>("/api/compute", { project, detail }),
  /** `source`: of a backup copy, the project file it belongs to. */
  open: (path: string, source?: string) => call<Opened>("/api/open", { path, source }),
  save: (body: { project: Project; path: string; current: string | null; rev: string | null; overwrite: boolean }) =>
    call<{ path: string; rev: string }>("/api/save", body),
  dialog: (kind: "open_project" | "save_project" | "folder" | "export", folder = "", name = "", ext: FileKind | "" = "") =>
    call<{ path: string | null }>(`/api/dialog/${kind}`, { folder, name, ext }),
  /** Smallest standard module that carries the load; null when there is none. */
  suggest: (project: Project) => call<{ module: number | null }>("/api/suggest", { project }),
  /** `values`: 0 = not measured. */
  measured: (project: Project, gear: number, values: Record<MeasuredKey, number>) =>
    call<{ error: Message | null; result: MeasuredResult | null }>("/api/measured", { project, gear, values }),
  drawing: (project: Project, options: DrawingOptions, lang: Lang) =>
    call<{ error: Message | null; svg?: string; scale?: number; section?: boolean }>("/api/drawing", { project, options, lang }),
  /** HTML with everything escaped that the user has typed. */
  preview: (body: { project: Project; what: "report" | "sheet"; lang: Lang; notes: string[]; picture: string }) =>
    call<{ error: Message | null; html: string }>("/api/preview", body),
  handbook: (lang: Lang) => call<Chapter[]>(`/api/handbook?lang=${lang}`, undefined, "GET"),
  chapter: (key: string, lang: Lang) => call<{ html: string }>(`/api/handbook/${key}?lang=${lang}`, undefined, "GET"),
  /** The project of the worked example. */
  example: (key: string, lang: Lang) => call<Project>(`/api/handbook/${key}/example?lang=${lang}`, undefined, "GET"),
  /** `handbook`: the whole handbook instead of the report. `picture`: data URL of the PNG, STL, MP4 or GIF that the window has made. */
  export: (body: { project: Project; path: string; options?: DrawingOptions; lang: Lang; overwrite: boolean; notes: string[]; picture: string; handbook?: boolean }) =>
    call<{ error: Message | null; path: string | null; exists?: string }>("/api/export", body),
  /** Opens a file that was written with `export`. */
  show: (path: string) => call<unknown>("/api/show", { path }),
  swStatus: () => call<SwStatus>("/api/sw/status", undefined, "GET"),
  /** The project of the part or assembly in front in SOLIDWORKS. */
  openFromSw: () => call<{ error: Message | null; project: Project | null }>("/api/sw/open", {}),
  /** The panel in the Task Pane of SOLIDWORKS. */
  addin: () => call<{ available: boolean; on: boolean }>("/api/sw/addin", undefined, "GET"),
  setAddin: (on: boolean, lang: Lang) => call<{ available: boolean; on: boolean }>("/api/sw/addin", { on, lang }),
  build: (body: { project: Project } & BuildOrder) => call<BuildJob>("/api/sw/build", body),
  job: () => call<BuildJob>("/api/sw/job", undefined, "GET"),
  cancelBuild: () => call<unknown>("/api/sw/cancel", {}),
};
