/**
 * HTTP API of backup_api.py. The folder src/backup and src/i18n/backup.ts are the same in Vulcan
 * Instruct, Studio and Promap; change all copies together.
 */

export interface BackupSettings {
  autosave: boolean;
  minutes: number;
  versions: boolean;
  keep: number;
  folder: string;
}

export interface BackupStatus extends BackupSettings {
  root: string;
  default_root: string;
  autosave_dir: string;
  last_error: string;
}

/** A file that has earlier versions. */
export interface SavedFile {
  key: string;
  name: string;
  source: string;
  count: number;
  time: string;
}

export interface FileVersion {
  path: string;
  time: string;
  size: number;
}

/** Unsaved work that a crash left behind. */
export interface RecoveryCopy {
  id: string;
  name: string;
  source: string;
  time: string;
  path: string;
}

async function call<T>(path: string, method = "GET", body: unknown = {}): Promise<T> {
  const r = await fetch(`/api/backup${path}`, {
    method,
    headers: { "Content-Type": "application/json" },
    body: method === "GET" ? undefined : JSON.stringify(body),
  });
  const data = (await r.json().catch(() => null)) as { detail?: unknown } | null;
  if (!r.ok) throw new Error(typeof data?.detail === "string" ? data.detail : `HTTP ${r.status}`);
  return data as T;
}

export const backupApi = {
  status: () => call<BackupStatus>(""),
  change: (s: Partial<BackupSettings>) => call<BackupStatus>("", "PUT", s),
  openFolder: () => call<{ path: string }>("/open-folder", "POST"),
  files: () => call<SavedFile[]>("/files"),
  versions: (key: string) => call<FileVersion[]>(`/files/${encodeURIComponent(key)}`),
  recovery: () => call<RecoveryCopy[]>("/recovery", "POST"),
  discard: (id: string) => call<unknown>("/recovery/discard", "POST", { id }),
  autosave: (copy: { doc: string; name: string; source: string | null; content: unknown }) =>
    call<{ saved: boolean }>("/autosave", "POST", copy),
  drop: (doc: string) => call<unknown>("/autosave/drop", "POST", { doc }),
};
