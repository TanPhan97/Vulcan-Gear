/** The parts of a project, and what has to change with the kind of the set. No React in here. */
import { t } from "./i18n";
import type { Design, GearSpec, Kind, Project, TrainGear } from "./types";

export const MAX_TRAIN = 24;

/** Parts that the user can edit. The ring of a planetary set is one. */
export function partCount(p: Project): number {
  if (p.kind === "planetary") return p.carrier ? 4 : 3;
  return p.kind === "train" ? p.train.length : p.kind === "single" ? 1 : 2;
}

export function spec(p: Project, n: number): GearSpec {
  if (p.kind === "train") return p.train[Math.min(n, p.train.length) - 1];
  return [p.gear1, p.gear2, p.gear3, p.gear4][n - 1] ?? p.gear1;
}

export function gearName(p: Project, n: number): string {
  if (p.kind === "train") {
    const own = p.train[n - 1]?.name;
    return own ? `${t("Gear {n}", { n })} (${own})` : t("Gear {n}", { n });
  }
  const names: Record<Exclude<Kind, "train">, string[]> = {
    single: ["Gear"], external: ["Gear 1 (pinion)", "Gear 2"], internal: ["Gear 1 (pinion)", "Gear 2 (ring)"],
    rack: ["Gear 1 (pinion)", "Rack"], planetary: ["Sun", "Planet", "Ring", "Carrier"], worm: ["Worm", "Worm wheel"], bevel: ["Gear 1 (pinion)", "Gear 2"],
    belt: ["Pulley 1", "Pulley 2"], chain: ["Sprocket 1", "Sprocket 2"], spline: ["Shaft", "Hub (sleeve)"],
  };
  return t(names[p.kind][n - 1] ?? "Gear");
}

