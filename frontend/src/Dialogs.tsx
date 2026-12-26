import { type ReactNode, useEffect, useRef, useState } from "react";
import { build } from "./actions";
import { api } from "./api";
import { backupSettled, BackupSettingsCard, Dialog } from "./backup/BackupUI";
import { type Lang, t, tr } from "./i18n";
import DrawingDialog from "./DrawingDialog";
import Handbook from "./Handbook";
import MeasuredDialog from "./MeasuredDialog";
import PreviewDialog from "./PreviewDialog";
import { gearName, partCount, spec } from "./kinds";
import { type TextQuestion, useStore } from "./store";
import type { ThemeName } from "./theme";
import VideoDialog from "./VideoDialog";

const close = () => useStore.setState({ dialog: null });

/** A dialog that only tells something. */
function Info({ title, width, children }: { title: string; width?: number; children: ReactNode }) {
  return (
    <Dialog title={title} width={width} onCancel={close} foot={<button type="button" className="bk-btn primary" onClick={close}>OK</button>}>
      {children}
    </Dialog>
  );
}

function Settings() {
  const { lang, theme, setLang, setTheme } = useStore();
  // Stays open when the backup folder that was just typed cannot be used
  const done = async () => { if (await backupSettled()) close(); };
  return (
    <Dialog title={t("Settings")} width={520} onCancel={() => void done()}
      foot={<button type="button" className="bk-btn primary" onClick={() => void done()}>OK</button>}>
      <div className="settings-row">
        <label htmlFor="set-lang">{t("Language")}</label>
        <select id="set-lang" value={lang} onChange={(e) => setLang(e.target.value as Lang)}>
          <option value="vi">Tiếng Việt</option>
          <option value="en">English</option>
        </select>
      </div>
      <div className="settings-row">
        <label htmlFor="set-theme">{t("Theme")}</label>
        <select id="set-theme" value={theme} onChange={(e) => setTheme(e.target.value as ThemeName)}>
          <option value="dark">{t("Dark")}</option>
          <option value="light">{t("Light")}</option>
        </select>
      </div>
      <Panel hint={t("It shows the data of the gear that is open, opens its project here, and lets a belt or chain follow its wheels. It appears when Vulcan Gear connects to SOLIDWORKS; after an installation for all users SOLIDWORKS loads it by itself.")} />
      <BackupSettingsCard />
    </Dialog>
  );
}

/** Switch of the panel in the Task Pane of SOLIDWORKS. */
function Panel({ hint }: { hint: string }) {
  const { lang, notify } = useStore();
  const [state, setState] = useState<{ available: boolean; on: boolean } | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.addin().then(setState, () => undefined); }, []);
  if (!state?.available) return null;
  const flip = async (on: boolean) => {
    setBusy(true);
    await api.setAddin(on, lang).then(setState, (e: Error) => notify(e.message, true));
    setBusy(false);
  };
  return (
    <div className="build-list">
      <label className="chk"><input type="checkbox" checked={state.on} disabled={busy} onChange={(e) => void flip(e.target.checked)} /> {t("Vulcan Gear panel in the Task Pane of SOLIDWORKS")}</label>
      <div className="bk-hint">{hint}</div>
    </div>
  );
}

function About() {
  const [version, setVersion] = useState("");
  useEffect(() => { api.health().then((h) => setVersion(h.version), () => undefined); }, []);
  return (
    <Info title={t("About Vulcan Gear")} width={420}>
      <div className="about-box">
        <img className="about-logo" src="/logo.svg" alt="" draggable={false} />
        <div className="about-name">Vulcan Gear</div>
        <div className="about-version">{t("Version")} {version}</div>
        <div>{t("Gears, pulleys, sprockets and splines as native SOLIDWORKS parts and assemblies.")}</div>
        <div className="about-stack">FastAPI · Three.js · React · pywebview</div>
        <div className="about-stack">Mediabunny (MPL-2.0, github.com/Vanilagy/mediabunny) · gifenc (MIT)</div>
        <div className="about-org">Vulcan Augmetics R&amp;D</div>
      </div>
    </Info>
  );
}

/** [what, keys] - both are texts for t(), except key names. */
export const KEYS: [string, string][] = [
  ["Rotate about the point under the cursor", "Middle drag"],
  ["Pan / zoom / roll", "Ctrl / Shift / Alt + middle drag"],
  ["Zoom about the cursor", "Wheel"],
  ["Rotate, pan and zoom with a SpaceMouse", "3Dconnexion 3DxWare"],
  ["Standard views", "Ctrl + 1…7"],
  ["Fit", "F, middle double-click"],
  ["Orthographic or perspective", "P"],
  ["Select the gear to edit", "Click"],
  ["Turn the set by hand", "Drag a gear"],
  ["Measure between two points", "M, two clicks, Esc"],
  ["Rotate the gears", "Space"],
  ["Change a number by one step, by ten steps", "↑ ↓, Shift + ↑ ↓"],
  ["Create in SOLIDWORKS", "Ctrl + B"],
  ["Drawing (DXF, DWG)…", "Ctrl + D"],
  ["Calculation report (Word)…", "Ctrl + R"],
  ["Data sheet (Excel, PDF)…", "Ctrl + E"],
  ["Handbook", "F1"],
  ["New / Open", "Ctrl + N / Ctrl + O"],
  ["Save / Save As", "Ctrl + S / Ctrl + Shift + S"],
  ["Undo / Redo", "Ctrl + Z / Ctrl + Y"],
  ["Toggle theme", "Ctrl + T"],
  ["Settings", "Ctrl + ,"],
];

