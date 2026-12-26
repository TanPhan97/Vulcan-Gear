/**
 * Dialogs of the autosave and backup functions: settings, save question, "Restore from backup" and
 * recovery after a crash. The app renders <BackupDialogs /> once and <BackupSettingsCard /> in its
 * settings dialog, which closes with `if (await backupSettled()) close()`.
 */
import { type ReactNode, useEffect, useRef, useState } from "react";
import { t } from "../i18n";
import "./backup.css";
import { backupApi, type BackupSettings, type FileVersion, type SavedFile } from "./client";
import { backupHost, changeBackup, type Question, recover, useBackup } from "./session";

const errorText = (e: unknown) => (e instanceof Error ? e.message : String(e));
const timeText = (iso: string) => iso.replace("T", " ");
export const sizeText = (n: number) =>
  n >= 1024 ** 2 ? `${(n / 1024 ** 2).toFixed(1)} MB` : `${Math.max(n / 1024, 0.1).toFixed(1)} KB`;

/** Modal over everything else in the window; its default button (.primary) gets the focus. Esc
 * cancels; keys do not reach the app behind it. */
export function Dialog({
  title,
  onCancel,
  width = 460,
  foot,
  children,
}: {
  title: string;
  onCancel: () => void;
  width?: number;
  foot: ReactNode;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    d?.showModal();
    d?.querySelector<HTMLElement>(".primary:not(:disabled)")?.focus();
    return () => d?.close();
  }, []);
  return (
    <dialog
      ref={ref}
      className="bk-dialog"
      style={{ width }}
      aria-label={title}
      tabIndex={-1}
      onCancel={(e) => {
        e.preventDefault();
        onCancel();
      }}
      onKeyDown={(e) => e.stopPropagation()}
    >
      <div className="bk-title">{title}</div>
      <div className="bk-body">{children}</div>
      <div className="bk-foot">{foot}</div>
    </dialog>
  );
}

// --- settings ---------------------------------------------------------------------------------

/** The last change is stored first; false when the backup folder was refused. */
let settling: Promise<boolean> = Promise.resolve(true);
export const backupSettled = () => settling;

function folderError(message: string): string {
  if (message.startsWith("folder-absolute")) return t("Enter a full path, for example D:\\Backup.");
  const [, kind, error] = /^(folder-write|settings): (.*)$/s.exec(message) ?? [];
  if (kind === "folder-write") return t("This backup folder cannot be used: {error}", { error });
  return t("The backup settings could not be saved: {error}", { error: error ?? message });
}

function NumberField({ value, min, max, disabled, label, onChange }: {
  value: number;
  min: number;
  max: number;
  disabled: boolean;
  label: string;
  onChange: (n: number) => void;
}) {
  const [text, setText] = useState(String(value));
  useEffect(() => setText(String(value)), [value]);
  const store = () => {
    const n = Math.round(Number(text));
    if (!text.trim() || !Number.isFinite(n)) return setText(String(value));
    const ok = Math.min(Math.max(n, min), max);
    setText(String(ok));
    if (ok !== value) onChange(ok);
  };
  return (
    <input
      type="number"
      aria-label={label}
      value={text}
      min={min}
      max={max}
      disabled={disabled}
      onChange={(e) => setText(e.target.value)}
      onBlur={store}
      onKeyDown={(e) => e.key === "Enter" && store()}
    />
  );
}

