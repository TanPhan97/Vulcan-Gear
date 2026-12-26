/** Where every gear is when the input has turned (design.py, Placed). */
import { Matrix4, Vector3 } from "three";
import type { Design, Kind, Placed } from "./types";

const axis = (p: Placed, i: number) => new Vector3(p.frame[3 * i], p.frame[3 * i + 1], p.frame[3 * i + 2]);

/** Way of one gear when the set is pulled apart, for explode = 1. */
export function apart(d: Design, kind: Kind, place: number): Vector3 {
  const p = d.placed[place], n = d.gears.length;
  const width = Math.max(...d.gears.map((g) => g.width)) * 1.6;
  if (n < 2) return new Vector3();
  if (kind === "worm") return new Vector3(place ? 0 : d.gears[0].tip * 4, 0, 0);
  if (kind === "bevel") return axis(p, 2).multiplyScalar(-width * 2); // the apex is on their +z side
  if (kind === "belt" || kind === "chain") return new Vector3(0, 0, width); // out of the loop, which stays
  if (kind === "rack") return new Vector3(0, p.slide ? -d.gears[0].tip : 0, 0);
  return new Vector3(0, 0, ((n + 1) / 2 - p.part) * width);
}

export function poseOf(p: Placed, angle: number, offset: Vector3): Matrix4 {
  const at = new Vector3(...p.at).add(offset);
  if (p.orbit) at.applyAxisAngle(new Vector3(0, 0, 1), p.orbit * angle);
  at.x += p.slide * angle;
  return new Matrix4().makeBasis(axis(p, 0), axis(p, 1), axis(p, 2))
    .multiply(new Matrix4().makeRotationZ(p.phase + p.spin * angle))
    .premultiply(new Matrix4().makeTranslation(at));
}

/** Turns of the input after which every gear stands as at the start; null: not within `most` turns. */
export function cycle(placed: Placed[], most = 200): number | null {
  const whole = (v: number) => Math.abs(v - Math.round(v)) < 1e-6;
  for (let n = 1; n <= most; n++) if (placed.every((p) => whole(p.spin * n) && whole(p.orbit * n))) return n;
  return null;
}

/** What the mouse has to do to move this gear: turn about an axis, or push along a direction.
 * `rate`: radians (or mm) of this movement per radian of the input. Null: it stands still. */
export type Drive = { center: Vector3; axis: Vector3; rate: number } | { along: Vector3; rate: number };

export function driveOf(p: Placed, angle: number): Drive | null {
  if (p.slide) return { along: new Vector3(1, 0, 0), rate: p.slide };
  if (p.orbit) return { center: new Vector3(), axis: new Vector3(0, 0, 1), rate: p.orbit };
  if (!p.spin) return null;
  return { center: new Vector3().setFromMatrixPosition(poseOf(p, angle, new Vector3())), axis: axis(p, 2), rate: p.spin };
}

/** Point of the edges near `p` (all in the frame of the gear): a corner first, then the nearest place on an edge. */
export function snap(lines: ArrayLike<number>, p: Vector3, reach: number): { point: Vector3; what: "corner" | "edge" | "face" } {
  const corner = new Vector3(), edge = new Vector3(), a = new Vector3(), b = new Vector3(), q = new Vector3();
  let best = reach * reach, near = reach * reach, hasCorner = false, hasEdge = false;
  for (let i = 0; i < lines.length; i += 6) {
    a.set(lines[i], lines[i + 1], lines[i + 2]);
    b.set(lines[i + 3], lines[i + 4], lines[i + 5]);
    for (const v of [a, b]) {
      const d = v.distanceToSquared(p);
      if (d < best) { best = d; corner.copy(v); hasCorner = true; }
    }
    b.sub(a);
    const t = Math.min(1, Math.max(0, q.copy(p).sub(a).dot(b) / (b.lengthSq() || 1)));
    q.copy(a).addScaledVector(b, t);
    const d = q.distanceToSquared(p);
    if (d < near) { near = d; edge.copy(q); hasEdge = true; }
  }
  return hasCorner ? { point: corner, what: "corner" } : hasEdge ? { point: edge, what: "edge" } : { point: p.clone(), what: "face" };
}
