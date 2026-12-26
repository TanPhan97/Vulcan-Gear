/** Length, size and camera of a video of the turning gears, with a preview that runs like it. */
import { useEffect, useMemo, useRef, useState } from "react";
import { exportFile } from "./actions";
import { Dialog } from "./backup/BackupUI";
import { t } from "./i18n";
import { NumberField } from "./Inputs";
import { cycle } from "./motion";
import { dataUrl } from "./stl";
import { useStore } from "./store";
import { type Clip, frames, gif, mp4, show } from "./video";
import type { Film } from "./viewer";
import { viewport } from "./viewportBridge";

type Kind = "mp4" | "gif";
const SIZES: Record<Kind, string[]> = {
  mp4: ["1280×720", "1920×1080", "3840×2160", "1080×1080", "1080×1920"],
  gif: ["480×270", "640×360", "800×450", "480×480"],
};
const RATES: Record<Kind, number[]> = { mp4: [30, 60], gif: [10, 20, 25] };

interface Options extends Omit<Clip, "fps"> {
  kind: Kind;
  size: Record<Kind, string>;
  fps: Record<Kind, number>;
  whole: boolean;
  white: boolean;
}
let last: Options = { // for the next time in this session
  kind: "mp4", size: { mp4: "1920×1080", gif: "640×360" }, fps: { mp4: 30, gif: 20 }, seconds: 10, turns: 1, around: false, whole: true, white: false,
};

