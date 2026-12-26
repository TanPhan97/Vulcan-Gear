/** Right panel: warnings and calculated dimensions. */
import { t, tr } from "./i18n";
import { gearName, shortName } from "./kinds";
import { useStore } from "./store";
import type { GearData, MeshData } from "./types";

type Row = [key: string, label: string, unit: string, digits: number];

export const MESH: Row[] = [
  ["a", "Centre distance", "mm", 4], ["a0", "Reference centre distance", "mm", 4], ["ratio", "Gear ratio", "", 4],
  ["loop", "Teeth of the belt", "", 0], ["links", "Links of the chain", "", 0], ["loop_length", "Length of the belt or chain", "mm", 3], ["belt_width", "Belt width", "mm", 2],
  ["wrap", "Wrap angle on the small wheel", "°", 1], ["inside", "Teeth in mesh on the small wheel", "", 1], ["db_ref", "Reference diameter dB", "mm", 3],
  ["bearing_h", "Contact height of the teeth", "mm", 3], ["bearing_l", "Contact length", "mm", 2],
  ["travel", "Rack travel per turn", "mm", 4], ["lead_angle", "Lead angle", "°", 4], ["q", "Diameter quotient q", "", 3],
  ["efficiency", "Meshing efficiency", "%", 1], ["cone", "Cone distance", "mm", 4], ["alpha_w", "Operating pressure angle", "°", 4],
  ["eps_a", "Transverse contact ratio", "", 3], ["eps_b", "Overlap ratio", "", 3], ["eps", "Total contact ratio", "", 3],
  ["c1", "Tip clearance of the first gear", "mm", 3], ["c2", "Tip clearance of the second gear", "mm", 3],
  ["jt", "Circumferential backlash", "mm", 3], ["jn", "Normal backlash", "mm", 3],
];

export const SUMMARY: Row[] = [
  ["total", "Total ratio", "", 4], ["a", "Centre distance", "mm", 4], ["z3", "Teeth of the ring", "", 0], ["x3", "Profile shift of the ring", "", 4],
  ["carrier", "Carrier turns per input turn", "", 4],
];

export const GEAR: Row[] = [
  ["z", "Teeth", "", 0], ["zv", "Virtual number of teeth", "", 3], ["x", "Profile shift x", "", 4], ["d", "Pitch diameter", "mm", 4], ["da", "Tip diameter", "mm", 4],
  ["df", "Root diameter", "mm", 4], ["db", "Base diameter", "mm", 4], ["dform", "Form diameter", "mm", 4], ["outer", "Outside diameter", "mm", 3],
  ["flange_d", "Flange diameter", "mm", 3], ["throat_r", "Throat radius", "mm", 3], ["pins", "Pins", "", 0], ["pin_d", "Pin diameter", "mm", 3], ["pin_l", "Pin length", "mm", 3],
  ["delta", "Pitch cone angle", "°", 4], ["delta_a", "Tip cone angle", "°", 4], ["delta_f", "Root cone angle", "°", 4],
  ["pitch", "Tooth pitch", "mm", 4], ["length", "Length", "mm", 3], ["height", "Total height", "mm", 3], ["h", "Tooth height", "mm", 4],
  ["tip", "Tip thickness", "mm", 3], ["lead", "Lead", "mm", 3], ["volume", "Volume", "mm³", 1],
];

export const MEASURE: Row[] = [
  ["span_k", "Teeth spanned k", "", 0], ["span", "Span measurement Wk", "mm", 4], ["span_max", "Wk, maximum", "mm", 4], ["span_min", "Wk, minimum", "mm", 4],
  ["pin", "Measuring pin diameter", "mm", 3], ["over_pins", "Measurement over pins", "mm", 4], ["pins_max", "Over pins, maximum", "mm", 4], ["pins_min", "Over pins, minimum", "mm", 4],
  ["fpt", "Single pitch deviation fpt", "µm", 1], ["Fp", "Total pitch deviation Fp", "µm", 1], ["Fa", "Total profile deviation Fα", "µm", 1],
  ["ffa", "Profile form deviation ffα", "µm", 1], ["fHa", "Profile slope deviation fHα", "µm", 1], ["Fb", "Total helix deviation Fβ", "µm", 1],
  ["ffb", "Helix form deviation ffβ", "µm", 1], ["fHb", "Helix slope deviation fHβ", "µm", 1], ["Fr", "Runout Fr", "µm", 1],
];

export const STRENGTH: Row[] = [
  ["ft", "Tangential force", "N", 1], ["v", "Pitch line speed", "m/s", 3], ["sh", "Contact stress σH", "MPa", 1],
  ["SH1", "Pitting safety factor SH, first gear", "", 2], ["SH2", "Pitting safety factor SH, second gear", "", 2],
  ["sf1", "Tooth root stress σF, first gear", "MPa", 1], ["sf2", "Tooth root stress σF, second gear", "MPa", 1],
  ["SF1", "Bending safety factor SF, first gear", "", 2], ["SF2", "Bending safety factor SF, second gear", "", 2],
  ["force_w", "Force per mm of belt width", "N/mm", 2], ["chain_s", "Static safety factor of the chain", "", 1], ["dm", "Mean diameter", "mm", 3],
  ["pressure", "Flank pressure", "MPa", 2],
  ["t2", "Output torque", "N·m", 2], ["loss", "Power loss", "W", 2],
];

/** There is a number, but only the maker of the belt or the material of the shaft gives its limit. */
const OPEN: Record<string, string> = {
  belt: "Compare the force per width with the one that the maker of the belt allows",
  spline: "Compare the pressure with the one that shaft and hub allow",
};

