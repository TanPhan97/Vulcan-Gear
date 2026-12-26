/** Left panel: everything that is typed. */
import { type ReactNode, useEffect, useId, useState } from "react";
import { suggestModule } from "./actions";
import { getLang, t } from "./i18n";
import Icon from "./Icon";
import { addGear, BELTS, CHAINS, gearName, MAX_TRAIN, partCount, removeGear, spec, SPLINE_MODULES, switchKind } from "./kinds";
import { clampText, formatNumber, parseNumber } from "./numbers";
import { edit, editGear, useStore } from "./store";
import { partColor } from "./theme";
import type { BoreType, GearData, GearSpec, Hand, Kind, Load, LoadStep, Project, TrainGear } from "./types";

/** ISO 54, first choice and the common second choice. */
const MODULES = [0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 1, 1.25, 1.5, 1.75, 2, 2.25, 2.5, 3, 3.5, 4, 5, 6, 8, 10];
const PITCHES = [4, 5, 6, 8, 10, 12, 14, 16, 18, 20, 24, 32, 40, 48, 64, 72, 80, 96, 120];

/** Stores every valid number while it is typed; a wrong one is marked and dropped on leaving the field.
 * `auto`: the field may be left to the program (stored as 0); then it shows the number that is used. */
export function NumberField({ label, value, min, max, step = 1, unit, integer, list, disabled, title, auto, onChange }: {
  label: string; value: number; min: number; max: number; step?: number; unit?: string; integer?: boolean;
  list?: number[]; disabled?: boolean; title?: string; auto?: number | ""; onChange: (v: number) => void;
}) {
  const [text, setText] = useState<string | null>(null); // while the field is being edited
  const id = useId();
  const own = auto === undefined || value !== 0;
  const given = own ? formatNumber(value) : auto === "" ? "" : formatNumber(auto);
  const read = (s: string) => (auto !== undefined && !s.trim() ? 0 : parseNumber(s, min, max, integer));
  const wrong = text !== null && read(text) === null;
  const type = (s: string) => {
    setText(s);
    const v = read(s);
    if (v !== null && v !== value && !(v === auto && !own)) onChange(v);
  };
  const nudge = (by: number) => {
    const v = Math.min(max, Math.max(min, Number(((own ? value : auto || 0) + by).toFixed(6))));
    setText(null);
    if (v !== value) onChange(v);
  };
  return (
    <div className={`field${wrong ? " wrong" : ""}${own ? "" : " auto"}`} title={title ?? (auto === undefined ? undefined : t("Empty = calculated by the program"))}>
      <label htmlFor={id}>{label}</label>
      <span className="field-in">
        <input id={id} type="text" inputMode="decimal" spellCheck={false} disabled={disabled} list={list && `${id}-l`}
          placeholder={auto === undefined ? undefined : t("auto")}
          aria-invalid={wrong} value={text ?? given} onChange={(e) => type(e.target.value)}
          onFocus={(e) => e.target.select()} onBlur={() => setText(null)}
          onKeyDown={(e) => {
            if (list) { if (e.key === "Enter") setText(null); return; } // arrows open the list
            if (e.key === "ArrowUp" || e.key === "ArrowDown") {
              e.preventDefault();
              nudge((e.key === "ArrowUp" ? step : -step) * (e.shiftKey ? 10 : 1));
            } else if (e.key === "Enter") setText(null);
          }} />
        {auto !== undefined && own && !disabled
          ? <button type="button" className="reset" title={t("Back to the calculated value")} aria-label={t("Back to the calculated value")} onClick={() => { setText(null); onChange(0); }}>↺</button>
          : <i>{own ? unit : t("auto")}</i>}
      </span>
      {list && <datalist id={`${id}-l`}>{list.map((v) => <option key={v} value={v} />)}</datalist>}
      {wrong && <small>{clampText(min, max, integer)}</small>}
    </div>
  );
}

function Choice<T extends string>({ label, value, options, onChange }: {
  label: string; value: T; options: [T, string][]; onChange: (v: T) => void;
}) {
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <select id={id} value={value} onChange={(e) => onChange(e.target.value as T)}>
        {options.map(([v, text]) => <option key={v} value={v}>{text}</option>)}
      </select>
    </div>
  );
}

/** Opens a chapter of the handbook. */
const Help = ({ chapter }: { chapter: string }) => (
  <button type="button" className="help" title={t("Read about it in the handbook")} aria-label={t("Read about it in the handbook")}
    onClick={(e) => { e.preventDefault(); useStore.setState({ dialog: "handbook", chapter }); }}>
    <Icon name="handbook" size={14} />
  </button>
);

const Card = ({ title, help, children }: { title: string; help?: string; children: ReactNode }) => (
  <section className="card"><h3>{title}{help && <Help chapter={help} />}</h3>{children}</section>
);

function Check({ label, value, title, disabled, onChange }: { label: string; value: boolean; title?: string; disabled?: boolean; onChange: (v: boolean) => void }) {
  return <label className="chk" title={title}><input type="checkbox" checked={value} disabled={disabled} onChange={(e) => onChange(e.target.checked)} /> {label}</label>;
}

