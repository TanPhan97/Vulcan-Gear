import { Vector3 } from "three";
import { viewToward } from "./camera";

export const BAND = 0.3;

export function rayBox(origin: Vector3, dir: Vector3): Vector3 | null {
  let t0 = -Infinity;
  let t1 = Infinity;
  for (const k of ["x", "y", "z"] as const) {
    const o = origin[k];
    const d = dir[k];
    if (Math.abs(d) < 1e-12) {
      if (o < -1 || o > 1) return null;
      continue;
    }
    let a = (-1 - o) / d;
    let b = (1 - o) / d;
    if (a > b) [a, b] = [b, a];
    t0 = Math.max(t0, a);
    t1 = Math.min(t1, b);
  }
  if (t0 > t1 || t1 < 0) return null;
  return origin.clone().addScaledVector(dir, t0 >= 0 ? t0 : t1);
}

export function regionOf(p: Vector3, band = BAND): Vector3 {
  const s = (x: number) => (Math.abs(x) >= 1 - band ? Math.sign(x) : 0);
  return new Vector3(s(p.x), s(p.y), s(p.z));
}

export function regionKey(r: Vector3): string {
  return `${r.x},${r.y},${r.z}`;
}

const AXES = [
  new Vector3(1, 0, 0),
  new Vector3(-1, 0, 0),
  new Vector3(0, 1, 0),
  new Vector3(0, -1, 0),
  new Vector3(0, 0, 1),
  new Vector3(0, 0, -1),
];

export function clickView(
  region: Vector3,
  curDir: Vector3,
  curUp: Vector3,
): [Vector3, Vector3] {
  const d = region.clone().normalize();
  const isFace = Math.abs(region.x) + Math.abs(region.y) + Math.abs(region.z) === 1;
  if (isFace && curDir.clone().normalize().dot(d) > Math.cos((1 * Math.PI) / 180)) {
    let best = AXES[0];
    let bestDot = -Infinity;
    for (const a of AXES) {
      if (Math.abs(a.dot(d)) > 1e-9) continue;
      const dot = a.dot(curUp);
      if (dot > bestDot) [best, bestDot] = [a, dot];
    }
    return [d, d.clone().cross(best)];
  }
  return viewToward(d);
}