function AskText({ title, label, answer }: TextQuestion) {
  const [text, setText] = useState("");
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => input.current?.focus(), []); // after the dialog has focused its default button
  return (
    <Dialog title={title} onCancel={() => answer(null)}
      foot={
        <>
          <button type="button" className="bk-btn primary" disabled={!text.trim()} onClick={() => answer(text)}>{t("OK")}</button>
          <button type="button" className="bk-btn" onClick={() => answer(null)}>{t("Cancel")}</button>
        </>
      }>
      <label className="ask-text">
        <span>{label}</span>
        <input ref={input} type="text" spellCheck={false} value={text} onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.nativeEvent.isComposing && text.trim()) answer(text); }} />
      </label>
    </Dialog>
  );
}

const FOLDER_KEY = "vgear.folder";
const lastFolder = () => {
  try { return localStorage.getItem(FOLDER_KEY) ?? ""; } catch { return ""; }
};

function Build() {
  const { project, desktop, sw, path, design } = useStore();
  const p = project!, count = partCount(p), all = Array.from({ length: count }, (_, i) => i + 1);
  const built = p.links, known = Object.keys(built.parts).length > 0;
  const [gears, setGears] = useState<number[]>(all);
  const [assembly, setAssembly] = useState(true);
  const [keys, setKeys] = useState(true);
  const [loop, setLoop] = useState(true);
  const [moving, setMoving] = useState(false); // a heavier assembly
  const [step, setStep] = useState(false);
  const [update, setUpdate] = useState(known);
  const [folder, setFolder] = useState(() => built.folder || lastFolder() || (path?.replace(/[\\/][^\\/]*$/, "") ?? ""));
  const hasKey = all.some((n) => spec(p, n).key && spec(p, n).bore_type === "keyway" && design?.gears[n - 1]?.key);
  const more = count > 1 || (hasKey && keys);
  const hasLoop = p.kind === "belt" || p.kind === "chain", odd = p.kind === "chain" && (design?.loop?.count ?? 0) % 2 === 1;
  const withLoop = hasLoop && !odd && loop && gears.length === count;
  const together = more && gears.length === count && assembly;
  const canMove = together && !!design?.loop?.moves;
  const moves = update ? (built.parts.loop ?? "").toLowerCase().endsWith(".sldasm") : withLoop && canMove && moving;
  const missing = !update && (together || step) && !folder.trim();
  const browse = async () => {
    const r = await api.dialog("folder", folder).catch(() => null);
    if (r?.path) setFolder(r.path);
  };
  const go = () => {
    if (!update) try { localStorage.setItem(FOLDER_KEY, folder.trim()); } catch { /* storage blocked */ }
    void build({ folder: folder.trim(), gears: update || gears.length === count ? [] : gears, assembly: together, keys, loop: withLoop, moving, update, step });
  };
  return (
    <Dialog title={t("Create in SOLIDWORKS")} width={540} onCancel={close}
      foot={
        <>
          <button type="button" className="bk-btn primary" disabled={missing || (!update && !gears.length) || sw?.supported === false} onClick={go}>{update ? t("Update") : t("Create")}</button>
          <button type="button" className="bk-btn" onClick={close}>{t("Cancel")}</button>
        </>
      }>
      {known && (
        <div className="build-list">
          <label className="chk"><input type="radio" name="update" checked={update} onChange={() => setUpdate(true)} /> {t("Update the files that were built before")}</label>
          {update && <div className="bk-hint">{t("{folder}: the same files get the new numbers, and your own mates to them stay. The old files are copied to the folder \"Vulcan Gear old versions\" first.", { folder: built.folder })}</div>}
          <label className="chk"><input type="radio" name="update" checked={!update} onChange={() => setUpdate(false)} /> {t("New files")}</label>
        </div>
      )}
      {!update && (
        <div className="build-list">
          {all.map((n) => (
            <label key={n} className="chk"><input type="checkbox" checked={gears.includes(n)}
              onChange={(e) => setGears(e.target.checked ? all.filter((i) => i === n || gears.includes(i)) : gears.filter((i) => i !== n))} /> {gearName(p, n)}</label>
          ))}
          {hasKey && <label className="chk"><input type="checkbox" checked={keys} onChange={(e) => setKeys(e.target.checked)} /> {t("Keys as separate parts")}</label>}
          {hasLoop && <label className="chk"><input type="checkbox" disabled={odd || gears.length < count} checked={withLoop} onChange={(e) => setLoop(e.target.checked)} /> {p.kind === "belt" ? t("Belt") : t("Chain")}</label>}
          {odd && <div className="bk-hint">{t("A chain with an odd number of links needs a cranked link: it is not built.")}</div>}
          {withLoop && (
            <div className="build-list" style={{ marginLeft: 22 }}>
              <label className="chk"><input type="checkbox" disabled={!canMove} checked={moves} onChange={(e) => setMoving(e.target.checked)} /> {p.kind === "belt" ? t("The belt runs with the pulleys") : t("The chain runs with the sprockets")}</label>
              <div className="bk-hint">{moves ? t("Every tooth or link becomes a component: the assembly is heavier and usually takes longer to build.") : t("Off: the belt or chain is one rigid part. That is lighter and usually faster to build.")}</div>
              {!canMove && <div className="bk-hint">{design?.loop?.moves === false ? t("With more than 300 teeth or links it can only be one part.") : t("To run it needs the assembly.")}</div>}
            </div>
          )}
          {more && <label className="chk"><input type="checkbox" disabled={gears.length < count} checked={together} onChange={(e) => setAssembly(e.target.checked)} /> {t("Assembly in mesh, with mates that let the gears turn")}</label>}
        </div>
      )}
      {moves && <Panel hint={t("With this panel the belt or chain follows while you drag a wheel in SOLIDWORKS, and a button turns the drive. Without it the belt or chain stands still.")} />}
      <label className="chk"><input type="checkbox" checked={step} onChange={(e) => setStep(e.target.checked)} /> {t("Also save STEP files")}</label>
      {!update && (
        <>
          <label className="ask-text">
            <span>{t("Save in folder")}</span>
            <span className="row-inputs">
              <input type="text" spellCheck={false} value={folder} onChange={(e) => setFolder(e.target.value)} />
              {desktop && <button type="button" style={{ flex: "none" }} onClick={() => void browse()}>{t("Browse…")}</button>}
            </span>
          </label>
          <div className="bk-hint">
            {missing ? t("The parts of an assembly have to be saved: choose a folder.")
              : folder.trim() ? t("Existing files are kept; new ones get a number.") : t("Without a folder the parts stay open and unsaved in SOLIDWORKS.")}
          </div>
        </>
      )}
      {sw && !sw.running && sw.supported && <div className="bk-hint">{t("SOLIDWORKS is not running. Starting it takes about a minute.")}</div>}
      {sw?.supported === false && <div className="issue error">{t("SOLIDWORKS 2026 or later is not installed")}</div>}
    </Dialog>
  );
}