/** A card that stays closed until it is wanted. */
const Fold = ({ title, help, open, children }: { title: string; help: string; open?: boolean; children: ReactNode }) => (
  <details className="card fold" open={open}><summary>{title}<Help chapter={help} /></summary>{children}</details>
);

const KINDS: [Kind, string][] = [
  ["external", "External pair"], ["internal", "Internal gear pair"], ["rack", "Rack and pinion"], ["single", "Single gear"],
  ["planetary", "Planetary set"], ["train", "Gear train"], ["worm", "Worm gear"], ["bevel", "Bevel gears"],
  ["belt", "Timing belt"], ["chain", "Roller chain"], ["spline", "Splined shaft"],
];
const HANDS: [Hand, string][] = [["right", "Right"], ["left", "Left"]];
const FLANGES: [GearSpec["flange"], string][] = [["none", "None"], ["both", "On both sides"], ["front", "In front"], ["back", "At the back"]];
/** Usual colours of parts; any other one can be mixed. */
const SWATCHES = ["#e69138", "#c9ced5", "#5b6470", "#d64545", "#93b573", "#7ba7cc", "#c28bb4", "#d3bd62"];

function Colour({ g, n, set }: { g: GearSpec; n: number; set: (patch: Partial<GearSpec>) => void }) {
  const usual = partColor(n, useStore((s) => s.theme));
  const now = (g.color || usual).toLowerCase();
  return (
    <div className="field colour">
      <span>{t("Colour")}</span>
      <span className="swatches">
        {SWATCHES.map((c) => <button key={c} type="button" className={c === now ? "on" : ""} style={{ background: c }} title={c} aria-label={`${t("Colour")} ${c}`} aria-pressed={c === now} onClick={() => set({ color: c })} />)}
        <input type="color" value={now} title={t("Other colour…")} aria-label={t("Other colour…")} onChange={(e) => set({ color: e.target.value })} />
        <button type="button" className="reset" disabled={!g.color} title={t("Default colour")} aria-label={t("Default colour")} onClick={() => set({ color: "" })}>↺</button>
      </span>
    </div>
  );
}

/** Belt or chain: takes the place of the tooth system. */
function Loop({ p }: { p: Project }) {
  const v = useStore((s) => (s.design?.kind === p.kind ? s.design.meshes[0]?.values : undefined));
  const belt = p.kind === "belt";
  const mm = (x: number | undefined) => (x === undefined ? "" : Number(x.toFixed(3)));
  return (
    <Card title={belt ? t("Belt") : t("Chain")} help={p.kind}>
      {belt
        ? <Choice label={t("Profile")} value={p.belt} options={Object.entries(BELTS).map(([k, b]) => [k, `${b.name} (${formatNumber(b.pitch)} mm)`])} onChange={(belt) => edit({ belt })} />
        : <Choice label={t("Chain ISO 606")} value={p.chain} options={Object.entries(CHAINS).map(([k, pitch]) => [k, `${k.toUpperCase()}-1 (${formatNumber(pitch)} mm)`])} onChange={(chain) => edit({ chain })} />}
      <NumberField label={belt ? t("Teeth of the belt") : t("Links of the chain")} value={p.loop} min={0} max={5000} integer auto={v?.loop ?? v?.links ?? ""}
        title={t("Empty = the whole number closest to the desired centre distance")} onChange={(loop) => edit({ loop })} />
      <NumberField label={t("Desired centre distance")} value={p.loop ? 0 : p.wished} min={0} max={10000} unit="mm" auto={mm(v?.a)} disabled={!!p.loop}
        title={p.loop ? t("Calculated from the length") : t("The length is a whole number of teeth: the exact distance is in the results")} onChange={(wished) => edit({ wished })} />
      {belt && <NumberField label={t("Belt width")} value={p.belt_width} min={0} max={1000} unit="mm" auto={mm(v?.belt_width)} title={t("Empty = a little narrower than the pulleys")} onChange={(belt_width) => edit({ belt_width })} />}
      {belt && <div className="hint">{t("Only the MXL and XL grooves follow a standard (ISO 5294, today ISO 19347); the others come from catalogues: test the first part with your belt.")}</div>}
    </Card>
  );
}

function Spline({ p }: { p: Project }) {
  const z = useStore((s) => (s.design?.kind === "spline" ? s.design.gears[0].teeth : ""));
  return (
    <Card title={t("Involute spline DIN 5480")} help="spline">
      <NumberField label={t("Reference diameter dB")} value={p.spline_diameter} min={0.1} max={2000} unit="mm" onChange={(spline_diameter) => edit({ spline_diameter })} />
      <NumberField label={t("Module")} value={p.module} min={0.05} max={100} unit="mm" list={SPLINE_MODULES} onChange={(module) => edit({ module })} />
      <NumberField label={t("Teeth")} value={p.spline_teeth} min={0} max={500} integer auto={z} title={t("Empty = from diameter and module")} onChange={(spline_teeth) => edit({ spline_teeth })} />
      <NumberField label={t("Backlash")} value={p.backlash} min={0} max={5} step={0.01} unit="mm" title={t("Measured along the pitch circle, half on the shaft and half in the hub")} onChange={(backlash) => edit({ backlash })} />
      <div className="hint">{t("30° flanks, centred on the flanks. Fits of DIN 5480 (9H/8f…) are set with the backlash or the allowances below.")}</div>
    </Card>
  );
}