/** Changes are stored at once, as the other settings of the web apps. */
export function BackupSettingsCard() {
  const s = useBackup((b) => b.status);
  const [folder, setFolder] = useState(s?.folder ?? "");
  const [error, setError] = useState("");
  const stored = s?.folder ?? "";
  useEffect(() => setFolder(stored), [stored]);
  useEffect(() => {
    settling = Promise.resolve(true);
    backupApi.status().then((status) => useBackup.setState({ status }), () => undefined);
  }, []);
  if (!s) return null;

  const change = (patch: Partial<BackupSettings>) => {
    settling = changeBackup(patch).then(
      () => {
        setError("");
        return true;
      },
      (e) => {
        setError(folderError(errorText(e)));
        return false;
      },
    );
  };
  const storeFolder = (text: string) => {
    setFolder(text);
    if (text.trim() !== stored || error) change({ folder: text.trim() });
  };
  const browse = async () => {
    const chosen = await backupHost().pickFolder(folder || s.root);
    if (chosen) storeFolder(chosen);
  };

  return (
    <div className="bk-card">
      <div className="bk-card-title">{t("Autosave & backup")}</div>
      <div className="bk-row">
        <label>
          <input
            type="checkbox"
            checked={s.autosave}
            onChange={(e) => change({ autosave: e.target.checked })}
          />
          {t("Recovery copy of unsaved work, every")}
        </label>
        <NumberField
          value={s.minutes}
          min={1}
          max={120}
          disabled={!s.autosave}
          label={t("min")}
          onChange={(minutes) => change({ minutes })}
        />
        <span>{t("min")}</span>
      </div>
      <div className="bk-row">
        <label>
          <input
            type="checkbox"
            checked={s.versions}
            onChange={(e) => change({ versions: e.target.checked })}
          />
          {t("Earlier versions of saved files, at most")}
        </label>
        <NumberField
          value={s.keep}
          min={1}
          max={200}
          disabled={!s.versions}
          label={t("versions")}
          onChange={(keep) => change({ keep })}
        />
        <span>{t("versions")}</span>
      </div>
      <label className="bk-label" htmlFor="bk-folder">
        {t("Backup folder")}
      </label>
      <div className="bk-line">
        <input
          id="bk-folder"
          type="text"
          spellCheck={false}
          placeholder={s.default_root}
          value={folder}
          onChange={(e) => setFolder(e.target.value)}
          onBlur={() => storeFolder(folder)}
          onKeyDown={(e) => e.key === "Enter" && storeFolder(folder)}
        />
        {backupHost().hasFolderDialog() ? (
          <button type="button" className="bk-btn" onClick={() => void browse()}>
            {t("Browse…")}
          </button>
        ) : null}
        <button
          type="button"
          className="bk-btn"
          disabled={!folder.trim()}
          onClick={() => storeFolder("")}
        >
          {t("Default")}
        </button>
      </div>
      <div className="bk-line">
        <span className="bk-path" title={s.root}>
          {t("Versions go to {path}", { path: s.root })}
        </span>
        <button
          type="button"
          className="bk-btn"
          onClick={() => void backupApi.openFolder().catch((e) => setError(folderError(errorText(e))))}
        >
          {t("Open folder")}
        </button>
      </div>
      {error || s.last_error ? (
        <div className="bk-error" role="alert">
          {error || t("Last problem: {error}", { error: s.last_error })}
        </div>
      ) : null}
    </div>
  );
}

// --- questions --------------------------------------------------------------------------------

function Ask({ title, text, choices, cancel, answer }: Question) {
  return (
    <Dialog
      title={title}
      onCancel={() => answer(null)}
      foot={
        <>
          {choices.map((c, i) => (
            <button
              key={c.id}
              type="button"
              className={`bk-btn ${i ? "" : "primary"}`}
              onClick={() => answer(c.id)}
            >
              {c.label}
            </button>
          ))}
          {cancel ? (
            <button type="button" className="bk-btn" onClick={() => answer(null)}>
              {t("Cancel")}
            </button>
          ) : null}
        </>
      }
    >
      <div className="bk-text">{text}</div>
    </Dialog>
  );
}

