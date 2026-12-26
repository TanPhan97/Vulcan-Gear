/** Triangles and edge lines of a gear from its section (design.py): walls along the helix, end faces, hub. */
import { ShapeUtils, Vector2 } from "three";
import type { GearData, LoopData } from "./types";

export interface Solid {
  positions: Float32Array;
  normals: Float32Array;
  lines: Float32Array;
}

type P2 = [number, number];
type P3 = [number, number, number];
/** Corners sharper than this get an edge line and no smooth shading. */
const CREASE = Math.cos((25 * Math.PI) / 180);
/** Largest turn of a helical tooth between two slices; a worm has many turns. */
const SLICE = (3 * Math.PI) / 180, WORM_SLICE = (9 * Math.PI) / 180;

const pairs = (a: number[]): P2[] => Array.from({ length: a.length / 2 }, (_, i) => [a[2 * i], a[2 * i + 1]]);
const triples = (a: number[]): P3[] => Array.from({ length: a.length / 3 }, (_, i) => [a[3 * i], a[3 * i + 1], a[3 * i + 2]]);

function circle(r: number, n = 180): P2[] {
  return Array.from({ length: n }, (_, i) => [r * Math.cos((2 * Math.PI * i) / n), r * Math.sin((2 * Math.PI * i) / n)]);
}

/** Math.hypot takes many times as long. */
const length = (x: number, y: number) => Math.sqrt(x * x + y * y);
const sub = (a: P3, b: P3): P3 => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const cross = (a: P3, b: P3): P3 => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const unit = (a: P3): P3 => {
  const l = Math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2]) || 1;
  return [a[0] / l, a[1] / l, a[2] / l];
};

/** Does the loop go around the axis? A bore does, a lightening hole does not. */
function aroundAxis(loop: P2[]): boolean {
  let inside = false;
  loop.forEach(([x1, y1], i) => {
    const [x0, y0] = loop[(i + loop.length - 1) % loop.length];
    if (y0 > 0 !== y1 > 0 && 0 < ((x0 - x1) * -y1) / (y0 - y1) + x1) inside = !inside;
  });
  return inside;
}

/** Numbers in a buffer that doubles when it is full: much faster than an array for a million of them. */
class Floats {
  private data = new Float32Array(3 << 12);
  length = 0;
  add(x: number, y: number, z: number): void {
    if (this.length + 3 > this.data.length) {
      const more = new Float32Array(this.data.length * 2);
      more.set(this.data);
      this.data = more;
    }
    this.data[this.length++] = x;
    this.data[this.length++] = y;
    this.data[this.length++] = z;
  }
  get done(): Float32Array {
    return this.data.slice(0, this.length);
  }
}

class Builder {
  readonly pos = new Floats();
  readonly nor = new Floats();
  readonly lin = new Floats();

  corner(p: P3, n: P3): void {
    this.pos.add(p[0], p[1], p[2]);
    this.nor.add(n[0], n[1], n[2]);
  }
  line(a: P3, b: P3): void {
    this.lin.add(a[0], a[1], a[2]);
    this.lin.add(b[0], b[1], b[2]);
  }
  /** Flat, counter-clockwise from outside. */
  flat(a: P3, b: P3, c: P3): void {
    const n = unit(cross(sub(b, a), sub(c, a)));
    for (const p of [a, b, c]) this.corner(p, n);
  }
  /** Fills the outline (seen from above) at the heights of its corners. */
  face(outer: P3[], holes: P3[][], up: boolean, normal: (p: P3) => P3 = () => [0, 0, up ? 1 : -1]): void {
    const all = [outer, ...holes].flat();
    const v = (l: P3[]) => l.map((p) => new Vector2(p[0], p[1]));
    for (const f of ShapeUtils.triangulateShape(v(outer), holes.map(v))) {
      const [a, b, c] = f.map((i) => all[i]);
      const ccw = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) > 0;
      for (const p of ccw === up ? [a, b, c] : [a, c, b]) this.corner(p, normal(p));
    }
  }
  /** Straight wall between two heights. `inside`: around a hole. */
  prism(loop: P2[], z0: number, z1: number, inside: boolean): void {
    const n = loop.length, side = inside ? -1 : 1;
    const faces = sideNormals(loop, side);
    const sharp = corners(faces);
    for (let i = 0; i < n; i++) {
      const j = (i + 1) % n, [p, q] = [loop[i], loop[j]];
      const [np, nq] = [smooth(faces, sharp, i, i), smooth(faces, sharp, j, i)];
      const quad: [P2, P2, number][] = inside
        ? [[p, np, z0], [p, np, z1], [q, nq, z1], [p, np, z0], [q, nq, z1], [q, nq, z0]]
        : [[p, np, z0], [q, nq, z0], [q, nq, z1], [p, np, z0], [q, nq, z1], [p, np, z1]];
      for (const [v, m, z] of quad) this.corner([v[0], v[1], z], [m[0], m[1], 0]);
      if (sharp[i]) this.line([p[0], p[1], z0], [p[0], p[1], z1]);
      for (const z of [z0, z1]) this.line([p[0], p[1], z], [q[0], q[1], z]);
    }
  }
  /** The surface of another one, without its lines. */
  take(o: Builder): void {
    const [p, n] = [o.pos.done, o.nor.done];
    for (let i = 0; i < p.length; i += 3) this.corner([p[i], p[i + 1], p[i + 2]], [n[i], n[i + 1], n[i + 2]]);
  }
  solid(): Solid {
    return { positions: this.pos.done, normals: this.nor.done, lines: this.lin.done };
  }
}