function Teeth({ p }: { p: Project }) {
  const dp = p.pitch_unit === "dp";
  const bevel = p.kind === "bevel";
  const helical = p.kind !== "worm" && !bevel;
  const module = p.kind === "worm" ? t("Axial module") : p.kind === "bevel" ? t("Module at the large end") : t("Normal module");
  return (
    <Card title={t("Tooth system")} help={p.kind === "worm" || bevel ? p.kind : "basics"}>
      <Choice label={t("Pitch")} value={p.pitch_unit} options={[["module", t("Module (mm)")], ["dp", t("Diametral pitch (1/in)")]]}
        onChange={(pitch_unit) => edit({ pitch_unit })} />
      {dp
        ? <NumberField label={t("Normal DP")} value={25.4 / p.module} min={0.254} max={508} unit="1/in" list={PITCHES} onChange={(v) => edit({ module: 25.4 / v })} />
        : <NumberField label={module} value={p.module} min={0.05} max={100} unit="mm" list={MODULES} onChange={(module) => edit({ module })} />}
      <NumberField label={t("Pressure angle")} value={p.pressure_angle} min={10} max={35} step={0.5} unit="°" onChange={(pressure_angle) => edit({ pressure_angle })} />
      {p.kind !== "worm" && (
        <NumberField label={bevel ? t("Spiral angle") : t("Helix angle")} value={p.helix_angle} min={0} max={60} unit="°"
          title={bevel ? t("0 = straight teeth; usual is 35") : t("0 = spur gears")} onChange={(helix_angle) => edit({ helix_angle })} />
      )}
      {(p.kind === "worm" || p.helix_angle > 0) && (
        <Choice label={p.kind === "worm" ? t("Hand") : t("Hand of gear 1")} value={p.hand} options={HANDS.map(([v, text]) => [v, t(text)])} onChange={(hand) => edit({ hand })} />
      )}
      {helical && p.helix_angle > 0 && p.kind !== "rack" && (
        <Check label={t("Herringbone (double helical)")} value={p.herringbone} onChange={(herringbone) => edit({ herringbone })} />
      )}
      {p.kind === "worm" && <NumberField label={t("Pitch diameter of the worm")} value={p.worm_diameter} min={0} max={2000} unit="mm" auto={10 * p.module} onChange={(worm_diameter) => edit({ worm_diameter })} />}
      {p.kind === "worm" && <Check label={t("The wheel embraces the worm")} title={t("Throated wheel: line contact instead of points, but it has to sit exactly in the middle")} value={p.throated} onChange={(throated) => edit({ throated })} />}
      <NumberField label={t("Backlash")} value={p.backlash} min={0} max={5} step={0.01} unit="mm" title={t("Measured along the pitch circle, half taken from each gear")} onChange={(backlash) => edit({ backlash })} />
      <details>
        <summary>{t("Tooth proportions")}</summary>
        <NumberField label={t("Addendum")} value={p.addendum} min={0.3} max={1.5} step={0.05} unit="× m" onChange={(addendum) => edit({ addendum })} />
        <NumberField label={t("Dedendum")} value={p.dedendum} min={0.4} max={2} step={0.05} unit="× m" onChange={(dedendum) => edit({ dedendum })} />
        <NumberField label={t("Root fillet radius")} value={p.fillet} min={0} max={0.6} step={0.02} unit="× m" title={t("Tip radius of the cutter")} onChange={(fillet) => edit({ fillet })} />
        {(p.kind === "external" || p.kind === "planetary" || p.kind === "train") && (
          <Check label={t("Shorten the tips to keep the clearance")} value={p.tip_shortening} onChange={(tip_shortening) => edit({ tip_shortening })} />
        )}
      </details>
    </Card>
  );
}

function Centre({ p }: { p: Project }) {
  const a = useStore((s) => s.design?.meshes[0]?.values.a);
  const fixed = p.center_mode === "fixed";
  return (
    <Card title={t("Centre distance")} help={p.kind === "worm" ? "worm" : "shift"}>
      <label className="chk"><input type="radio" name="centre" checked={!fixed} onChange={() => edit({ center_mode: "auto" })} /> {t("From the profile shifts")}</label>
      <label className="chk"><input type="radio" name="centre" checked={fixed} onChange={() => edit({ center_mode: "fixed", center: Number((a ?? p.center).toFixed(3)) })} /> {t("Given (x2 is calculated)")}</label>
      {fixed && <NumberField label={t("Centre distance")} value={p.center} min={0.01} max={10000} step={0.1} unit="mm" onChange={(center) => edit({ center })} />}
    </Card>
  );
}