function History({ close }: { close: () => void }) {
  const [files, setFiles] = useState<SavedFile[] | null>(null);
  const [key, setKey] = useState("");
  const [versions, setVersions] = useState<FileVersion[]>([]);
  const [row, setRow] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const file = files?.find((f) => f.key === key);

  useEffect(() => {
    const current = backupHost().currentFile()?.toLowerCase();
    backupApi.files().then(
      (found) => {
        setFiles(found);
        setKey((found.find((f) => f.source.toLowerCase() === current) ?? found[0])?.key ?? "");
      },
      (e) => setError(errorText(e)),
    );
  }, []);
  useEffect(() => {
    let wanted = true;
    setVersions([]);
    setRow(0);
    if (key) {
      backupApi.versions(key).then(
        (v) => wanted && setVersions(v),
        (e) => wanted && setError(errorText(e)),
      );
    }
    return () => {
      wanted = false;
    };
  }, [key]);

  const open = async (i: number) => {
    const v = versions[i];
    if (!v || !file || busy) return;
    setBusy(true);
    try {
      if (await backupHost().openCopy({ path: v.path, source: file.source, name: file.name, time: v.time })) close();
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog
      title={t("Restore from backup")}
      width={560}
      onCancel={close}
      foot={
        <>
          <button type="button" className="bk-btn bk-left" onClick={() => void backupApi.openFolder()}>
            {t("Open folder")}
          </button>
          <button
            type="button"
            className="bk-btn primary"
            disabled={!versions.length || busy}
            onClick={() => void open(row)}
          >
            {t("Open this version")}
          </button>
          <button type="button" className="bk-btn" onClick={close}>
            {t("Cancel")}
          </button>
        </>
      }
    >
      {files?.length ? (
        <>
          <select value={key} autoFocus onChange={(e) => setKey(e.target.value)}>
            {files.map((f) => (
              <option key={f.key} value={f.key}>
                {f.name}
              </option>
            ))}
          </select>
          <div className="bk-path" title={file?.source}>
            {file?.source}
          </div>
          <div className="bk-list">
            <div className="bk-item bk-list-head">
              <span>{t("Saved at")}</span>
              <span>{t("File size")}</span>
            </div>
            {versions.map((v, i) => (
              <div
                key={v.path}
                className={`bk-item ${i === row ? "on" : ""}`}
                onClick={() => setRow(i)}
                onDoubleClick={() => void open(i)}
              >
                <span>{timeText(v.time)}</span>
                <span>{sizeText(v.size)}</span>
              </div>
            ))}
          </div>
        </>
      ) : null}
      {files ? (
        <div className="bk-hint">
          {files.length
            ? (backupHost().restoreHint?.() ??
              t("The version opens as an unsaved copy. The original file changes only when you save over it."))
            : t("No backups yet. A version is added each time a file is opened or saved.")}
        </div>
      ) : null}
      {error ? (
        <div className="bk-error" role="alert">
          {error}
        </div>
      ) : null}
    </Dialog>
  );
}

function Recovery() {
  const copies = useBackup((b) => b.recovery);
  const [id, setId] = useState(copies[0].id);
  const [sure, setSure] = useState(false);
  const [busy, setBusy] = useState(false);
  const chosen = copies.find((r) => r.id === id) ?? copies[0];
  const later = () => useBackup.setState({ recovery: [] });
  const remove = () => {
    setSure(false);
    useBackup.setState({ recovery: copies.filter((r) => r !== chosen) });
  };
  const restore = async () => {
    setBusy(true);
    try {
      if (await recover(chosen)) remove();
    } finally {
      setBusy(false);
    }
  };
  const discard = async () => {
    if (!sure) return setSure(true);
    await backupApi.discard(chosen.id).catch(() => undefined);
    remove();
  };
  return (
    <Dialog
      title={t("Recover unsaved work")}
      width={500}
      onCancel={later}
      foot={
        <>
          <button type="button" className="bk-btn bk-left" disabled={busy} onClick={() => void discard()}>
            {sure ? t("Delete") : t("Discard")}
          </button>
          <button
            type="button"
            className="bk-btn primary"
            disabled={busy}
            onClick={() => void restore()}
          >
            {t("Restore")}
          </button>
          <button type="button" className="bk-btn" disabled={busy} onClick={later}>
            {t("Ask me later")}
          </button>
        </>
      }
    >
      <div>{t("The app did not close normally. This work was not saved:")}</div>
      <div className="bk-list">
        {copies.map((r) => (
          <div
            key={r.id}
            className={`bk-item ${r === chosen ? "on" : ""}`}
            title={r.source || t("(never saved)")}
            onClick={() => {
              setId(r.id);
              setSure(false);
            }}
          >
            <span>{r.name || "?"}</span>
            <span>{timeText(r.time)}</span>
          </div>
        ))}
      </div>
      <div className={sure ? "bk-error" : "bk-path"}>
        {sure ? t("Delete this recovery copy? This cannot be undone.") : chosen.source || t("(never saved)")}
      </div>
    </Dialog>
  );
}

/** Once in the app, next to its other dialogs. `lang`: the app's language, to translate anew. */
export function BackupDialogs({ lang }: { lang: string }) {
  const { question, recovery, historyOpen } = useBackup();
  return (
    <div lang={lang}>
      {recovery.length ? <Recovery /> : null}
      {historyOpen ? <History close={() => useBackup.setState({ historyOpen: false })} /> : null}
      {question ? <Ask key={question.title + question.text} {...question} /> : null}
    </div>
  );
}
