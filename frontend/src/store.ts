import { create } from "zustand";
import { partCount } from "./kinds";
import { getLang, type Lang, setLangValue } from "./i18n";
import { applyTheme, loadTheme, type ThemeName } from "./theme";
import type { BuildJob, Design, Links, Material, Message, Project, SwStatus, TrainGear } from "./types";

export type DialogName = "settings" | "about" | "keys" | "build" | "drawing" | "report" | "sheet" | "handbook" | "video" | "measured";

/** How the 3D view shows the gears. Kept from one start of the program to the next, except the tools. */
export interface ViewState {
  projection: "persp" | "ortho";
  style: "edges" | "shaded" | "hidden" | "wire";
  grid: boolean;
  circles: boolean; // pitch and base circles, axes
  others: boolean; // the gears that are not edited are transparent
  section: "" | "x" | "y" | "z";
  cut: number; // place of the section plane, 0...1
  flip: boolean;
  explode: number; // 0...1
  speed: number; // teeth of gear 1 per second
  tool: "turn" | "move" | "measure"; // what dragging a gear does; measure: two clicks
}

/** One line of text that the user is asked for. */
export interface TextQuestion {
  title: string;
  label: string;
  answer: (text: string | null) => void;
}

interface Store {
  desktop: boolean;
  project: Project | null;
  saved: Project | null; // as it is in the file, or as it was made
  path: string | null;
  restored: string | null; // the project file that an opened backup copy belongs to
  rev: string | null; // of the file when it was read or written
  doc: string; // another one for each project that is opened
  past: Project[];
  future: Project[];
  design: Design | null; // the last one that worked stays in the 3D view
  error: Message | null; // why the present numbers make no gear
  sw: SwStatus | null;
  job: BuildJob | null; // while SOLIDWORKS builds
  busy: string | null; // a file is being written
  materials: Material[];
  message: { text: string; error: boolean } | null;
  dialog: DialogName | null;
  chapter: string; // of the handbook; "": the one about the kind of the project
  textQuestion: TextQuestion | null;
  lang: Lang;
  theme: ThemeName;
  active: number; // part that is edited, from 1
  hidden: number[]; // parts that are not shown; 0: the belt or chain
  turning: boolean;
  view: ViewState;
  setView: (patch: Partial<ViewState>) => void;
  setLang: (l: Lang) => void;
  setTheme: (n: ThemeName) => void;
  notify: (text: string, error?: boolean) => void;
}

const VIEW_KEY = "vgear.view";
const VIEW: ViewState = {
  projection: "persp", style: "edges", grid: false, circles: false, others: false, section: "", cut: 0.5, flip: false,
  explode: 0, speed: 0.7, tool: "turn",
};

export function loadView(): ViewState {
  try {
    const v = JSON.parse(localStorage.getItem(VIEW_KEY) ?? "{}") as Partial<ViewState>;
    const known = (k: "projection" | "style", all: string[]) => (all.includes(v[k] ?? "") ? { [k]: v[k] } : {});
    return {
      ...VIEW, ...known("projection", ["persp", "ortho"]), ...known("style", ["edges", "shaded", "hidden", "wire"]),
      grid: v.grid === true, circles: v.circles === true,
    };
  } catch {
    return VIEW;
  }
}

export const useStore = create<Store>((set) => ({
  desktop: false,
  project: null,
  saved: null,
  path: null,
  restored: null,
  rev: null,
  doc: "",
  past: [],
  future: [],
  design: null,
  error: null,
  sw: null,
  job: null,
  busy: null,
  materials: [],
  message: null,
  dialog: null,
  chapter: "",
  textQuestion: null,
  lang: getLang(),
  theme: loadTheme(),
  active: 1,
  hidden: [],
  turning: false,
  view: loadView(),
  setView: (patch) => set((s) => {
    const view = { ...s.view, ...patch };
    try { localStorage.setItem(VIEW_KEY, JSON.stringify(view)); } catch { /* storage blocked */ }
    return { view };
  }),
  setLang: (lang) => {
    setLangValue(lang);
    set({ lang, message: null }); // the message is in the other language
  },
  setTheme: (theme) => {
    applyTheme(theme);
    set({ theme });
  },
  notify: (text, error = false) => set({ message: { text, error } }),
}));

export const isDirty = (s: Pick<Store, "project" | "saved" | "restored">) =>
  !!s.project && (!!s.restored || (s.project !== s.saved && JSON.stringify(s.project) !== JSON.stringify(s.saved)));

/** Another project in the window. */
export function load(p: Project, from: { path?: string | null; restored?: string | null; rev?: string | null } = {}): void {
  lastEdit = { key: "", at: 0 };
  const { view } = useStore.getState();
  useStore.setState({
    view: { ...view, section: "", explode: 0, tool: "turn" }, hidden: [],
    project: p, saved: p, path: from.path ?? null, restored: from.restored ?? null, rev: from.rev ?? null,
    doc: crypto.randomUUID(), past: [], future: [], message: null, active: 1,
  });
}

// --- changes ----------------------------------------------------------------------------------------

const MERGE_MS = 1000;
const STEPS = 200;
let lastEdit = { key: "", at: 0 };

function change(next: Project, key: string): void {
  const now = Date.now();
  const merge = !!key && key === lastEdit.key && now - lastEdit.at < MERGE_MS; // typing "24" is one step
  lastEdit = { key, at: now };
  useStore.setState((s) => ({
    project: next, future: [], message: null,
    past: merge || !s.project ? s.past : [...s.past.slice(-STEPS), s.project],
  }));
}

/** `key`: edits with the same one that follow each other quickly are one step for undo; "" is always a new step. */
export function edit(patch: Partial<Project>, key = Object.keys(patch).join()): void {
  const p = useStore.getState().project;
  if (p) change({ ...p, ...patch }, key);
}

/** Part n: a gear of the train, or gear1...gear4. */
export function editGear(n: number, patch: Partial<TrainGear>): void {
  const p = useStore.getState().project;
  if (!p) return;
  const key = `${p.kind === "train" ? "train" : "gear"}${n}.${Object.keys(patch).join()}`;
  if (p.kind === "train") change({ ...p, train: p.train.map((g, i) => (i === n - 1 ? { ...g, ...patch } : g)) }, key);
  else {
    const name = `gear${n as 1 | 2 | 3 | 4}` as const;
    change({ ...p, [name]: { ...p[name], ...patch } }, key);
  }
}

/** The files that SOLIDWORKS has just written. Nothing to undo: the files are there. */
export function setLinks(links: Links): void {
  useStore.setState((s) => (s.project ? { project: { ...s.project, links } } : {}));
}

function step(s: Store, to: Project): Partial<Store> {
  lastEdit = { key: "", at: 0 };
  return { project: { ...to, links: s.project!.links }, active: Math.min(s.active, partCount(to)) };
}

export function undo(): void {
  useStore.setState((s) => (s.past.length && s.project
    ? { ...step(s, s.past.at(-1)!), past: s.past.slice(0, -1), future: [s.project, ...s.future] } : {}));
}

export function redo(): void {
  useStore.setState((s) => (s.future.length && s.project
    ? { ...step(s, s.future[0]), future: s.future.slice(1), past: [...s.past, s.project] } : {}));
}

/** Asks for one line of text; null when it was cancelled or left empty. */
export function askText(title: string, label: string): Promise<string | null> {
  useStore.getState().textQuestion?.answer(null);
  return new Promise((resolve) => {
    const answer = (text: string | null) => {
      useStore.setState({ textQuestion: null });
      resolve(text?.trim() || null);
    };
    useStore.setState({ textQuestion: { title, label, answer } });
  });
}
