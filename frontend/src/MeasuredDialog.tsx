/** What the measurements of a printed or milled gear say about it, and how to correct the next one. */
import { useEffect, useState } from "react";
import { api } from "./api";
import { Dialog } from "./backup/BackupUI";
import { t, tr } from "./i18n";
import { gearName, partCount } from "./kinds";
import { parseNumber } from "./numbers";
import { useStore } from "./store";
import type { MeasuredKey, MeasuredResult } from "./types";

const KEYS: MeasuredKey[] = ["span", "over_pins", "da", "bore"];
const kept: Record<number, Partial<Record<MeasuredKey, string>>> = {}; // for the next time in this session

const signed = (v: number, digits: number) => (v > 0 ? "+" : "") + v.toFixed(digits).replace(/^-(0\.0*)$/, "$1");

export default function MeasuredDialog({ close }: { close: () => void }) {
  const { project, design, active } = useStore();
  const p = project!, count = partCount(p);
  const [n, setN] = useState(Math.min(active, count));
  const [text, setText] = useState(kept[n] ?? {});
  const [found, setFound] = useState<{ result: MeasuredResult | null; error: string }>({ result: null, error: "" });
  const type = (key: MeasuredKey, value: string) => setText((before) => (kept[n] = { ...before, [key]: value }));
  const read = (key: MeasuredKey) => (text[key]?.trim() ? parseNumber(text[key], 0, 5000) : 0);

  useEffect(() => {
    let wanted = true;
    const timer = setTimeout(() => {
      const values = Object.fromEntries(KEYS.map((k) => [k, read(k) ?? 0])) as Record<MeasuredKey, number>;
      api.measured(p, n, values).then(
        // after an error the table of what can be measured stays
        (r) => { if (wanted) setFound((old) => (r.error ? { result: old.result && { nominal: old.result.nominal, limits: old.result.limits, deviation: {} }, error: tr(r.error) } : { result: r.result, error: "" })); },
        (e: Error) => { if (wanted) setFound({ result: null, error: e.message }); },
      );
    }, 150);
    return () => { wanted = false; clearTimeout(timer); };
  }, [p, n, text]);

  const { result: r, error } = found, v = design?.gears[n - 1]?.values ?? {}, ring = design?.gears[n - 1]?.shape === "internal";
  const label: Record<MeasuredKey, string> = {
    span: `${t("Span measurement Wk")} (k = ${v.span_k ?? "–"})`,
    over_pins: `${t("Measurement over pins")} (⌀${v.pin?.toFixed(3) ?? "–"})`,
    da: t("Tip diameter"),
    bore: ring ? t("Outside diameter") : t("Bore diameter"),
  };
  const keys = r ? KEYS.filter((k) => r.nominal[k] !== undefined) : [];
  const offset = r?.offset, scale = r?.scale ?? 0;
  const doubtful = r?.misfit !== undefined && Object.keys(r.deviation).length > 2 && r.misfit > 0.04;
  const play = (what: string, jt: number | undefined) => {
    if (jt === undefined) return null;
    const verdict = jt < -5e-4 ? t("jams") : jt < 5e-4 ? t("no play") : "";
    return <tr><th>{what}</th><td className={jt < -5e-4 ? "bad" : ""}>{signed(jt, 3).replace("+", "")} mm{verdict && ` – ${verdict}`}</td></tr>;
  };
  return (
    <Dialog title={t("Check a made gear")} width={680} onCancel={close}
      foot={
        <>
          <button type="button" className="bk-btn" disabled={!Object.values(text).some(Boolean)} onClick={() => setText((kept[n] = {}))}>{t("Clear")}</button>
          <button type="button" className="bk-btn" onClick={close}>{t("Close")}</button>
        </>
      }>
      <div className="measured">
        <div className="hint">{t("Measure the printed or milled gear and type in what you have; one measurement is enough, two also show whether the whole part is too large. Best: over the teeth and over the tips.")}</div>
        {count > 1 && (
          <select aria-label={t("Gear")} value={n} onChange={(e) => { const g = Number(e.target.value); setN(g); setText(kept[g] ?? {}); setFound({ result: null, error: "" }); }}>
            {Array.from({ length: count }, (_, i) => i + 1).map((g) => <option key={g} value={g}>{gearName(p, g)}</option>)}
          </select>
        )}
        {r && !keys.length && <div className="issue info">{t("There is nothing on this gear that a caliper measures reliably")}</div>}
        {keys.length > 0 && (
          <table>
            <thead><tr><th /><td>{t("Calculated")}</td><td>{t("Permitted")}</td><td>{t("Measured, mm")}</td><td>{t("Difference")}</td></tr></thead>
            <tbody>
              {keys.map((k) => {
                const limits = r!.limits[k], off = r!.deviation[k], got = read(k);
                const inside = limits && off !== undefined && got ? got >= limits[0] && got <= limits[1] : null;
                return (
                  <tr key={k}>
                    <th>{label[k]}</th><td>{r!.nominal[k]!.toFixed(3)}</td><td>{limits ? `${limits[0].toFixed(3)} … ${limits[1].toFixed(3)}` : "–"}</td>
                    <td><input type="text" inputMode="decimal" spellCheck={false} aria-label={label[k]} aria-invalid={got === null} value={text[k] ?? ""} onChange={(e) => type(k, e.target.value)} /></td>
                    <td className={inside === null ? "" : inside ? "good" : "bad"}>{off === undefined ? "–" : signed(off, 3)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
        {error && <div className="issue error">{error}</div>}
        {offset !== undefined && (
          <>
            {doubtful && <div className="issue warn">{t("The measurements contradict each other by {x} mm: measure again, or the part is not round", { x: r!.misfit!.toFixed(3) })}</div>}
            <h4>{t("The part")}</h4>
            <table>
              <tbody>
                <tr><th>{t("Every surface lies further out by")}</th><td>{signed(offset, 3)} mm</td></tr>
                <tr><th>{t("The whole part is larger by")}</th><td>{r!.separated ? `${signed(scale * 100, 2)} %` : t("not known from this")}</td></tr>
                {play(t("Backlash as calculated"), r!.jt)}
                {play(t("Backlash with a mate as calculated"), r!.jt_one)}
                {play(t("Backlash when the mate is made the same way"), r!.jt_both)}
              </tbody>
            </table>
            <h4>{t("Correction for the next print")}</h4>
            <table>
              <tbody>
                <tr><th>{t("Horizontal expansion (XY compensation) in the slicer: change by")}</th><td>{signed(-offset, 3)} mm</td></tr>
                {r!.separated && <tr><th>{t("Scale in X and Y")}</th><td>{(100 / (1 + scale)).toFixed(2)} %</td></tr>}
              </tbody>
            </table>
            <div className="hint">{t("Print a small test gear with the corrected values and measure it again. A milled or hobbed gear: let the cutter in deeper until the span is right.")}</div>
          </>
        )}
      </div>
    </Dialog>
  );
}
