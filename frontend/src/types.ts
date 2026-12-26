export type Kind = "single" | "external" | "internal" | "rack" | "planetary" | "train" | "worm" | "bevel" | "belt" | "chain" | "spline";
export type BoreType = "none" | "round" | "keyway" | "dcut";
export type Hand = "right" | "left";

export interface GearSpec {
  teeth: number;
  shift: number;
  width: number;
  bore_type: BoreType;
  bore: number;
  key_width: number;
  key_depth: number;
  key: boolean;
  key_length: number;
  flat: number;
  hub_diameter: number;
  hub_length: number;
  rim: number;
  chamfer: number;
  holes: number;
  hole_diameter: number;
  hole_circle: number;
  material: string;
  sigma_h: number;
  sigma_f: number;
  modulus: number;
  /** pulleys */
  flange: "none" | "front" | "back" | "both";
  flange_width: number;
  flange_diameter: number;
  /** "#rrggbb", or "" for the usual one */
  color: string;
}

export interface TrainGear extends GearSpec {
  name: string;
  shape: "external" | "internal";
  /** in mesh with gear `to`, on its shaft, or anywhere */
  link: "mesh" | "shaft" | "free";
  to: number;
  angle: number;
  x: number;
  y: number;
  z: number;
  module: number;
  helix_angle: number | null;
  hand: Hand;
}

/** One level of a load spectrum: % of torque and speed, and its part of the time. */
export interface LoadStep {
  torque: number;
  speed: number;
  share: number;
}

export interface Load {
  on: boolean;
  torque: number;
  speed: number;
  hours: number;
  ka: number;
  kb: number;
  crowned: boolean;
  spectrum: LoadStep[];
  safety_h: number;
  safety_f: number;
  friction: number;
}

/** The SOLIDWORKS files that were built from the project. */
export interface Links {
  folder: string;
  parts: Record<string, string>;
  assembly: string;
}

/** model.py, Project. mm and degrees. */
export interface Project {
  id: string;
  name: string;
  kind: Kind;
  module: number;
  pitch_unit: "module" | "dp";
  pressure_angle: number;
  helix_angle: number;
  hand: Hand;
  herringbone: boolean;
  addendum: number;
  dedendum: number;
  fillet: number;
  backlash: number;
  tip_shortening: boolean;
  center_mode: "auto" | "fixed";
  center: number;
  gear1: GearSpec;
  gear2: GearSpec;
  gear3: GearSpec;
  /** the carrier of a planetary set */
  gear4: GearSpec;
  carrier: boolean;
  planets: number;
  ring_teeth: number;
  fixed: "ring" | "sun" | "carrier";
  train: TrainGear[];
  worm_diameter: number;
  throated: boolean;
  belt: string;
  chain: string;
  /** teeth of the belt, links of the chain; 0: from the wished centre distance */
  loop: number;
  wished: number;
  belt_width: number;
  spline_diameter: number;
  spline_teeth: number;
  quality: number;
  thick_upper: number;
  thick_lower: number;
  pin: number;
  load: Load;
  links: Links;
}

/** A text of the server: a template for t() and what fills it. */
export interface Message {
  text: string;
  vars: Record<string, string | number>;
}

export interface Issue extends Message {
  level: "error" | "warn";
  /** part, or 0 for all */
  gear: number;
}

type Values = Record<string, number>;

/** One part; it may sit in several places (planets). */
export interface GearData {
  index: number;
  shape: "external" | "internal" | "rack" | "bevel" | "pulley" | "sprocket" | "carrier";
  teeth: number;
  /** x, y, x, y... counter-clockwise */
  outer: number[];
  holes: number[][];
  width: number;
  /** rad per mm along the axis; rack: mm per mm */
  twist: number;
  herringbone: boolean;
  chamfer: number;
  /** tip radius */
  tip: number;
  worm: boolean;
  hub: { d: number; length: number } | null;
  hand: "" | Hand;
  color: string;
  circles: { d?: number; da?: number; df?: number; db?: number };
  /** what stands behind the fields that are 0 */
  auto: Values;
  values: Values;
  /** outlines at the large and the small end: x, y, z...; [radius, z] where the flat faces start.
   * `spiral`: turn per ln t from the large end (t = 1) to the small one (t = k), apex at z = height */
  bevel?: { back: number[]; front: number[]; inner_back: [number, number]; inner_front: [number, number]; spiral: number; k: number; height: number };
  /** teeth that change along the axis: one pitch in every plane z */
  stack?: { z: number[]; loops: number[][] };
  /** round pieces: x, y, radius, z0, z1, and what goes through (1 bore, 2 also the lightening holes) */
  discs?: [number, number, number, number, number, 0 | 1 | 2][];
  /** rounded sides of the teeth: depth from the face, largest radius there */
  relief?: [number, number][];
  key?: { width: number; y0: number; y1: number; z: number; length: number };
}

