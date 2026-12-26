import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { RecoveryCopy } from "./client";
import type { BackupHost, UnsavedDoc } from "./session";

/** Requests the page sent, e.g. "POST /autosave". */
let sent: { path: string; body: Record<string, unknown> }[] = [];
let answers: Record<string, unknown> = {};
let desktopCalls: unknown[][] = [];
let docs: UnsavedDoc[] = [];
let session: typeof import("./session");

const STATUS = { autosave: true, minutes: 5, versions: true, keep: 20, folder: "", last_error: "" };
const doc = (id: string, more: Partial<UnsavedDoc> = {}): UnsavedDoc => ({
  id,
  name: id.toUpperCase(),
  source: null,
  stamp: [1],
  content: () => ({ id }),
  save: async () => true,
  ...more,
});
const paths = () => sent.map((s) => s.path);

beforeEach(async () => {
  vi.resetModules();
  vi.useFakeTimers();
  sent = [];
  docs = [];
  desktopCalls = [];
  answers = { "GET ": STATUS, "POST /recovery": [], "POST /autosave": { saved: true } };
  vi.stubGlobal("fetch", async (url: string, init: { method: string; body?: string }) => {
    const path = `${init.method} ${url.replace("/api/backup", "")}`;
    if (init.method !== "GET") sent.push({ path, body: JSON.parse(init.body!) });
    return { ok: true, status: 200, json: async () => answers[path] ?? {} };
  });
  const note = (name: string) => async (...args: unknown[]) => void desktopCalls.push([name, ...args]);
  vi.stubGlobal("window", {
    addEventListener: () => undefined,
    setInterval: () => 0,
    pywebview: {
      api: {
        doc_state: note("doc_state"),
        close_now: note("close_now"),
        copies_written: note("copies_written"),
      },
    },
  });
  session = await import("./session");
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const host = (more: Partial<BackupHost> = {}): BackupHost => ({
  unsaved: () => docs,
  openCopy: async () => true,
  currentFile: () => null,
  pickFolder: async () => null,
  hasFolderDialog: () => true,
  ...more,
});
const start = async (more: Partial<BackupHost> = {}) => {
  await session.startBackup(host(more));
  sent = [];
};
const question = () => session.useBackup.getState().question;
/** Clicks a button of the open question; null: Cancel. */
const answer = (id: string | null) => {
  if (id) expect(question()!.choices.map((c) => c.id)).toContain(id);
  else expect(question()!.cancel).toBe(true);
  question()!.answer(id);
};
const minutes = (n: number) => Date.now() + n * 60_000;

describe("save question", () => {
  it("nothing unsaved: no question", async () => {
    await start();
    expect(await session.mayDiscard()).toBe(true);
    expect(question()).toBeNull();
  });

  it("save keeps the document open when saving fails; discard and cancel do not save", async () => {
    let saves = 0;
    let works = false;
    docs = [doc("a", { save: async () => (saves++, works) }), doc("b", { save: async () => (saves++, true) })];
    await start();
    let asked = session.mayDiscard();
    expect(question()?.text).toContain("A, B");
    answer("save");
    expect(await asked).toBe(false);
    expect(saves).toBe(1);

    works = true;
    asked = session.mayDiscard();
    answer("save");
    expect(await asked).toBe(true);
    expect(saves).toBe(3);

    asked = session.mayDiscard();
    answer("discard");
    expect(await asked).toBe(true);
    asked = session.mayDiscard();
    answer(null);
    expect(await asked).toBe(false);
    expect(saves).toBe(3);
    expect(question()).toBeNull();
  });

  it("asking again answers the open question with cancel", async () => {
    docs = [doc("a")];
    await start();
    const first = session.mayDiscard();
    const second = session.mayDiscard();
    expect(await first).toBe(false);
    answer("discard");
    expect(await second).toBe(true);
  });
});

describe("messages", () => {
  it("wait for the open question and for each other", async () => {
    docs = [doc("a")];
    await start();
    const discard = session.mayDiscard();
    void session.tell("Render", "failed");
    void session.tell("Save", "failed too");
    await vi.advanceTimersByTimeAsync(1);
    answer("discard");
    expect(await discard).toBe(true);
    await vi.advanceTimersByTimeAsync(1);
    expect(question()).toMatchObject({ title: "Render", text: "failed", cancel: false });
    answer("ok");
    await vi.advanceTimersByTimeAsync(1);
    expect(question()?.title).toBe("Save");
    answer("ok");
    expect(question()).toBeNull();
  });
});

describe("desktop window", () => {
  it("knows about unsaved work at once, and only hears changes", async () => {
    await start();
    docs = [doc("a")];
    session.backupChanged();
    session.backupChanged();
    docs = [];
    session.backupChanged();
    expect(desktopCalls.map((c) => c.slice(0, 2))).toEqual([
      ["doc_state", false],
      ["doc_state", true],
      ["doc_state", false],
    ]);
  });

  it("closes only after the question was answered", async () => {
    docs = [doc("a")];
    await start();
    const w = window as unknown as { __vulcanClose: () => boolean };
    expect(w.__vulcanClose()).toBe(true);
    answer(null);
    await vi.advanceTimersByTimeAsync(1);
    expect(desktopCalls.some((c) => c[0] === "close_now")).toBe(false);
    w.__vulcanClose();
    answer("discard");
    await vi.advanceTimersByTimeAsync(1);
    expect(desktopCalls.some((c) => c[0] === "close_now")).toBe(true);
  });

  it("asks before it closes while something runs, also without unsaved work", async () => {
    let running = "A render is running.";
    await start({ running: () => running });
    expect(desktopCalls.at(-1)?.slice(0, 2)).toEqual(["doc_state", true]);
    void session.closeWindow();
    expect(question()?.text).toBe(running);
    answer(null);
    await vi.advanceTimersByTimeAsync(1);
    expect(desktopCalls.some((c) => c[0] === "close_now")).toBe(false);

    docs = [doc("a")];
    void session.closeWindow();
    answer("close");
    await vi.advanceTimersByTimeAsync(1);
    answer("discard"); // then the unsaved work, as always
    await vi.advanceTimersByTimeAsync(1);
    expect(desktopCalls.some((c) => c[0] === "close_now")).toBe(true);

    docs = [];
    running = "";
    session.backupChanged();
    expect(desktopCalls.at(-1)?.slice(0, 2)).toEqual(["doc_state", false]);
  });

  it("closes without a question what the app saves by itself, and asks when that failed", async () => {
    let works = false;
    docs = [doc("a")];
    await start({
      flush: async () => {
        if (!works) throw new Error("disk full");
        docs = [];
        return true;
      },
    });
    void session.closeWindow();
    await vi.advanceTimersByTimeAsync(1);
    answer(null);
    await vi.advanceTimersByTimeAsync(1);
    expect(desktopCalls.some((c) => c[0] === "close_now")).toBe(false);
    works = true;
    void session.closeWindow();
    await vi.advanceTimersByTimeAsync(1);
    expect(question()).toBeNull();
    expect(desktopCalls.some((c) => c[0] === "close_now")).toBe(true);
  });

  it("stays open when the user cancelled while the app saved", async () => {
    docs = [doc("a")];
    await start({ flush: async () => false });
    await session.closeWindow();
    expect(question()).toBeNull();
    expect(desktopCalls.some((c) => c[0] === "close_now")).toBe(false);
  });

  it("writes the copies when Windows shuts down", async () => {
    docs = [doc("a")];
    await start();
    (window as unknown as { __vulcanAutosave: () => boolean }).__vulcanAutosave();
    await vi.advanceTimersByTimeAsync(1);
    expect(paths()).toEqual(["POST /autosave"]);
    expect(desktopCalls.at(-1)).toEqual(["copies_written"]);
  });
});

describe("recovery copies", () => {
  it("are due after the time in the settings and only for changed documents", async () => {
    docs = [doc("a", { source: "D:/a.x" })];
    await start();
    await session.copyDue(minutes(4));
    expect(sent).toEqual([]);
    await session.copyDue(minutes(5));
    expect(sent).toEqual([
      { path: "POST /autosave", body: { doc: "a", name: "A", source: "D:/a.x", content: { id: "a" } } },
    ]);
    await session.copyDue(minutes(11));
    expect(sent).toHaveLength(1);
    docs = [doc("a", { stamp: [2] })];
    await session.copyDue(minutes(17));
    expect(sent).toHaveLength(2);
  });

  it("go when the document is saved or closed", async () => {
    docs = [doc("a"), doc("b")];
    await start();
    await session.copyDue(minutes(5));
    docs = [doc("b")];
    session.backupChanged();
    await vi.advanceTimersByTimeAsync(1);
    expect(paths()).toEqual(["POST /autosave", "POST /autosave", "POST /autosave/drop"]);
    expect(sent.at(-1)?.body).toEqual({ doc: "a" });
    docs = [];
    session.backupChanged();
    await vi.advanceTimersByTimeAsync(1);
    expect(sent.at(-1)?.body).toEqual({ doc: "b" });
  });

  it("a document saved while its copy is written leaves no copy", async () => {
    docs = [doc("a")];
    await start();
    const writing = session.copyDue(minutes(5));
    docs = [];
    session.backupChanged();
    await writing;
    await vi.advanceTimersByTimeAsync(1);
    expect(paths()).toEqual(["POST /autosave", "POST /autosave/drop"]);
  });

  it("a copy that failed is tried again", async () => {
    docs = [doc("a")];
    await start();
    answers["POST /autosave"] = { saved: false };
    await session.copyDue(minutes(5));
    await session.copyDue(minutes(11));
    expect(sent).toHaveLength(2);
  });

  it("switched off: none are made and the existing ones go", async () => {
    docs = [doc("a")];
    await start();
    await session.copyDue(minutes(5));
    answers["PUT "] = { ...STATUS, autosave: false };
    await session.changeBackup({ autosave: false });
    expect(paths()).toEqual(["POST /autosave", "PUT ", "POST /autosave/drop"]);
    await session.copyDue(minutes(20));
    expect(sent).toHaveLength(3);
  });
});

describe("after a crash", () => {
  const lost: RecoveryCopy = { id: "1-1__a", name: "A", source: "", time: "", path: "D:/copy.x" };

  it("offers the copies at start", async () => {
    answers["POST /recovery"] = [lost];
    await start();
    expect(session.useBackup.getState().recovery).toEqual([lost]);
  });

  it("offers them only when the last documents are open again", async () => {
    answers["POST /recovery"] = [lost];
    let opened = (_: unknown) => {};
    const started = session.startBackup(host(), new Promise((resolve) => (opened = resolve)));
    await vi.advanceTimersByTimeAsync(1);
    expect(session.useBackup.getState().status).toEqual(STATUS);
    expect(paths()).toEqual([]);
    opened(null);
    await started;
    expect(session.useBackup.getState().recovery).toEqual([lost]);
  });

  it("the old copy goes only when this session has its own", async () => {
    await start({ openCopy: async () => ((docs = [doc("a")]), true) });
    answers["POST /autosave"] = { saved: false };
    await session.recover(lost);
    expect(paths()).toEqual(["POST /autosave"]);
    answers["POST /autosave"] = { saved: true };
    await session.recover(lost);
    expect(paths()).toEqual(["POST /autosave", "POST /autosave", "POST /recovery/discard"]);
  });

  it("stays when it could not be opened", async () => {
    await start({ openCopy: async () => false });
    expect(await session.recover(lost)).toBe(false);
    expect(sent).toEqual([]);
  });
});
