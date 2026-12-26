/**
 * Unsaved work: the question before it is dropped, the recovery copy every few minutes and what is
 * offered after a crash. Backend: backup.py (what is kept where) and webwindow.py (closing the
 * window). The app describes itself with `startBackup(host)` and calls `backupChanged()` whenever
 * its documents may have changed.
 */
import { create } from "zustand";
import { getLang, t } from "../i18n";
import { type BackupStatus, backupApi, type RecoveryCopy } from "./client";

export interface UnsavedDoc {
  /** Stays the same while the document is open. */
  id: string;
  name: string;
  /** Its file; null when it was never saved. */
  source: string | null;
  /** What a recovery copy depends on; a changed document has at least one other (!==) entry. */
  stamp: unknown[];
  /** What the recovery copy holds. */
  content: () => unknown;
  /** Resolves to false when it could not be saved or the user cancelled. */
  save: () => Promise<boolean>;
}

export interface BackupHost {
  unsaved: () => UnsavedDoc[];
  /** Opens a version or recovery copy as an unsaved document; false (after a message) if it can't. */
  openCopy: (copy: { path: string; source: string; name: string; time: string }) => Promise<boolean>;
  /** The file of the active document. */
  currentFile: () => string | null;
  /** Windows folder dialog; null when it was cancelled or there is none (browser). */
  pickFolder: (start: string) => Promise<string | null>;
  hasFolderDialog: () => boolean;
  /** A question before the window closes while something still runs (a render); "" if nothing does. */
  running?: () => string;
  /**
   * Before the window closes: finishes saves that the app makes by itself, so that nobody is asked.
   * False: the user was asked something and goes on working.
   */
  flush?: () => Promise<boolean>;
  /** What happens to a version that is opened from the history, where it is not an unsaved copy. */
  restoreHint?: () => string;
}

export interface Choice {
  id: string;
  label: string;
}

/** A question or, with one choice and no Cancel button, a message. */
export interface Question {
  title: string;
  text: string;
  /** The first one is the default button. */
  choices: Choice[];
  cancel: boolean;
  answer: (id: string | null) => void;
}

interface BackupStore {
  status: BackupStatus | null;
  question: Question | null;
  /** Copies in the recovery dialog, which is open while there are any. */
  recovery: RecoveryCopy[];
  historyOpen: boolean;
}

export const useBackup = create<BackupStore>(() => ({
  status: null,
  question: null,
  recovery: [],
  historyOpen: false,
}));

/** js_api of the desktop window (desktop.py); absent in a browser. */
interface DesktopApi {
  doc_state?: (dirty: boolean, lang: string) => Promise<unknown>;
  close_now?: () => Promise<unknown>;
  copies_written?: () => Promise<unknown>;
}
type BackupWindow = Window & {
  pywebview?: { api?: DesktopApi };
  __vulcanClose?: () => boolean;
  __vulcanAutosave?: () => boolean;
};
const desktop = () => (window as BackupWindow).pywebview?.api;

const TICK_MS = 5_000;
const NO_HOST: BackupHost = {
  unsaved: () => [],
  openCopy: async () => false,
  currentFile: () => null,
  pickFolder: async () => null,
  hasFolderDialog: () => false,
};

let host = NO_HOST;
/** Unsaved documents: since when, or when and of what the last recovery copy was made. */
const tracked = new Map<string, { at: number; stamp: unknown[] | null }>();
let reported = "";
/** Requests about copies run one after the other: a "drop" never overtakes the copy before it. */
let queue: Promise<unknown> = Promise.resolve();

function enqueue<T>(job: () => Promise<T>): Promise<T> {
  const run = queue.then(job, job);
  queue = run.catch(() => undefined);
  return run;
}

export const backupHost = () => host;

/**
 * Call it once, when the page can open documents. `ready`: work that a crash left behind is offered
 * after it, for example when the last documents are open again.
 */
export async function startBackup(h: BackupHost, ready?: Promise<unknown>): Promise<void> {
  host = h;
  const w = window as BackupWindow;
  w.__vulcanClose = () => {
    void closeWindow();
    return true;
  };
  w.__vulcanAutosave = () => {
    void copyNow().finally(() => desktop()?.copies_written?.());
    return true;
  };
  window.addEventListener("pywebviewready", () => {
    reported = "";
    backupChanged();
  });
  window.setInterval(() => void copyDue(), TICK_MS);
  backupChanged();
  useBackup.setState({ status: await backupApi.status() });
  await ready?.catch(() => undefined);
  useBackup.setState({ recovery: await backupApi.recovery() });
}