const num = (v: number | undefined, digits: number) => (v === undefined ? "–" : v >= 1e8 ? "∞" : v.toFixed(digits));

function Values({ rows, columns, names }: { rows: Row[]; columns: Record<string, number>[]; names?: string[] }) {
  return (
    <table>
      {names && names.length > 1 && <thead><tr><th />{names.map((n, i) => <td key={i}>{n}</td>)}<td /></tr></thead>}
      <tbody>
        {rows.filter(([k]) => columns.some((c) => c[k] !== undefined)).map(([k, label, unit, digits]) => (
          <tr key={k}><th>{t(label)}</th>{columns.map((c, i) => <td key={i}>{num(c[k], digits)}</td>)}<td className="unit">{unit}</td></tr>
        ))}
      </tbody>
    </table>
  );
}

export default function Results() {
  const design = useStore((s) => s.design);
  const error = useStore((s) => s.error);
  const project = useStore((s) => s.project!);
  const active = useStore((s) => s.active);
  if (!design) return <aside className="results">{error && <div className="issue error">{tr(error)}</div>}</aside>;
  const { gears, placed, meshes, summary, strength, issues } = design;
  const issue = (level: string, text: string, key: number | string) => <div key={key} className={`issue ${level}`}>{text}</div>;
  // three columns fit; of a longer train the gear that is edited
  const columns: GearData[] = gears.length > 3 ? gears.filter((g) => g.index === Math.min(active, gears.length)) : gears;
  const names = columns.map((g) => shortName(project, g.index));
  // the planets all have the same mesh
  const parts = (m: MeshData): [number, number] => [placed[m.a].part, placed[m.b].part];
  const different = meshes.filter((m, i) => meshes.findIndex((o) => parts(o).join() === parts(m).join()) === i);
  const pair = ([a, b]: [number, number]) => (gears.length > 2 ? `${shortName(project, a)} – ${shortName(project, b)}` : "");
  const same = design.kind === project.kind; // else the names belong to another set, for a moment
  return (
    <aside className="results">
      <section className="card" aria-live="polite">
        <h3>{t("Check")}</h3>
        {error && issue("error", tr(error), "e")}
        {!error && issues.map((i, k) => issue(i.level, (i.gear && same ? `${gearName(project, i.gear)}: ` : "") + tr(i), k))}
        {!error && !issues.length && issue("ok", t("No problems found"), "ok")}
      </section>
      <div className={error || !same ? "stale" : ""}>
        {strength.map((s) => (
          <section key={s.parts.join()} className="card">
            <h3>{t("Strength")}{pair(s.parts) && `: ${pair(s.parts)}`}</h3>
            {s.failed ? issue("warn", t("The method does not cover these tooth proportions"), "f")
              : s.ok === null ? issue("info", t(OPEN[s.kind] ?? OPEN.spline), "info")
              : s.ok ? issue("ok", t("Sufficient"), "ok")
              : issue("error", s.kind === "chain" ? t("Not sufficient (at least 7): use a larger chain or more teeth") : t("Not sufficient: use a larger module, wider gears or a stronger material"), "no")}
            {s.thin && issue("warn", t("Very thin rim behind the teeth: the root stress can be higher than calculated"), "t")}
            <Values rows={STRENGTH} columns={[s.values]} />
            {s.steps.length > 0 && (
              <table className="levels">
                <thead><tr><th>{t("Level")}</th><td>{t("Torque %")}</td><td>{t("Speed %")}</td><td>{t("Time %")}</td>{s.values.sh !== undefined && <td>σH</td>}<td>σF</td></tr></thead>
                <tbody>
                  {s.steps.map((q, i) => (
                    <tr key={i}><th>{i + 1}</th><td>{num(q.torque, 0)}</td><td>{num(q.speed, 0)}</td><td>{num(q.share, 1)}</td>
                      {s.values.sh !== undefined && <td>{num(Math.max(q.sh1 ?? 0, q.sh2 ?? 0), 0)}</td>}<td>{num(Math.max(q.sf1 ?? 0, q.sf2 ?? 0), 1)}</td></tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        ))}
        {Object.keys(summary).length > 0 && (
          <section className="card"><h3>{t("Whole set")}</h3><Values rows={SUMMARY} columns={[summary]} /></section>
        )}
        {different.map((m, i) => (
          <details key={i} className="card fold" open={different.length < 3}>
            <summary>{pair(parts(m)) || t("Pair")}</summary>
            <Values rows={MESH} columns={[m.values]} />
          </details>
        ))}
        <section className="card">
          <h3>{gears.length > 3 ? names[0] : t("Dimensions")}</h3>
          <Values rows={GEAR} columns={columns.map((g) => g.values)} names={names} />
          {columns.some((g) => g.hand) && (
            <table><tbody><tr><th>{t("Hand")}</th>{columns.map((g) => <td key={g.index}>{g.hand === "right" ? t("Right") : g.hand ? t("Left") : "–"}</td>)}<td className="unit" /></tr></tbody></table>
          )}
        </section>
        {columns.some((g) => g.values.fpt !== undefined || g.values.over_pins !== undefined) && (
          <details className="card fold">
            <summary>{t("Measuring and tolerances")}</summary>
            <Values rows={MEASURE} columns={columns.map((g) => g.values)} names={names} />
            <button type="button" onClick={() => useStore.setState({ dialog: "measured" })}>{t("Check a made gear…")}</button>
          </details>
        )}
      </div>
    </aside>
  );
}
