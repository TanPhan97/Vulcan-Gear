/** The report or the data sheet as it will be written, with its headings on the left. */
import { useEffect, useRef, useState } from "react";
import { exportFile, notes } from "./actions";
import { api } from "./api";
import { Dialog } from "./backup/BackupUI";
import { t, tr } from "./i18n";
import { useStore } from "./store";
import type { FileKind } from "./types";
import { viewport } from "./viewportBridge";

const KINDS = {
  report: { title: "Calculation report", save: [["docx", "Save Word…"]] },
  sheet: { title: "Data sheet", save: [["xlsx", "Save Excel…"], ["pdf", "Save PDF…"]] },
} as const satisfies Record<string, { title: string; save: readonly (readonly [FileKind, string])[] }>;

export default function PreviewDialog({ what, close }: { what: keyof typeof KINDS; close: () => void }) {
  const { project, lang } = useStore();
  const [html, setHtml] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [heads, setHeads] = useState<{ level: number; text: string }[]>([]);
  const [at, setAt] = useState(0);
  // the picture is taken once: the same one is in the preview and in the file
  const [picture] = useState(() => (what === "report" ? (viewport.picture?.(true) ?? "") : ""));
  const page = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let wanted = true;
    api.preview({ project: project!, what, lang, notes: notes(), picture }).then(
      (r) => { if (wanted) { setHtml(r.html); setError(r.error ? tr(r.error) : ""); } },
      (e: Error) => { if (wanted) setError(e.message); },
    );
    return () => { wanted = false; };
  }, [project, what, lang, picture]);

  const titles = () => [...(page.current?.querySelectorAll<HTMLElement>("h2, h3") ?? [])];
  useEffect(() => { setHeads(titles().map((h) => ({ level: Number(h.tagName[1]), text: h.textContent ?? "" }))); }, [html]);
  // a long formula gets smaller instead of losing its end, as Word breaks it
  useEffect(() => {
    if (!html || !page.current) return;
    const fit = () => page.current?.querySelectorAll<HTMLElement>(".formula > div").forEach((f) => {
      f.style.fontSize = "";
      if (f.scrollWidth > f.clientWidth + 1) f.style.fontSize = `${Math.max(7, (f.clientWidth / f.scrollWidth) * 11.8)}pt`;
    });
    const watch = new ResizeObserver(fit); // also calls it at the start
    watch.observe(page.current);
    return () => watch.disconnect();
  }, [html]);
  const onScroll = () => {
    const top = page.current!.getBoundingClientRect().top + 60;
    const passed = titles().filter((h) => h.getBoundingClientRect().top <= top).length - 1;
    setAt(Math.max(passed, 0));
  };
  const { title, save } = KINDS[what];
  return (
    <Dialog title={t(title)} width={1080} onCancel={close}
      foot={
        <>
          {save.map(([ext, label], i) => (
            <button key={ext} type="button" className={`bk-btn${i ? "" : " primary"}`} disabled={!html}
              onClick={() => void exportFile(ext, undefined, picture).then((done) => { if (done) close(); })}>{t(label)}</button>
          ))}
          <button type="button" className="bk-btn" onClick={close}>{t("Close")}</button>
        </>
      }>
      <div className="drawing">
        <nav className="contents" aria-label={t("Contents")}>
          {heads.map((h, i) => (
            <button key={i} type="button" className={`l${h.level}${i === at ? " on" : ""}`} title={h.text}
              onClick={() => titles()[i]?.scrollIntoView({ block: "start" })}>{h.text}</button>
          ))}
        </nav>
        <div className="paper document" ref={page} tabIndex={0} onScroll={onScroll}>
          {html ? <article dangerouslySetInnerHTML={{ __html: html }} /> : <span>{error || t("Calculating…")}</span>}
        </div>
      </div>
    </Dialog>
  );
}