/** Of the side from corner i to the next one. */
function sideNormals(loop: P2[], side: number): P2[] {
  return loop.map((p, i) => {
    const q = loop[(i + 1) % loop.length];
    const l = length(q[0] - p[0], q[1] - p[1]) || 1;
    return [(side * (q[1] - p[1])) / l, (side * (p[0] - q[0])) / l];
  });
}
const corners = (faces: P2[]) => faces.map((b, i) => {
  const a = faces[(i + faces.length - 1) % faces.length];
  return a[0] * b[0] + a[1] * b[1] < CREASE;
});
/** Normal at corner i for the side `f` next to it. */
function smooth(faces: P2[], sharp: boolean[], i: number, f: number): P2 {
  if (sharp[i]) return faces[f];
  const a = faces[(i + faces.length - 1) % faces.length], b = faces[i];
  const l = length(a[0] + b[0], a[1] + b[1]) || 1;
  return [(a[0] + b[0]) / l, (a[1] + b[1]) / l];
}

/** Triangles of one gear, at most: a thin worm as long as a table would have millions. */
export const LIMIT = 600_000;

/** Slices of the teeth over their width, for `limit` triangles. */
function slices(g: GearData, corners: number, limit: number): number[] {
  const w = g.width, c = g.chamfer, k = g.twist, step = g.worm ? WORM_SLICE : SLICE;
  const deep = g.relief?.map(([z]) => z) ?? [c];
  const stops = [...new Set([0, ...deep, ...(g.herringbone ? [w / 2] : []), ...deep.map((z) => w - z).reverse(), w])];
  const turn = g.shape === "rack" ? 0 : Math.abs(k);
  const coarser = Math.max(1, (turn * w) / step / Math.max(1, limit / (2 * corners)));
  const zs = [0];
  for (let i = 1; i < stops.length; i++) {
    const [a, b] = [stops[i - 1], stops[i]];
    const n = Math.max(1, Math.ceil((turn * (b - a)) / (step * coarser)));
    for (let j = 1; j <= n; j++) zs.push(a + ((b - a) * j) / n);
  }
  return zs;
}

/** Pieces of a spiral tooth along its length. */
const turns = (b: NonNullable<GearData["bevel"]>) => Math.max(1, Math.ceil(Math.abs(b.spiral * Math.log(b.k)) / SLICE));

/** About how many triangles buildSolid makes. */
export function triangles(g: GearData, limit = LIMIT): number {
  if (g.bevel) return g.bevel.back.length * 4 * turns(g.bevel);
  if (g.stack) return g.stack.loops[0].length * g.teeth * g.stack.z.length;
  const teeth = g.shape === "internal" ? g.holes[0] : g.outer;
  return teeth.length * slices(g, teeth.length / 2, limit).length;
}