function Planets({ p }: { p: Project }) {
  const ring = useStore((s) => s.design?.summary.z3);
  const sum = p.gear1.teeth + (p.ring_teeth || p.gear1.teeth + 2 * p.gear2.teeth);
  const fits = Array.from({ length: 7 }, (_, i) => i + 2).filter((n) => sum % n === 0);
  return (
    <Card title={t("Planetary set")} help="planetary">
      <NumberField label={t("Number of planets")} value={p.planets} min={1} max={12} integer onChange={(planets) => edit({ planets })}
        title={fits.length ? t("Evenly spaced with these teeth: {list}", { list: fits.join(", ") }) : undefined} />
      <NumberField label={t("Teeth of the ring")} value={p.ring_teeth} min={0} max={1000} integer auto={ring ?? ""} onChange={(ring_teeth) => edit({ ring_teeth })}
        title={t("Empty = sun + 2 × planet. Another number shifts the profile of the ring")} />
      <Choice label={t("Fixed member")} value={p.fixed} options={[["ring", t("Ring")], ["sun", t("Sun")], ["carrier", t("Carrier")]]} onChange={(fixed) => edit({ fixed })} />
      <Check label={t("Include the carrier")} title={t("A plate below the gears, with a pin for every planet")} value={p.carrier}
        onChange={(carrier) => {
          edit({ carrier, ...(carrier && p.gear2.bore_type !== "round" ? { gear2: { ...p.gear2, bore_type: "round" } } : {}) }, "");
          useStore.setState((s) => ({ active: carrier ? 4 : Math.min(s.active, 3), hidden: s.hidden.filter((n) => n !== 4) }));
        }} />
    </Card>
  );
}

/** The gears of a train, and how the chosen one is linked to the others. */
function Train({ p, n }: { p: Project; n: number }) {
  const design = useStore((s) => s.design);
  const g = p.train[n - 1];
  const choose = (active: number) => useStore.setState({ active });
  const set = (patch: Partial<TrainGear>) => editGear(n, patch);
  const above = p.train.slice(0, n - 1).map((_, i): [string, string] => [String(i + 1), gearName(p, i + 1)]);
  const link = (kind: TrainGear["link"]) => {
    const at = design?.placed[n - 1]?.at;
    set(kind === "free" && at ? { link: kind, x: Number(at[0].toFixed(3)), y: Number(at[1].toFixed(3)), z: Number(at[2].toFixed(3)) }
      : { link: kind, z: kind === "shaft" ? p.train[g.to - 1].width : 0 });
  };
  const text = (q: TrainGear) => (q.link === "mesh" ? t("in mesh with {n}", { n: q.to }) : q.link === "shaft" ? t("on the shaft of {n}", { n: q.to }) : t("free"));
  return (
    <Card title={t("Gears of the train")} help="train">
      <div className="train" role="listbox" aria-label={t("Gears of the train")}>
        {p.train.map((q, i) => (
          <button key={i} role="option" aria-selected={n === i + 1} className={n === i + 1 ? "on" : ""} onClick={() => choose(i + 1)}>
            <b>{gearName(p, i + 1)}</b><span>z{q.teeth} · {text(q)}</span>
          </button>
        ))}
      </div>
      <div className="row-inputs">
        <button disabled={p.train.length >= MAX_TRAIN} title={t("A new gear in mesh with the chosen one")} onClick={() => { edit({ train: addGear(p, n) }, ""); choose(p.train.length + 1); }}>{t("Add a gear")}</button>
        <button disabled={p.train.length < 2} onClick={() => { edit({ train: removeGear(p, n, design) }, ""); choose(Math.max(1, n - 1)); }}>{t("Remove {name}", { name: t("Gear {n}", { n }) })}</button>
      </div>
      <div className="field wide">
        <label htmlFor="gear-name">{t("Name")}</label>
        <input id="gear-name" type="text" maxLength={60} value={g.name} onChange={(e) => set({ name: e.target.value })} />
      </div>
      <Choice label={t("Tooth type")} value={g.shape} options={[["external", t("external")], ["internal", t("internal (ring gear)")]]} onChange={(shape) => set({ shape })} />
      {n > 1 && (
        <>
          <Choice label={t("Position")} value={g.link} options={[["mesh", t("In mesh")], ["shaft", t("On the same shaft")], ["free", t("Free (x, y, z)")]]} onChange={link} />
          {g.link !== "free" && <Choice label={t("With")} value={String(g.to)} options={above} onChange={(to) => set({ to: Number(to) })} />}
        </>
      )}
      {g.link === "free" && (
        <>
          <NumberField label="X" value={g.x} min={-10000} max={10000} unit="mm" onChange={(x) => set({ x })} />
          <NumberField label="Y" value={g.y} min={-10000} max={10000} unit="mm" onChange={(y) => set({ y })} />
        </>
      )}
      <NumberField label={g.link === "mesh" ? t("Direction") : t("Rotation angle")} value={g.angle} min={-360} max={360} step={5} unit="°"
        title={g.link === "mesh" ? t("From the other gear: 0 = right, 90 = up. Can be dragged in the 3D view") : undefined} onChange={(angle) => set({ angle })} />
      <NumberField label={g.link === "free" ? "Z" : t("Shift along the axis")} value={g.z} min={-10000} max={10000} unit="mm" onChange={(z) => set({ z })} />
      {g.link !== "mesh" && (
        <>
          <NumberField label={t("Module of this gear")} value={g.module} min={0} max={100} unit="mm" auto={p.module} onChange={(module) => set({ module })} />
          <Check label={t("Helix angle of this gear")} value={g.helix_angle !== null} onChange={(own) => set({ helix_angle: own ? p.helix_angle : null })} />
          {g.helix_angle !== null && <NumberField label={t("Helix angle")} value={g.helix_angle} min={0} max={60} unit="°" onChange={(helix_angle) => set({ helix_angle })} />}
          {(g.helix_angle ?? p.helix_angle) > 0 && <Choice label={t("Hand")} value={g.hand} options={HANDS.map(([v, x]) => [v, t(x)])} onChange={(hand) => set({ hand })} />}
        </>
      )}
    </Card>
  );
}