/** Where a part sits, and how it moves per radian of the input. */
export type MeasuredKey = "span" | "over_pins" | "da" | "bore";

/** measured.py; lengths in mm. Without a measurement only the first three. */
export interface MeasuredResult {
  nominal: Partial<Record<MeasuredKey, number>>;
  limits: Partial<Record<MeasuredKey, [number, number]>>;
  deviation: Partial<Record<MeasuredKey, number>>;
  /** Too much material on every surface. */
  offset?: number;
  scale?: number;
  /** Offset and scale could be told apart. */
  separated?: boolean;
  misfit?: number;
  jt?: number;
  jt_one?: number;
  jt_both?: number;
}

export interface Placed {
  part: number;
  at: [number, number, number];
  phase: number;
  spin: number;
  orbit: number;
  slide: number;
  /** x, y and z axis of the part before `phase` */
  frame: number[];
}

/** `a` and `b` are places. */
export interface MeshData {
  a: number;
  b: number;
  kind: "external" | "internal" | "rack" | "worm" | "bevel" | "belt" | "chain" | "spline";
  values: Values;
}

/** Belt or chain around wheel 1 at the origin and wheel 2 at (a, 0); drives.py, Band. */
export interface LoopData {
  kind: "belt" | "chain";
  count: number;
  pitch: number;
  /** place of the first tooth or roller on the pitch line */
  start: number;
  width: number;
  z: number;
  r1: number;
  r2: number;
  rho1: number;
  rho2: number;
  a: number;
  /** SOLIDWORKS can make it of single teeth or links */
  moves: boolean;
  /** `outer`: from the pitch line to the back; `tooth`: outline of one tooth, x along the belt, y = height */
  belt?: { pld: number; outer: number; tooth: number[] };
  /** `heights`: half of the rollers, over the inner plates, inside and outside of the outer plates, the pins */
  chain?: { roller: number; pin: number; plate: number; waist: number; heights: [number, number, number, number, number] };
}

export interface Strength {
  parts: [number, number];
  kind: string;
  values: Values;
  ok: boolean | null;
  failed: boolean;
  /** The rim behind the teeth is thinner than the method covers. */
  thin: boolean;
  /** Levels of the load spectrum with their stresses. */
  steps: Values[];
}

export interface Design {
  kind: Kind;
  gears: GearData[];
  placed: Placed[];
  meshes: MeshData[];
  summary: Values;
  loop: LoopData | null;
  strength: Strength[];
  issues: Issue[];
}

export interface Material {
  key: string;
  name: { en: string; vi: string };
  plastic: boolean;
  sh: number;
  sf: number;
  e: number;
  estimate: boolean;
}

export type DrawingView = "front" | "back" | "left" | "right" | "top" | "bottom" | "section";

export interface DrawingOptions {
  views: DrawingView[];
  /** part, or 0 for the whole set */
  gear: number;
  teeth: "true" | "simple";
  angle: "first" | "third";
  dims: boolean;
  table: boolean;
  hidden: boolean;
  centers: boolean;
}

export type FileKind = "dxf" | "dwg" | "xlsx" | "pdf" | "docx" | "png" | "stl" | "mp4" | "gif";

export interface SwStatus {
  installed: number[];
  supported: boolean;
  running: boolean;
  version: string;
  busy: boolean;
}

export interface BuildResult {
  parts: { title: string; path: string; volume: number; deviation: number; key: string }[];
  assembly: string;
  warnings: string[];
  links: Links;
}

export interface BuildJob {
  running: boolean;
  step: Message | null;
  error: Message | null;
  result: BuildResult | null;
}

/** One chapter of the handbook. */
export interface Chapter {
  key: string;
  title: string;
  example: boolean; // has a project to open
  kinds: Kind[]; // of a project, that it is about
}