export function buildSolid(g: GearData, limit = LIMIT): Solid {
  if (g.bevel) return bevelSolid(g, g.bevel);
  const out = new Builder();
  const rack = g.shape === "rack", ring = g.shape === "internal";
  const w = g.width, k = g.twist, relief = g.relief, c = relief ? relief[relief.length - 1][0] : g.chamfer;
  const mirrored = (z: number) => g.herringbone && z > w / 2;
  const turned = (z: number) => k * (mirrored(z) ? w - z : z);

  /** How far the rounded sides of a sprocket reach at this depth. */
  const rounded = (rows: [number, number][], z: number): number => {
    const i = Math.max(1, rows.findIndex(([d]) => d >= z - 1e-9)), [a, b] = [rows[i - 1], rows[i]];
    return a[1] + ((b[1] - a[1]) * (z - a[0])) / (b[0] - a[0]);
  };
  /** The tips are cut back by the chamfer near both faces. */
  const clamp = (p: P2, z: number): P2 => {
    const cut = c - Math.min(z, w - z);
    if (cut <= 1e-9) return p;
    const r = length(p[0], p[1]), limit = relief ? rounded(relief, c - cut) : ring ? g.tip + cut : g.tip - cut;
    return ring ? (r < limit ? [(p[0] * limit) / r, (p[1] * limit) / r] : p) : r > limit ? [(p[0] * limit) / r, (p[1] * limit) / r] : p;
  };
  const at = (p: P2, z: number): P3 => {
    if (rack) return [p[0] + turned(z), p[1], z];
    const [x, y] = clamp(p, z), a = turned(z), cos = Math.cos(a), sin = Math.sin(a);
    return [x * cos - y * sin, x * sin + y * cos, z];
  };
  /** Wall of the teeth. */
  function teeth(loop: P2[]): void {
    const zs = slices(g, loop.length, limit), last = zs.length - 1;
    const n = loop.length;
    const faces = sideNormals(loop, ring ? -1 : 1);
    const sharp = corners(faces);
    // corners that the chamfer moves
    const cut = loop.map((p) => c > 0 && clamp(p, 0) !== p);
    // every slice turns the section: once for all corners
    const turns = zs.map((z) => (rack ? [1, 0, turned(z)] : [Math.cos(turned(z)), Math.sin(turned(z)), 0]));
    let next: P3[] = zs.map((z) => at(loop[0], z)), a = next;
    const first = next;
    /** Normal of the wall at corner p in slice s; `flip`: the other half of a herringbone gear. */
    const put = (v: P3, p: P2, m: P2, s: number, flip: boolean): void => {
      const [cos, sin] = turns[s], twist = flip ? -k : k;
      const z = -twist * (rack ? m[0] : m[1] * p[0] - m[0] * p[1]), l = Math.sqrt(m[0] * m[0] + m[1] * m[1] + z * z) || 1;
      out.pos.add(v[0], v[1], v[2]);
      out.nor.add((m[0] * cos - m[1] * sin) / l, (m[0] * sin + m[1] * cos) / l, z / l);
    };
    for (let i = 0; i < n; i++) {
      const j = (i + 1) % n, [p, q] = [loop[i], loop[j]];
      const [np, nq] = [smooth(faces, sharp, i, i), smooth(faces, sharp, j, i)];
      a = next;
      next = j ? zs.map((z) => at(q, z)) : first;
      const b = next;
      for (let s = 1; s <= last; s++) {
        const mid = (zs[s - 1] + zs[s]) / 2, [pa, pb, qa, qb] = [a[s - 1], a[s], b[s - 1], b[s]];
        if ((cut[i] || cut[j]) && (mid < c || mid > w - c)) {
          if (ring) { out.flat(pa, pb, qb); out.flat(pa, qb, qa); } else { out.flat(pa, qa, qb); out.flat(pa, qb, pb); }
        } else {
          const flip = mirrored(mid);
          put(pa, p, np, s - 1, flip);
          if (ring) { put(pb, p, np, s, flip); put(qb, q, nq, s, flip); } else { put(qa, q, nq, s - 1, flip); put(qb, q, nq, s, flip); }
          put(pa, p, np, s - 1, flip);
          put(qb, q, nq, s, flip);
          if (ring) put(qa, q, nq, s - 1, flip);
          else put(pb, p, np, s, flip);
        }
        if (sharp[i]) out.line(pa, pb);
      }
      const levels = cut[i] && cut[j] ? [0, c, w - c, w] : [0, w];
      if (g.herringbone) levels.push(w / 2);
      for (const z of levels) out.line(at(p, z), at(q, z));
    }
  }

  const section = (l: P2[], z: number): P3[] => l.map((p) => at(p, z));
  const level = (l: P2[], z: number): P3[] => l.map((p) => [p[0], p[1], z]);
  const outer = pairs(g.outer), holes = g.holes.map(pairs);
  if (ring) {
    out.prism(outer, 0, w, false);
    for (const h of holes) teeth(h);
    for (const z of [0, w]) out.face(level(outer, z), holes.map((h) => section(h, z)), z > 0);
    return out.solid();
  }
  if (g.stack) { // the outline is another one in every plane
    const { z, loops } = stackWalls(out, g.stack, g.teeth);
    for (const i of [0, z.length - 1]) out.face(level(loops[i], z[i]), holes.map((h) => level(h, z[i])), i > 0);
  } else teeth(outer);
  const deep = w + (g.hub?.length ?? 0);
  const bore = holes.filter(aroundAxis);
  for (const h of holes) out.prism(h, 0, bore.includes(h) ? deep : w, true);
  if (!g.stack) for (const z of [0, w]) out.face(section(outer, z), holes.map((h) => level(h, z)), z > 0);
  for (const [x, y, r, z0, z1, through] of g.discs ?? []) { // each one is closed: they only touch the body
    const round: P2[] = circle(r).map((p) => [p[0] + x, p[1] + y]);
    const inside = through === 2 ? holes : through ? bore : [];
    out.prism(round, z0, z1, false);
    for (const h of inside) out.prism(h, z0, z1, true);
    for (const z of [z0, z1]) out.face(level(round, z), inside.map((h) => level(h, z)), z === z1);
  }
  if (g.hub) {
    const c = circle(g.hub.d / 2);
    out.prism(c, w, deep, false);
    out.face(level(c, deep), bore.map((h) => level(h, deep)), true);
    out.face(level(c, w), bore.map((h) => level(h, w)), false); // inside the material: closes the hub
  }
  return out.solid();
}