const BORES: [BoreType, string][] = [["none", "None"], ["round", "Round"], ["keyway", "Keyway"], ["dcut", "D shaft"]];

function MaterialFields({ g, set }: { g: GearSpec; set: (patch: Partial<GearSpec>) => void }) {
  const materials = useStore((s) => s.materials);
  const m = materials.find((x) => x.key === g.material);
  const own = g.material === "custom";
  return (
    <>
      <h4>{t("Material")}</h4>
      <Choice label={t("Material")} value={g.material} options={[...materials.map((x): [string, string] => [x.key, x.name[getLang()]]), ["custom", t("Custom values")]]}
        onChange={(material) => set(material === "custom" && m && !g.sigma_h ? { material, sigma_h: m.sh, sigma_f: m.sf, modulus: m.e } : { material })} />
      {own ? (
        <>
          <NumberField label="σH lim" value={g.sigma_h} min={0} max={5000} step={10} unit="MPa" onChange={(sigma_h) => set({ sigma_h })} />
          <NumberField label="σF lim" value={g.sigma_f} min={0} max={5000} step={5} unit="MPa" onChange={(sigma_f) => set({ sigma_f })} />
          <NumberField label="E" value={g.modulus} min={0} max={1e6} step={1000} unit="MPa" onChange={(modulus) => set({ modulus })} />
        </>
      ) : m && (
        <div className={m.estimate ? "hint warn" : "hint"}>
          σH lim {m.sh} · σF lim {m.sf} · E {m.e} MPa{m.estimate ? ` — ${t("estimated values: test your own parts")}` : ""}
        </div>
      )}
    </>
  );
}

/** The thickness that the server took: discs in front of the teeth and behind them. */
function flangeWidth(data: GearData | undefined): number | undefined {
  const d = data?.discs?.find(([, , , , z1, through]) => through === 2 && (z1 <= 1e-6 || z1 > (data?.width ?? 0)));
  return d && Number((d[4] - d[3]).toFixed(3));
}

