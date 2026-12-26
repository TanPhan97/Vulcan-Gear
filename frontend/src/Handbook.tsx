/** What every kind of gear is and how it is calculated. The chapters come from the server as HTML (handbook.py). */
import { useEffect, useRef, useState } from "react";
import { exportHandbook, openExample } from "./actions";
import { api } from "./api";
import { Dialog } from "./backup/BackupUI";
import { t } from "./i18n";
import { useStore } from "./store";
import type { Chapter } from "./types";

export default function Handbook({ close }: { close: () => void }) {
  const lang = useStore((s) => s.lang);
  const wanted = useStore((s) => s.chapter);
  const kind = useStore((s) => s.project?.kind);
  const [chapters, setChapters] = useState<Chapter[]>([]);
  const [html, setHtml] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [heads, setHeads] = useState<string[]>([]);
  const [at, setAt] = useState(0);
  const page = useRef<HTMLDivElement>(null);

  const here = chapters.find((c) => c.key === wanted) ?? chapters.find((c) => kind && c.kinds.includes(kind)) ?? chapters[0];
  const key = here?.key;
  useEffect(() => {
    api.handbook(lang).then(setChapters, (e: Error) => setError(e.message));
  }, [lang]);
  useEffect(() => {
    if (!key) return;
    let current = true;
    setHtml(null);
    api.chapter(key, lang).then(
      (r) => { if (current) { setHtml(r.html); setError(""); } },
      (e: Error) => { if (current) setError(e.message); },
    );
    return () => { current = false; };
  }, [key, lang]);

  const titles = () => [...(page.current?.querySelectorAll<HTMLElement>("h3") ?? [])];
  useEffect(() => {
    setHeads(titles().map((h) => h.textContent ?? ""));
    setAt(0);
    if (page.current) page.current.scrollTop = 0;
  }, [html]);
  const onScroll = () => {
    const top = page.current!.getBoundingClientRect().top + 60;
    setAt(Math.max(titles().filter((h) => h.getBoundingClientRect().top <= top).length - 1, 0));
  };
  const go = (c: Chapter | undefined) => { if (c) useStore.setState({ chapter: c.key }); };
  const i = here ? chapters.indexOf(here) : -1;
  return (
    <Dialog title={t("Gear design handbook")} width={1120} onCancel={close}
      foot={
        <>
          <button type="button" className="bk-btn primary" disabled={!here?.example}
            onClick={() => void openExample(key!).then((done) => { if (done) close(); })}>{t("Open the example")}</button>
          <button type="button" className="bk-btn" disabled={i < 1} onClick={() => go(chapters[i - 1])}>{t("Previous chapter")}</button>
          <button type="button" className="bk-btn" disabled={i < 0 || i === chapters.length - 1} onClick={() => go(chapters[i + 1])}>{t("Next chapter")}</button>
          <button type="button" className="bk-btn" disabled={!chapters.length} onClick={() => void exportHandbook()}>{t("Save all as Word…")}</button>
          <button type="button" className="bk-btn" onClick={close}>{t("Close")}</button>
        </>
      }>
      <div className="drawing">
        <nav className="contents book" aria-label={t("Contents")}>
          {chapters.map((c) => (
            <div key={c.key} style={{ display: "contents" }}>
              <button type="button" className={`l2${c === here ? " on" : ""}`} aria-current={c === here} onClick={() => go(c)}>{c.title}</button>
              {c === here && heads.map((h, n) => (
                <button key={n} type="button" className={`l3${n === at ? " on" : ""}`} onClick={() => titles()[n]?.scrollIntoView({ block: "start" })}>{h}</button>
              ))}
            </div>
          ))}
        </nav>
        <div className="paper document" ref={page} tabIndex={0} onScroll={onScroll}>
          {html ? <article dangerouslySetInnerHTML={{ __html: html }} /> : <span>{error || t("Loading…")}</span>}
        </div>
      </div>
    </Dialog>
  );
}