export default function VideoDialog({ close }: { close: () => void }) {
  const design = useStore((s) => s.design);
  const [o, setO] = useState(last);
  const [done, setDone] = useState<number | null>(null); // pictures so far; null: not at work
  const [error, setError] = useState("");
  const screen = useRef<HTMLCanvasElement>(null);
  const stop = useRef(false);
  const made = useRef<{ of: Options; data: string } | null>(null); // not made again when only the file name was wrong
  const set = (patch: Partial<Options>) => { setError(""); setO((before) => (last = { ...before, ...patch })); };

  const { kind, around, seconds, turns, whole, white } = o;
  const [width, height] = o.size[kind].split("×").map(Number);
  const clip = useMemo<Clip>(() => ({ seconds, turns, around, fps: o.fps[kind] }), [seconds, turns, around, o.fps, kind]);
  const total = frames(clip), busy = done !== null;

  useEffect(() => useStore.setState({ turning: false }), []);
  useEffect(() => () => { stop.current = true; }, []);
  useEffect(() => {
    if (busy) return;
    // no larger than it is shown
    const k = Math.min(1, 960 / width, 640 / height);
    const film = viewport.film?.({ width: Math.round(width * k), height: Math.round(height * k), whole, around, white });
    const paper = screen.current;
    if (!film || !paper) return;
    paper.width = film.canvas.width;
    paper.height = film.canvas.height;
    let id = 0, shown = -1;
    const start = performance.now();
    const next = (now: number) => {
      const i = Math.floor((Math.max(0, now - start) / 1000) * clip.fps) % frames(clip);
      if (i !== shown) {
        show(film, clip, (shown = i));
        paper.getContext("2d")!.drawImage(film.canvas, 0, 0);
      }
      id = requestAnimationFrame(next);
    };
    next(start);
    return () => { cancelAnimationFrame(id); film.end(); };
  }, [busy, clip, width, height, whole, around, white]);

  const save = async () => {
    setError("");
    if (made.current?.of !== o) {
      stop.current = false;
      setDone(0);
      await new Promise((resolve) => setTimeout(resolve)); // the preview gives the 3D view back
      let film: Film | undefined;
      try {
        film = viewport.film?.({ width, height, whole, around, white });
        if (!film) return setDone(null);
        const from = film.canvas, every = Math.max(1, Math.round(clip.fps / 10));
        const bytes = await (kind === "mp4" ? mp4 : gif)(film, clip, (n) => {
          if (stop.current) return false;
          const paper = screen.current;
          if (paper && n % every === 0) paper.getContext("2d")!.drawImage(from, 0, 0, paper.width, paper.height);
          setDone(n);
          return true;
        });
        if (bytes) made.current = { of: o, data: await dataUrl(bytes, kind === "mp4" ? "video/mp4" : "image/gif") };
        else return setDone(null);
      } catch (e) {
        setDone(null);
        return setError(e instanceof Error ? t(e.message) : String(e));
      } finally {
        film?.end();
      }
      setDone(null);
    }
    if (await exportFile(kind, undefined, made.current.data)) close();
  };

  const n = design && cycle(design.placed);
  const teeth = (turns * (design?.gears[0].teeth ?? 0)) / total; // that pass by from one picture to the next
  const pick = <T extends string | number>(label: string, value: T, options: [T, string][], change: (v: T) => void) => (
    <div className="field">
      <label>{label}</label>
      <select aria-label={label} value={value} onChange={(e) => change(options[e.target.selectedIndex][0])}>
        {options.map(([v, text]) => <option key={v} value={v}>{text}</option>)}
      </select>
    </div>
  );
  return (
    <Dialog title={t("Video of the turning gears")} width={1240} onCancel={() => (busy ? (stop.current = true) : close())}
      foot={busy
        ? <button type="button" className="bk-btn" onClick={() => { stop.current = true; }}>{t("Stop")}</button>
        : (
          <>
            <button type="button" className="bk-btn primary" disabled={!design} onClick={() => void save()}>{kind === "mp4" ? t("Save MP4…") : t("Save GIF…")}</button>
            <button type="button" className="bk-btn" onClick={close}>{t("Close")}</button>
          </>
        )}>
      <div className="drawing video">
        <fieldset className="drawing-options" disabled={busy}>
          <h4>{t("File")}</h4>
          {pick(t("Format"), kind, [["mp4", "MP4"], ["gif", "GIF"]], (k) => set({ kind: k }))}
          {pick(t("Picture size"), o.size[kind], SIZES[kind].map((s) => [s, s]), (s) => set({ size: { ...o.size, [kind]: s } }))}
          {pick(t("Pictures per second"), o.fps[kind], RATES[kind].map((r) => [r, String(r)]), (r) => set({ fps: { ...o.fps, [kind]: r } }))}
          <div className="hint">{kind === "mp4" ? t("For PowerPoint, phones and web pages.") : t("For e-mail and documents. GIF has 256 colours and becomes large: keep it small and short.")}</div>
          <h4>{t("Movement")}</h4>
          <NumberField label={t("Duration")} value={seconds} min={1} max={60} unit="s" onChange={(v) => set({ seconds: v })} />
          <NumberField label={t("Turns of the first gear")} value={turns} min={1} max={200} integer onChange={(v) => set({ turns: v })} />
          {pick(t("Camera"), around ? 1 : 0, [[0, t("Still")], [1, t("Once around the gears")]], (v) => set({ around: v === 1 }))}
          <h4>{t("Picture")}</h4>
          {pick(t("Shows"), whole ? 1 : 0, [[1, t("The whole set")], [0, t("As seen now")]], (v) => set({ whole: v === 1 }))}
          {pick(t("Background"), white ? 1 : 0, [[0, t("As on the screen")], [1, t("White")]], (v) => set({ white: v === 1 }))}
          {teeth > 0.25 && <div className="hint warn">{t("So fast that the teeth seem to stand still or to run backwards: fewer turns, a longer video or more pictures per second.")}</div>}
          {n && turns % n === 0
            ? <div className="hint">{t("The last picture leads back to the first: the video can run in a loop.")}</div>
            : <div className="hint">{n ? t("After {n} turns every gear stands as at the start: then the video can run in a loop.", { n }) : t("At the end the gears do not stand as at the start: a loop shows a small jump.")}</div>}
          {error && <div className="issue error">{error}</div>}
        </fieldset>
        <div className="paper film">
          <canvas ref={screen} aria-label={t("Preview")} />
          {busy && (
            <div className="film-bar" role="status">
              <progress max={total} value={done} />
              <span>{t("Picture {i} of {n}", { i: done, n: total })}</span>
            </div>
          )}
        </div>
      </div>
    </Dialog>
  );
}