function Gear({ p, n }: { p: Project; n: number }) {
  const g = spec(p, n);
  const data = useStore((s) => s.design?.gears[n - 1]);
  const x2 = useStore((s) => (p.kind === "planetary" ? s.design?.summary.x3 : s.design?.meshes[0]?.values.x2));
  const auto = data?.auto;
  const set = (patch: Partial<GearSpec>) => editGear(n, patch);
  const rack = p.kind === "rack" && n === 2, worm = p.kind === "worm" && n === 1, bevel = p.kind === "bevel";
  const planetRing = p.kind === "planetary" && n === 3, carrier = p.kind === "planetary" && n === 4;
  const pulley = p.kind === "belt", sprocket = p.kind === "chain", shaft = p.kind === "spline" && n === 1, hub = p.kind === "spline" && n === 2;
  const gear = !(carrier || pulley || sprocket || shaft || hub); // has teeth of its own choice
  const ring = planetRing || hub || (p.kind === "internal" && n === 2) || (p.kind === "train" && p.train[n - 1].shape === "internal");
  const follows = planetRing || (n === 2 && p.center_mode === "fixed" && ["external", "internal", "worm"].includes(p.kind)) || (bevel && n === 2);
  const shift = bevel && n === 2 ? 0 - p.gear1.shift : follows ? Number((x2 ?? 0).toFixed(4)) : g.shift;
  const solid = !rack && !ring;
  const throated = p.kind === "worm" && n === 2 && p.throated;
  const mm = (key: string) => (data?.values[key] === undefined ? "" : Number(data.values[key].toFixed(3)));
  return (
    <>
      {!planetRing && (gear || pulley || sprocket) && <NumberField label={rack ? t("Tooth spaces") : worm ? t("Starts") : t("Teeth")} value={g.teeth} min={rack || worm ? 1 : pulley ? 8 : sprocket ? 9 : 4} max={worm ? 12 : 1000} integer onChange={(teeth) => set({ teeth })} />}
      {!rack && !worm && gear && (
        <NumberField label={t("Profile shift x")} value={shift} min={-3} max={3} step={0.05} disabled={follows} unit="× m"
          title={!follows ? undefined : bevel ? t("Opposite to that of gear 1") : t("Calculated from the centre distance")} onChange={(shift) => set({ shift })} />
      )}
      {sprocket && <NumberField label={t("Face width")} value={data?.width ?? 0} min={0} max={2000} unit="mm" disabled title={t("Given by the chain")} onChange={() => undefined} />}
      {!(bevel && n === 2) && !sprocket && <NumberField label={worm ? t("Length") : carrier ? t("Plate thickness") : t("Face width")} value={g.width} min={0.1} max={2000} unit="mm" onChange={(width) => set({ width })} />}
      {(!solid || bevel || carrier) && (
        <NumberField label={carrier ? t("Rim around the pins") : ring ? t("Rim thickness") : bevel ? t("Material below the teeth") : t("Height below the teeth")} value={g.rim} min={0.1} max={2000} step={0.5} unit="mm" onChange={(rim) => set({ rim })} />
      )}
      {pulley && (
        <>
          <Choice label={t("Flanges")} value={g.flange} options={FLANGES.map(([v, text]) => [v, t(text)])} onChange={(flange) => set({ flange })} />
          {g.flange !== "none" && (
            <>
              <NumberField label={t("Flange thickness")} value={g.flange_width} min={0} max={200} step={0.1} unit="mm" title={t("Empty = from the belt")} auto={flangeWidth(data) ?? ""} onChange={(flange_width) => set({ flange_width })} />
              <NumberField label={t("Flange diameter")} value={g.flange_diameter} min={0} max={5000} step={0.5} unit="mm" title={t("Empty = from the belt")} auto={mm("flange_d")} onChange={(flange_diameter) => set({ flange_diameter })} />
            </>
          )}
        </>
      )}
      {!rack && !bevel && !carrier && !pulley && !sprocket && !throated && <NumberField label={t("Tip chamfer")} value={g.chamfer} min={0} max={100} step={0.1} unit="mm" title={t("45°, on both faces; 0 = none")} onChange={(chamfer) => set({ chamfer })} />}
      {solid && (
        <>
          <h4>{t("Bore")}</h4>
          <Choice label={t("Shape")} value={g.bore_type} options={BORES.map(([v, text]) => [v, t(text)])} onChange={(bore_type) => set({ bore_type })} />
          {g.bore_type !== "none" && <NumberField label={t("Bore diameter")} value={g.bore} min={0.1} max={5000} step={0.5} unit="mm" onChange={(bore) => set({ bore })} />}
          {g.bore_type === "keyway" && (
            <>
              <NumberField label={t("Keyway width")} value={g.key_width} min={0} max={500} step={0.5} unit="mm" title={t("Empty = from DIN 6885")} auto={auto?.key_width ?? ""} onChange={(key_width) => set({ key_width })} />
              <NumberField label={t("Keyway depth in the hub")} value={g.key_depth} min={0} max={500} step={0.1} unit="mm" title={t("Empty = from DIN 6885")} auto={auto?.key_depth ?? ""} onChange={(key_depth) => set({ key_depth })} />
              <Check label={t("Include the key")} title={t("A separate part, sized to DIN 6885")} value={g.key} onChange={(key) => set({ key })} />
              {g.key && <NumberField label={t("Length of the key")} value={g.key_length} min={0} max={2000} unit="mm" title={t("Empty = as long as the bore")} auto={auto?.key_length ?? ""} onChange={(key_length) => set({ key_length })} />}
            </>
          )}
          {g.bore_type === "dcut" && (
            <NumberField label={t("Flat to opposite wall")} value={g.flat} min={0} max={5000} step={0.1} unit="mm" title={t("Empty = 0.9 × bore")} auto={auto?.flat ?? ""} onChange={(flat) => set({ flat })} />
          )}
          <h4>{shaft ? t("Shaft behind the teeth") : t("Hub")}</h4>
          <NumberField label={shaft ? t("Diameter") : t("Hub diameter")} value={g.hub_diameter} min={0} max={5000} unit="mm" title={shaft ? t("0 = none") : t("0 = no hub")} onChange={(hub_diameter) => set({ hub_diameter })} />
          <NumberField label={shaft ? t("Length") : t("Hub length")} value={g.hub_length} min={0} max={2000} unit="mm" title={shaft ? t("0 = none") : t("0 = no hub")} onChange={(hub_length) => set({ hub_length })} />
          {!worm && !bevel && !carrier && !shaft && (
            <>
              <h4>{t("Lightening holes")}</h4>
              <NumberField label={t("Number of holes")} value={g.holes} min={0} max={60} integer title={t("0 = none")}
                onChange={(holes) => set(holes && !g.hole_diameter && data?.circles.df ? { holes, hole_diameter: Number(Math.max(0.5, (data.circles.df - g.bore / 2) * 0.4).toFixed(1)) } : { holes })} />
              {g.holes > 0 && (
                <>
                  <NumberField label={t("Hole diameter")} value={g.hole_diameter} min={0} max={2000} step={0.5} unit="mm" onChange={(hole_diameter) => set({ hole_diameter })} />
                  <NumberField label={t("Pitch circle of the holes")} value={g.hole_circle} min={0} max={5000} unit="mm" title={t("Empty = halfway between bore and teeth")} auto="" onChange={(hole_circle) => set({ hole_circle })} />
                </>
              )}
            </>
          )}
        </>
      )}
      {p.load.on && !rack && gear && <MaterialFields g={g} set={set} />}
      <Colour g={g} n={n} set={set} />
    </>
  );
}