/** Covers everything below the title bar while SOLIDWORKS builds or a file is written. */
export function JobOverlay() {
  const job = useStore((s) => s.job);
  const file = useStore((s) => s.busy);
  const busy = !!(job || file);
  const [seconds, setSeconds] = useState(0);
  const [cancelled, setCancelled] = useState(false);
  useEffect(() => {
    setSeconds(0);
    setCancelled(false);
    if (!busy) return;
    const timer = setInterval(() => setSeconds((n) => n + 1), 1000);
    return () => clearInterval(timer);
  }, [busy]);
  if (!busy) return null;
  const cancel = () => { setCancelled(true); void api.cancelBuild().catch(() => undefined); };
  return (
    <div className="job">
      <div className="job-card" role="status">
        <div className="job-text">{!job ? file : cancelled ? t("Cancelling after this step…") : job.step ? tr(job.step) : t("Connecting to SOLIDWORKS…")}</div>
        <div className="job-bar"><i /></div>
        <div className="job-foot">
          <span className="muted">{seconds} s</span>
          {job && <button type="button" disabled={cancelled} onClick={cancel}>{t("Cancel")}</button>}
        </div>
      </div>
    </div>
  );
}

export default function Dialogs() {
  const dialog = useStore((s) => s.dialog);
  const question = useStore((s) => s.textQuestion);
  return (
    <>
      {dialog === "settings" && <Settings />}
      {dialog === "about" && <About />}
      {dialog === "build" && <Build />}
      {dialog === "handbook" && <Handbook close={close} />}
      {dialog === "video" && <VideoDialog close={close} />}
      {dialog === "measured" && <MeasuredDialog close={close} />}
      {dialog === "drawing" && <DrawingDialog close={close} />}
      {(dialog === "report" || dialog === "sheet") && <PreviewDialog what={dialog} close={close} />}
      {dialog === "keys" && (
        <Info title={t("Mouse & keyboard")} width={560}>
          <div className="key-list">
            {KEYS.map(([what, keys]) => <div key={what} className="key-row"><span>{t(what)}</span><kbd>{t(keys)}</kbd></div>)}
          </div>
        </Info>
      )}
      {question && <AskText key={question.title + question.label} {...question} />}
    </>
  );
}
