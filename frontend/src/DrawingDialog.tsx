/** Views, dimensions and format of the drawing, with a preview of the sheet. */
import { useEffect, useState } from "react";
import { exportFile } from "./actions";
import { api } from "./api";
import { Dialog } from "./backup/BackupUI";
import { t, tr } from "./i18n";
import { gearName, partCount } from "./kinds";
import { useStore } from "./store";
import type { DrawingOptions, DrawingView } from "./types";

const VIEWS: [DrawingView, string][] = [
  ["front", "Front"], ["back", "Back"], ["left", "Left"], ["right", "Right"], ["top", "Top"], ["bottom", "Bottom"], ["section", "Section"],
];
const DEFAULT: DrawingOptions = {
  views: ["front", "section"], gear: 0, teeth: "true", angle: "first", dims: true, table: true, hidden: true, centers: true,
};
let last = DEFAULT; // for the next time in this session

export default function DrawingDialog({ close }: { close: () => void }) {
  const { project, lang, sw, active } = useStore();
  const p = project!, count = partCount(p);
  const [o, setO] = useState<DrawingOptions>(() => ({ ...last, gear: Math.min(last.gear, count) }));
  const [sheet, setSheet] = useState<{ svg: string; scale: number; section: boolean; error: string } | null>(null);
  const [old, setOld] = useState(true);
  const set = (patch: Partial<DrawingOptions>) => setO((before) => (last = { ...before, ...patch }));

  useEffect(() => {
    let wanted = true;
    setOld(true);
    const timer = setTimeout(() => {
      api.drawing(p, o, lang).then(
        (r) => { if (wanted) { setSheet({ svg: r.svg ?? "", scale: r.scale ?? 1, section: r.section ?? false, error: r.error ? tr(r.error) : "" }); setOld(false); } },
        (e: Error) => { if (wanted) { setSheet({ svg: "", scale: 1, section: true, error: e.message }); setOld(false); } },
      );
    }, 120);
    return () => { wanted = false; clearTimeout(timer); };
  }, [p, o, lang]);

  const ready = !!sheet?.svg && !old;
  const save = async (ext: "dxf" | "dwg") => { if (await exportFile(ext, o)) close(); };
  const check = (key: "dims" | "table" | "hidden" | "centers", label: string) => (
    <label className="chk"><input type="checkbox" checked={o[key]} onChange={(e) => set({ [key]: e.target.checked })} /> {label}</label>
  );
  const scale = sheet && (sheet.scale >= 1 ? `${sheet.scale}:1` : `1:${Number((1 / sheet.scale).toFixed(3))}`);
  return (
    <Dialog title={t("Drawing")} width={1400} onCancel={close}
      foot={
        <>
          <button type="button" className="bk-btn primary" disabled={!ready} onClick={() => void save("dxf")}>{t("Save DXF…")}</button>
          <button type="button" className="bk-btn" disabled={!ready || sw?.supported === false} title={t("SOLIDWORKS converts the drawing to DWG")} onClick={() => void save("dwg")}>{t("Save DWG…")}</button>
          <button type="button" className="bk-btn" onClick={close}>{t("Close")}</button>
        </>
      }>
      <div className="drawing">
        <div className="drawing-options">
          <h4>{t("Part")}</h4>
          {count > 1 && (
            <select aria-label={t("Part")} value={o.gear} onChange={(e) => set({ gear: Number(e.target.value) })}>
              <option value={0}>{t("Whole set")}</option>
              {Array.from({ length: count }, (_, i) => i + 1).map((n) => <option key={n} value={n}>{gearName(p, n)}{n === active ? " •" : ""}</option>)}
            </select>
          )}
          <h4>{t("Views")}</h4>
          <div className="two">
            {VIEWS.map(([v, label]) => (
              <label key={v} className="chk"><input type="checkbox" disabled={v === "section" && sheet?.section === false} checked={o.views.includes(v) && !(v === "section" && sheet?.section === false)}
                onChange={(e) => set({ views: e.target.checked ? VIEWS.map(([x]) => x).filter((x) => x === v || o.views.includes(x)) : o.views.filter((x) => x !== v) })} /> {t(label)}</label>
            ))}
          </div>
          <h4>{t("Projection")}</h4>
          <select aria-label={t("Projection")} value={o.angle} onChange={(e) => set({ angle: e.target.value as DrawingOptions["angle"] })}>
            <option value="first">{t("First angle (ISO)")}</option>
            <option value="third">{t("Third angle (ASME)")}</option>
          </select>
          <h4>{t("Tooth drawing")}</h4>
          <select aria-label={t("Tooth drawing")} value={o.teeth} onChange={(e) => set({ teeth: e.target.value as DrawingOptions["teeth"] })}>
            <option value="true">{t("True shape, for cutting")}</option>
            <option value="simple">{t("Simplified, as in ISO 2203")}</option>
          </select>
          <h4>{t("Contents")}</h4>
          {check("dims", t("Dimensions"))}
          {check("table", t("Gear data table"))}
          {check("hidden", t("Hidden edges"))}
          {check("centers", t("Centre lines"))}
          <div className="hint">{t("DXF is always 1:1 in mm. For laser or wire cutting: one gear, front view, true teeth, without dimensions and table.")}</div>
        </div>
        <div className={`paper${old ? " old" : ""}`}>
          {sheet?.svg && <div style={{ display: "contents" }} dangerouslySetInnerHTML={{ __html: sheet.svg }} />}
          {sheet && !sheet.svg && !old && <span>{sheet.error || t("Choose at least one view")}</span>}
          {sheet?.svg && <span className="note">{t("Text and arrows for a print at {scale}", { scale: scale ?? "" })}</span>}
        </div>
      </div>
    </Dialog>
  );
}