function Tolerances({ p }: { p: Project }) {
  const pin = useStore((s) => s.design?.gears[Math.min(s.active, s.design.gears.length) - 1]?.values.pin);
  return (
    <Fold title={t("Accuracy and measuring")} help="accuracy">
      {p.kind !== "spline" && <NumberField label={t("Tolerance class ISO 1328")} value={p.quality} min={1} max={11} integer onChange={(quality) => edit({ quality })} />}
      <NumberField label={t("Tooth thickness, upper allowance")} value={p.thick_upper} min={-5000} max={0} step={5} unit="µm" title={t("Negative: thinner teeth, for backlash")} onChange={(thick_upper) => edit({ thick_upper })} />
      <NumberField label={t("Tooth thickness, lower allowance")} value={p.thick_lower} min={-5000} max={0} step={5} unit="µm" title={t("Negative: thinner teeth, for backlash")} onChange={(thick_lower) => edit({ thick_lower })} />
      <NumberField label={t("Measuring pin diameter")} value={p.pin} min={0} max={200} step={0.1} unit="mm" auto={pin ?? ""} onChange={(pin) => edit({ pin })} />
    </Fold>
  );
}

const LEVELS = 12;

/** Torque, speed and time of the levels of a load spectrum. */
function Spectrum({ steps, onChange }: { steps: LoadStep[]; onChange: (steps: LoadStep[]) => void }) {
  const total = steps.reduce((sum, s) => sum + s.share, 0);
  const change = (i: number, patch: Partial<LoadStep>) => onChange(steps.map((s, k) => (k === i ? { ...s, ...patch } : s)));
  return (
    <div className="spectrum">
      <div className="level head"><span>{t("Torque %")}</span><span>{t("Speed %")}</span><span>{t("Time share")}</span><span /></div>
      {steps.map((s, i) => (
        <div key={i} className="level" title={total > 0 ? t("Level {n}: {share} % of the time", { n: i + 1, share: ((s.share / total) * 100).toFixed(1) }) : undefined}>
          <Cell label={t("Torque %")} value={s.torque} max={500} onChange={(torque) => change(i, { torque })} />
          <Cell label={t("Speed %")} value={s.speed} max={500} onChange={(speed) => change(i, { speed })} />
          <Cell label={t("Time share")} value={s.share} max={1e6} onChange={(share) => change(i, { share })} />
          <button type="button" disabled={steps.length < 2} title={t("Remove the level")} aria-label={t("Remove the level")} onClick={() => onChange(steps.filter((_, k) => k !== i))}>×</button>
        </div>
      ))}
      <button type="button" disabled={steps.length >= LEVELS} onClick={() => onChange([...steps, { torque: 100, speed: 100, share: 10 }])}>{t("Add a level")}</button>
      {!(total > 0) && <small className="bad">{t("One level needs a share of the time")}</small>}
      <small>{t("In % of the torque and speed above. KA multiplies every level: set it to 1 if the levels already contain the shocks.")}</small>
    </div>
  );
}

function Cell({ label, value, max, onChange }: { label: string; value: number; max: number; onChange: (v: number) => void }) {
  const [text, setText] = useState<string | null>(null);
  const wrong = text !== null && parseNumber(text, 0, max) === null;
  return (
    <input type="text" inputMode="decimal" spellCheck={false} aria-label={label} aria-invalid={wrong} title={wrong ? clampText(0, max) : undefined} value={text ?? formatNumber(value)}
      onFocus={(e) => e.target.select()} onBlur={() => setText(null)} onKeyDown={(e) => { if (e.key === "Enter") setText(null); }}
      onChange={(e) => {
        setText(e.target.value);
        const v = parseNumber(e.target.value, 0, max);
        if (v !== null && v !== value) onChange(v);
      }} />
  );
}