/** For tables: without what stands in brackets. */
export const shortName = (p: Project, n: number) => gearName(p, n).replace(/ \(.*/, "");

/** Timing belts: name and pitch (drives.py, BELTS). */
export const BELTS: Record<string, { name: string; pitch: number }> = {
  "gt2-2m": { name: "GT2 2M", pitch: 2 }, "gt2-3m": { name: "GT2 3M", pitch: 3 }, "gt2-5m": { name: "GT2 5M", pitch: 5 },
  "htd-3m": { name: "HTD 3M", pitch: 3 }, "htd-5m": { name: "HTD 5M", pitch: 5 }, "htd-8m": { name: "HTD 8M", pitch: 8 },
  "t2.5": { name: "T2.5", pitch: 2.5 }, t5: { name: "T5", pitch: 5 }, t10: { name: "T10", pitch: 10 },
  mxl: { name: "MXL", pitch: 2.032 }, xl: { name: "XL", pitch: 5.08 },
};

/** Roller chains ISO 606: pitch (drives.py, CHAINS). */
export const CHAINS: Record<string, number> = {
  "05b": 8, "06b": 9.525, "08a": 12.7, "08b": 12.7, "10a": 15.875, "10b": 15.875, "12a": 19.05, "12b": 19.05,
  "16a": 25.4, "16b": 25.4, "20a": 31.75, "20b": 31.75, "24a": 38.1, "24b": 38.1,
};

/** Modules of DIN 5480. */
export const SPLINE_MODULES = [0.5, 0.6, 0.75, 0.8, 1, 1.25, 1.5, 1.75, 2, 2.5, 3, 4, 5, 6, 8, 10];

const round = (v: number, step = 0.5) => Math.max(step, Math.round(v / step) * step);

/** Profile shifts and root fillet with which the tips stay clear of the root fillets in a ring gear. */
const CLEAR: Partial<Record<Kind, [x1: number, x2: number, fillet: number]>> = { internal: [0.5, 0.5, 0.25], planetary: [0, 0.3, 0.38] };
const PLAIN: [number, number, number] = [0, 0, 0.38];

/** A wheel of at least `least` teeth whose bore leaves enough material below the grooves. */
function wheel(g: GearSpec, pitch: number, least: number): GearSpec {
  const teeth = Math.max(g.teeth, least);
  const root = (teeth * pitch) / Math.PI - pitch; // roughly
  return { ...g, teeth, bore: g.bore > root * 0.7 ? round(root * 0.5) : g.bore };
}

/** Another kind of set. Numbers that make no gear there (a worm with 20 starts) get usual ones. */
export function switchKind(p: Project, kind: Kind): Partial<Project> {
  let { gear1, gear2, fillet, spline_diameter } = p;
  const m = p.module;
  if (p.kind === "worm") { // its numbers fit nothing else
    gear1 = { ...gear1, teeth: 20, width: round(10 * m), bore_type: "round", bore: round(6 * m) };
    gear2 = { ...gear2, width: round(10 * m), shift: 0, material: gear2.material === "cusn12" ? "c45" : gear2.material };
  }
  if (p.kind === "spline" && gear1.bore_type === "none") gear1 = { ...gear1, bore_type: "round" };
  // only what the user has not touched
  if ([gear1.shift, gear2.shift, fillet].join() === (CLEAR[p.kind] ?? PLAIN).join()) {
    const [x1, x2, rho] = CLEAR[kind] ?? PLAIN;
    [gear1, gear2, fillet] = [{ ...gear1, shift: x1 }, { ...gear2, shift: x2 }, rho];
  }
  if (kind === "worm") {
    gear1 = { ...gear1, teeth: 1, shift: 0, width: round(20 * m), bore_type: "none", hub_diameter: 0, hub_length: 0, holes: 0, chamfer: 0 };
    gear2 = { ...gear2, teeth: Math.max(gear2.teeth, 28), shift: 0, width: round(8 * m) };
    if (gear2.material === "c45") gear2 = { ...gear2, material: "cusn12" };
  }
  if (kind === "internal" && gear2.teeth < gear1.teeth + 12) gear2 = { ...gear2, teeth: gear1.teeth + 20 };
  if (kind === "bevel") {
    const cone = (m * Math.hypot(gear1.teeth, gear2.teeth)) / 2;
    gear1 = { ...gear1, shift: 0, width: Math.min(gear1.width, Math.max(Math.floor((cone / 3) * 2) / 2, 0.1)) };
  }
  if (kind === "belt" || kind === "chain") {
    const [pitch, least] = kind === "belt" ? [BELTS[p.belt].pitch, 12] : [CHAINS[p.chain], 9];
    [gear1, gear2] = [wheel(gear1, pitch, least), wheel(gear2, pitch, least)];
    // the belt must not run off: flanges on one of the pulleys
    if (kind === "belt" && gear1.flange === "none" && gear2.flange === "none") gear1 = { ...gear1, flange: "both" };
  }
  if (kind === "spline") {
    gear1 = { ...gear1, bore_type: "none", hub_diameter: 0, hub_length: 0, holes: 0 };
    if (spline_diameter / m < 10 || spline_diameter / m > 200) spline_diameter = round(30 * m, 1);
  }
  return { kind, gear1, gear2, fillet, spline_diameter, center_mode: "auto", loop: 0, wished: 0 };
}

// --- trains -----------------------------------------------------------------------------------------

/** One more gear, in mesh with gear `to`. */
export function addGear(p: Project, to: number): TrainGear[] {
  const from = p.train[to - 1];
  // on the other side of the gear that `to` meshes with
  const used = p.train.filter((g, i) => g.link === "mesh" && (g.to === to || i === to - 1)).map((g) => g.angle);
  const angle = used.includes(0) ? (used.includes(90) ? -90 : 90) : 0;
  return [...p.train, { ...from, name: "", shape: "external", link: "mesh", to, angle, x: 0, y: 0, z: 0, teeth: from.shape === "internal" ? Math.max(12, Math.round(from.teeth / 3)) : from.teeth }];
}

/** Without gear n; gears that were linked to it stay where they are. */
export function removeGear(p: Project, n: number, design: Design | null): TrainGear[] {
  const free = (g: TrainGear, i: number): TrainGear => {
    const at = design?.placed[i];
    const mm = (v: number) => Number(v.toFixed(4));
    return at && design.placed.length === p.train.length
      ? { ...g, link: "free", x: mm(at.at[0]), y: mm(at.at[1]), z: mm(at.at[2]), angle: mm((((at.phase * 180) / Math.PI) % 360)) }
      : { ...g, link: "free" };
  };
  return p.train
    .map((g, i) => (i !== n - 1 && ((g.link !== "free" && g.to === n) || (n === 1 && i === 1)) ? free(g, i) : g))
    .filter((_, i) => i !== n - 1)
    .map((g) => ({ ...g, to: Math.max(1, g.to > n ? g.to - 1 : g.to) }));
}