/** Teeth from outlines that differ from plane to plane. Returns the whole outlines. */
function stackWalls(out: Builder, stack: NonNullable<GearData["stack"]>, teeth: number): { z: number[]; loops: P2[][] } {
  const { z } = stack;
  const loops = stack.loops.map((flat) => {
    const one = pairs(flat);
    return Array.from({ length: teeth }, (_, i) => {
      const a = (2 * Math.PI * i) / teeth, cos = Math.cos(a), sin = Math.sin(a);
      return one.map(([x, y]): P2 => [x * cos - y * sin, x * sin + y * cos]);
    }).flat();
  });
  const n = loops[0].length, last = z.length - 1;
  const at = (s: number, i: number): P3 => [loops[s][i][0], loops[s][i][1], z[s]];
  /** Direction along the tooth. */
  const up = loops.map((_, s) => Array.from({ length: n }, (_, i) => sub(at(Math.min(s + 1, last), i), at(Math.max(s - 1, 0), i))));
  const dot = (x: P3, y: P3) => x[0] * y[0] + x[1] * y[1] + x[2] * y[2];
  /** Normals of the walls before and after corner i. */
  const normals = loops.map((_, s) => Array.from({ length: n }, (_, i): [P3, P3, boolean] => {
    const p = at(s, i);
    const a = unit(cross(sub(p, at(s, (i + n - 1) % n)), up[s][i])), b = unit(cross(sub(at(s, (i + 1) % n), p), up[s][i]));
    if (dot(a, b) < CREASE) return [a, b, true];
    const m = unit([a[0] + b[0], a[1] + b[1], a[2] + b[2]]);
    return [m, m, false];
  }));
  for (let i = 0; i < n; i++) {
    const j = (i + 1) % n;
    for (let s = 1; s <= last; s++) {
      const [pa, qa, qb, pb] = [at(s - 1, i), at(s - 1, j), at(s, j), at(s, i)];
      const [na, ma, mb, nb] = [normals[s - 1][i][1], normals[s - 1][j][0], normals[s][j][0], normals[s][i][1]];
      for (const [p, m] of [[pa, na], [qa, ma], [qb, mb], [pa, na], [qb, mb], [pb, nb]] as const) out.corner(p, m);
      if (normals[s][i][2] && normals[s - 1][i][2]) out.line(pa, pb);
    }
    for (const s of [0, last]) out.line(at(s, i), at(s, j));
  }
  return { z, loops };
}