function Strength({ p }: { p: Project }) {
  const l = p.load;
  const levels = l.spectrum ?? []; // a recovered file of an older version
  const set = (patch: Partial<Load>) => edit({ load: { ...l, ...patch } }, `load.${Object.keys(patch).join()}`);
  const loose = p.kind === "belt" || p.kind === "chain" || p.kind === "spline"; // no rolling teeth, other methods
  const what = p.kind === "belt" ? t("Calculate the belt force") : p.kind === "chain" ? t("Check the chain") : p.kind === "spline" ? t("Calculate the flank pressure") : t("Check the strength (ISO 6336)");
  return (
    <Fold title={t("Load and strength")} help={loose || p.kind === "worm" ? p.kind : "strength"} open={l.on}>
      <Check label={what} value={l.on} onChange={(on) => set({ on })} />
      {l.on && (
        <>
          <NumberField label={p.kind === "spline" ? t("Torque") : loose ? t("Torque on wheel 1") : t("Torque on gear 1")} value={l.torque} min={0} max={1e7} step={0.1} unit="N·m" onChange={(torque) => set({ torque })} />
          {p.kind !== "spline" && <NumberField label={loose ? t("Speed of wheel 1") : t("Speed of gear 1")} value={l.speed} min={0} max={200000} step={10} unit="rpm" onChange={(speed) => set({ speed })} />}
          {!loose && <NumberField label={t("Operating hours")} value={l.hours} min={0.1} max={1e6} step={100} unit="h" onChange={(hours) => set({ hours })} />}
          <NumberField label={t("Application factor KA")} value={l.ka} min={1} max={5} step={0.05} title={t("Shocks from motor and load: 1 = uniform, 1.25 = light, 1.75 = heavy")} onChange={(ka) => set({ ka })} />
          {!loose && (
            <>
              <NumberField label={t("Face load factor KHβ")} value={l.kb} min={1} max={5} step={0.05} title={t("Uneven load over the face width: 1.1 = stiff shafts, 1.5 = overhung gear")} onChange={(kb) => set({ kb })} />
              {p.kind !== "worm" && p.kind !== "bevel" && <Check label={t("Crowned teeth")} title={t("The ends of the teeth carry little: the root is then calculated with KFβ = KHβ")} value={l.crowned} onChange={(crowned) => set({ crowned })} />}
              <Check label={t("Load spectrum")} title={t("The load changes during the life: the damage of all levels is added up (Miner)")} value={levels.length > 0}
                onChange={(on) => set({ spectrum: on ? [{ torque: 100, speed: 100, share: 20 }, { torque: 60, speed: 100, share: 80 }] : [] })} />
              {levels.length > 0 && <Spectrum steps={levels} onChange={(spectrum) => set({ spectrum })} />}
              <NumberField label={t("Minimum safety factor SH")} value={l.safety_h} min={0.5} max={5} step={0.1} onChange={(safety_h) => set({ safety_h })} />
              <NumberField label={t("Minimum safety factor SF")} value={l.safety_f} min={0.5} max={5} step={0.1} onChange={(safety_f) => set({ safety_f })} />
              {p.kind === "worm" && <NumberField label={t("Friction coefficient")} value={l.friction} min={0.001} max={0.5} step={0.01} onChange={(friction) => set({ friction })} />}
              <button onClick={() => void suggestModule()} title={t("Keeps tooth numbers and widths, and takes the smallest standard module that passes")}>{t("Find the smallest module")}</button>
            </>
          )}
        </>
      )}
    </Fold>
  );
}

export default function Inputs({ project: p }: { project: Project }) {
  const count = partCount(p);
  const n = Math.min(useStore((s) => s.active), count);
  const [name, setName] = useState(p.name);
  useEffect(() => setName(p.name), [p.name]);
  return (
    <aside className="inputs">
      <section className="card">
        <div className="kinds" role="radiogroup" aria-label={t("Gear type")}>
          {KINDS.map(([k, text]) => (
            <button key={k} role="radio" aria-checked={p.kind === k} className={p.kind === k ? "on" : ""}
              onClick={() => { if (p.kind !== k) { edit(switchKind(p, k), ""); useStore.setState({ active: 1, hidden: [] }); } }}>
              <Icon name={k} size={22} /><span>{t(text)}</span>
            </button>
          ))}
        </div>
        <div className="field wide">
          <label htmlFor="name">{t("Name")}</label>
          <input id="name" type="text" maxLength={100} value={name} title={t("Used for the file names")} onChange={(e) => { setName(e.target.value); edit({ name: e.target.value }); }} />
        </div>
      </section>
      {p.kind === "belt" || p.kind === "chain" ? <Loop p={p} /> : p.kind === "spline" ? <Spline p={p} /> : <Teeth p={p} />}
      {(p.kind === "external" || p.kind === "internal" || p.kind === "worm") && <Centre p={p} />}
      {p.kind === "planetary" && <Planets p={p} />}
      {p.kind === "train" && <Train key={`t${n}`} p={p} n={n} />}
      <section className="card">
        {count > 1 && p.kind !== "train" ? (
          <div className="tabs" role="tablist" style={{ gridTemplateColumns: `repeat(${count}, minmax(0, 1fr))` }}>
            {Array.from({ length: count }, (_, i) => i + 1).map((i) => (
              <button key={i} role="tab" aria-selected={n === i} className={n === i ? "on" : ""} onClick={() => useStore.setState({ active: i })}>{gearName(p, i)}</button>
            ))}
          </div>
        ) : <h3>{gearName(p, n)}</h3>}
        <Gear key={`${p.kind}${n}`} p={p} n={n} />
      </section>
      <Strength p={p} />
      {!["worm", "bevel", "belt", "chain"].includes(p.kind) && <Tolerances p={p} />}
    </aside>
  );
}
