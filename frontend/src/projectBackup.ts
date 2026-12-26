/** What src/backup has to know about Vulcan Gear: the unsaved project and how a copy of it opens. */
import { baseName, openCopy, saveProject, start } from "./actions";
import { api } from "./api";
import { backupChanged, type BackupHost, startBackup, type UnsavedDoc } from "./backup/session";
import { t } from "./i18n";
import { isDirty, useStore } from "./store";

export function unsavedProject(): UnsavedDoc[] {
  const s = useStore.getState();
  if (!s.project || !isDirty(s)) return [];
  const { project } = s;
  const file = s.path ?? s.restored;
  return [
    {
      id: s.doc,
      name: file ? baseName(file) : `${project.name}.vgear`,
      source: file,
      stamp: [project],
      content: () => project,
      save: () => saveProject(),
    },
  ];
}

const host: BackupHost = {
  unsaved: unsavedProject,
  openCopy,
  currentFile: () => {
    const s = useStore.getState();
    return s.path ?? s.restored;
  },
  pickFolder: async (from) => (await api.dialog("folder", from)).path,
  hasFolderDialog: () => useStore.getState().desktop,
  running: () => (useStore.getState().job ? t("SOLIDWORKS is still building the gears.") : ""),
};

let started = false;

export async function startGear(): Promise<void> {
  if (started) return; // StrictMode runs effects twice
  started = true;
  await start();
  useStore.subscribe(backupChanged);
  await startBackup(host).catch((e) => console.error("Backup status not available", e));
}