/** Lines from the outline on the back cone to the smaller one on the front cone: straight, or spirals. */
function bevelSolid(g: GearData, b: NonNullable<GearData["bevel"]>): Solid {
  const out = new Builder();
  const back = triples(b.back), front = triples(b.front);
  const n = back.length;
  // the wall is the same everywhere but for its size and its turn
  const along = ([x, y, z]: P3): P3 => [-x + b.spiral * y, -y - b.spiral * x, b.height - z];
  const pieces = turns(b);
  const rings = Array.from({ length: pieces + 1 }, (_, s) => {
    if (!s) return { points: back, cos: 1, sin: 0 };
    const t = 1 + ((b.k - 1) * s) / pieces, a = b.spiral * Math.log(t), cos = Math.cos(a), sin = Math.sin(a);
    return { cos, sin, points: s === pieces ? front : back.map(([x, y, z]): P3 => [t * (x * cos - y * sin), t * (x * sin + y * cos), b.height + t * (z - b.height)]) };
  });
  const faces = back.map((p, i) => unit(cross(sub(back[(i + 1) % n], p), along(p))));
  const dot = (x: P3, y: P3) => x[0] * y[0] + x[1] * y[1] + x[2] * y[2];
  const sharp = faces.map((f, i) => dot(faces[(i + n - 1) % n], f) < CREASE);
  const corner = (i: number, f: number): P3 => {
    if (sharp[i]) return faces[f];
    const a = faces[(i + n - 1) % n], c = faces[i];
    return unit([a[0] + c[0], a[1] + c[1], a[2] + c[2]]);
  };
  for (let i = 0; i < n; i++) {
    const j = (i + 1) % n;
    const [ni, nj] = [corner(i, i), corner(j, i)];
    for (let s = 1; s <= pieces; s++) {
      const [a, c] = [rings[s - 1], rings[s]];
      const turned = (r: typeof a, [x, y, z]: P3): P3 => [x * r.cos - y * r.sin, x * r.sin + y * r.cos, z];
      const [ai, aj, ci, cj] = [turned(a, ni), turned(a, nj), turned(c, ni), turned(c, nj)];
      for (const [p, m] of [[a.points[i], ai], [a.points[j], aj], [c.points[j], cj], [a.points[i], ai], [c.points[j], cj], [c.points[i], ci]] as const) out.corner(p, m);
      if (sharp[i]) out.line(a.points[i], c.points[i]);
    }
    out.line(back[i], back[j]);
    out.line(front[i], front[j]);
  }
  // the circles where the flat faces start get a corner opposite to each one of the outline: the lines
  // between them lie on the cones. An undercut goes back a little, the circle does not
  const angles: number[] = [];
  for (const [x, y] of back) {
    let t = Math.atan2(y, x);
    const before = angles.at(-1);
    if (before !== undefined) t = Math.max(before, t + 2 * Math.PI * Math.round((before - t) / (2 * Math.PI)));
    angles.push(Math.min(t, (angles[0] ?? t) + 2 * Math.PI));
  }
  const ring = ([r, z]: [number, number], by = 0): P3[] => angles.map((t) => [r * Math.cos(t + by), r * Math.sin(t + by), z]);
  // the slope of the cones, from the circle where the flat face starts to a corner of the outline
  const [r0, z0] = b.inner_back, r1 = length(back[0][0], back[0][1]);
  const slope = Math.atan2(back[0][2] - z0, r1 - r0), cos = Math.cos(slope), sin = Math.sin(slope);
  const cone = (up: number) => (p: P3): P3 => {
    const r = length(p[0], p[1]) || 1;
    return [(-up * sin * p[0]) / r, (-up * sin * p[1]) / r, up * cos];
  };
  const [low, high] = [ring(b.inner_back), ring(b.inner_front, b.spiral * Math.log(b.k))];
  for (const [outline, inner, up] of [[back, low, false], [front, high, true]] as const) {
    const normal = cone(up ? 1 : -1);
    for (let i = 0; i < n; i++) {
      const j = (i + 1) % n;
      const [p, q, r, s] = [outline[i], outline[j], inner[j], inner[i]];
      for (const v of up ? [p, q, r, p, r, s] : [p, r, q, p, s, r]) out.corner(v, normal(v));
    }
  }
  const holes = g.holes.map(pairs);
  const level = (l: P2[], z: number): P3[] => l.map((p) => [p[0], p[1], z]);
  const [bottom, top] = [z0, b.inner_front[1]];
  out.face(low, holes.map((h) => level(h, bottom)), false);
  out.face(high, holes.map((h) => level(h, top)), true);
  for (const c of [low, high]) c.forEach((p, i) => out.line(p, c[(i + 1) % n]));
  const end = bottom - (g.hub?.length ?? 0);
  for (const h of holes) out.prism(h, end, top, true);
  if (g.hub) {
    const c = circle(g.hub.d / 2);
    out.prism(c, end, bottom, false);
    out.face(level(c, end), holes.map((h) => level(h, end)), false);
    out.face(level(c, bottom), holes.map((h) => level(h, bottom)), true);
  }
  return out.solid();
}