/** The documents may have changed: keeps the desktop window and the recovery copies up to date. */
export function backupChanged(): void {
  const docs = new Set(host.unsaved().map((d) => d.id));
  const ask = docs.size > 0 || !!host.running?.();
  for (const [id, last] of tracked) {
    if (docs.has(id)) continue;
    tracked.delete(id); // saved, closed or discarded
    if (last.stamp) void enqueue(() => backupApi.drop(id)).catch(() => undefined);
  }
  for (const id of docs) if (!tracked.has(id)) tracked.set(id, { at: Date.now(), stamp: null });
  const state = `${ask} ${getLang()}`;
  if (state === reported || !desktop()?.doc_state) return;
  reported = state;
  void desktop()?.doc_state?.(ask, getLang());
}

// --- questions --------------------------------------------------------------------------------

let asked: Promise<unknown> = Promise.resolve();

/** The id of the chosen button; null: cancelled (also by a newer question). */
export function ask(title: string, text: string, choices: Choice[], cancel = true): Promise<string | null> {
  useBackup.getState().question?.answer(null);
  const answered = new Promise<string | null>((resolve) => {
    const answer = (id: string | null) => {
      useBackup.setState({ question: null });
      resolve(id);
    };
    useBackup.setState({ question: { title, text, choices, cancel, answer } });
  });
  asked = answered;
  return answered;
}

/** Instead of window.alert. Waits until an open question is answered. */
export async function tell(title: string, text: string): Promise<void> {
  while (useBackup.getState().question) await asked;
  await ask(title, text, [{ id: "ok", label: "OK" }], false);
}

/** `docs` are about to be dropped: offers to save them first. False: keep them open. */
export async function mayDiscard(docs: UnsavedDoc[] = host.unsaved()): Promise<boolean> {
  if (!docs.length) return true;
  const text = t("Save the changes to {name}?", { name: docs.map((d) => d.name).join(", ") });
  const answer = await ask(t("Unsaved changes"), text, [
    { id: "save", label: t("Save") },
    { id: "discard", label: t("Don't save") },
  ]);
  if (answer !== "save") return answer === "discard";
  for (const d of docs) if (!(await d.save())) return false;
  return true;
}

/** Closes the desktop window after asking for unsaved work (webwindow.py calls this too). */
export async function closeWindow(): Promise<void> {
  const running = host.running?.();
  if (running) {
    const close = [{ id: "close", label: t("Close anyway") }];
    if ((await ask(t("Still running"), running, close)) !== "close") return;
  }
  // what an error left unsaved is asked for below
  if (host.flush && !(await host.flush().catch(() => true))) return;
  if (await mayDiscard()) await desktop()?.close_now?.();
}

// --- recovery copies --------------------------------------------------------------------------

const same = (a: unknown[] | null, b: unknown[]) =>
  a?.length === b.length && b.every((x, i) => x === a[i]);

async function copy(d: UnsavedDoc): Promise<boolean> {
  const stamp = d.stamp;
  const body = { doc: d.id, name: d.name, source: d.source, content: d.content() };
  let saved = false;
  try {
    ({ saved } = await enqueue(() => backupApi.autosave(body)));
  } catch {
    /* the server says why in the settings (last_error) */
  }
  if (tracked.has(d.id)) {
    // failed: the next try is due after the same time again
    tracked.set(d.id, { at: Date.now(), stamp: saved ? stamp : tracked.get(d.id)!.stamp });
  } else if (saved) {
    void enqueue(() => backupApi.drop(d.id)).catch(() => undefined); // saved or closed meanwhile
  }
  return saved;
}

/** Copies the documents whose last copy is older than the time in the settings. */
export async function copyDue(now = Date.now()): Promise<void> {
  const s = useBackup.getState().status;
  if (!s?.autosave) return;
  for (const d of host.unsaved()) {
    const last = tracked.get(d.id);
    if (last && now - last.at >= s.minutes * 60_000 && !same(last.stamp, d.stamp)) await copy(d);
  }
}

/** Copies every unsaved document now. True when all copies were written. */
export async function copyNow(): Promise<boolean> {
  let all = true;
  for (const d of host.unsaved()) {
    if (!same(tracked.get(d.id)?.stamp ?? null, d.stamp)) all = (await copy(d)) && all;
  }
  return all;
}

/** Opens unsaved work that a crash left behind. The old copy goes when this session has its own. */
export async function recover(r: RecoveryCopy): Promise<boolean> {
  if (!(await host.openCopy(r))) return false;
  backupChanged();
  if (host.unsaved().length && (await copyNow())) await backupApi.discard(r.id);
  return true;
}

export async function changeBackup(s: Parameters<typeof backupApi.change>[0]): Promise<void> {
  useBackup.setState({ status: await backupApi.change(s) });
  if (s.autosave === false) {
    for (const [id, last] of tracked) {
      if (last.stamp) await enqueue(() => backupApi.drop(id));
      tracked.set(id, { at: Date.now(), stamp: null });
    }
  }
}