/** The key as a part of its own. */
export function buildKey(k: NonNullable<GearData["key"]>): Solid {
  const out = new Builder();
  const x = k.width / 2, [z0, z1] = [k.z, k.z + k.length];
  const box: P2[] = [[-x, k.y0], [x, k.y0], [x, k.y1], [-x, k.y1]];
  out.prism(box, z0, z1, false);
  for (const z of [z0, z1]) out.face(box.map((p) => [p[0], p[1], z]), [], z === z1);
  return out.solid();
}

/** One piece of a chain along X, its middle at the origin: rollers and inner plates, or outer plates and pins.
 * `n`: corners of a full circle (loops.py, link and chain_heights). */
export function chainLink(c: NonNullable<LoopData["chain"]>, pitch: number, outside: boolean, n = 72): Solid {
  const out = new Builder();
  const r = c.plate / 2, a = Math.PI - Math.asin(c.waist), x = pitch / 2, steps = Math.max(6, Math.round((n * a) / Math.PI));
  const end = Array.from({ length: steps + 1 }, (_, i) => -a + (2 * a * i) / steps);
  const plate: P2[] = [...end.map((t): P2 => [x + r * Math.cos(t), r * Math.sin(t)]), ...end.map((t): P2 => [-x - r * Math.cos(t), -r * Math.sin(t)])];
  const solid = (loop: P2[], z0: number, z1: number, lines: boolean) => {
    const made = lines ? out : new Builder();
    made.prism(loop, z0, z1, false);
    for (const z of [z0, z1]) made.face(loop.map((p): P3 => [p[0], p[1], z]), [], z === z1);
    if (!lines) out.take(made);
  };
  const round = (at: number, radius: number): P2[] => circle(radius, n).map((p) => [p[0] + at, p[1]]);
  const [roller, inner, low, high, pin] = c.heights;
  for (const [z0, z1] of outside ? [[low, high], [-high, -low]] : [[roller, inner], [-inner, -roller]]) solid(plate, z0, z1, true);
  for (const at of [x, -x]) {
    if (outside) solid(round(at, c.pin / 2), -pin, pin, true);
    else solid(round(at, c.roller / 2), -roller, roller, false);
  }
  return out.solid();
}

/** Volume inside the triangles (they have to be closed and face outwards). */
export function volume({ positions: p }: Solid): number {
  let v = 0;
  for (let i = 0; i < p.length; i += 9) {
    v += p[i] * (p[i + 4] * p[i + 8] - p[i + 5] * p[i + 7]) - p[i + 1] * (p[i + 3] * p[i + 8] - p[i + 5] * p[i + 6])
      + p[i + 2] * (p[i + 3] * p[i + 7] - p[i + 4] * p[i + 6]);
  }
  return v / 6;
}
