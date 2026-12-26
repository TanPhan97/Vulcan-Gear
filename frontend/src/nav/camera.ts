/**
 * SOLIDWORKS-style camera math, ported from Vulcan Instruct `nav/camera.ts` (docs/ui_navigation_guide.md
 * §8.2, §8.5, §8.7). Pure THREE math (no WebGL) so vitest can run it. Screen coordinates: x right, y down (px).
 * Every operation takes a CamState and returns a new one (inputs are never modified).
 */
import { Matrix4, Quaternion, Vector3 } from "three";

export type V3 = [number, number, number];

export type CamState = {
  pos: Vector3;
  target: Vector3; // focal point
  up: Vector3;
  zoom: number; // orthographic zoom only; perspective keeps 1
};

export const ROTATE_DEG_PER_PX = 0.4;
export const DRAG_ZOOM_PER_PX = 0.01;
export const WHEEL_ZOOM_STEP = 1.2;
export const KEY_ROTATE_DEG = 15;
export const KEY_PAN_PX = 40;
export const ANIM_MS = 350;

const v = (a: V3 | Vector3) => (Array.isArray(a) ? new Vector3(...a) : a.clone());

export function cam(pos: V3, target: V3, up: V3 = [0, 1, 0], zoom = 1): CamState {
  return { pos: v(pos), target: v(target), up: v(up), zoom };
}

function rotation(axis: Vector3, deg: number): Quaternion {
  return new Quaternion().setFromAxisAngle(axis.clone().normalize(), (deg * Math.PI) / 180);
}

/** Screen right, true up (perpendicular to the view direction) and forward (camera -> target). */
export function basis(c: CamState): { right: Vector3; up: Vector3; fwd: Vector3 } {
  const fwd = c.target.clone().sub(c.pos).normalize();
  const right = fwd.clone().cross(c.up).normalize();
  const up = right.clone().cross(fwd);
  return { right, up, fwd };
}

/** Rotate about `pivot`; the model follows the mouse (drag right -> model turns right). */
export function orbit(c: CamState, pivot: Vector3, yawDeg: number, pitchDeg: number): CamState {
  const { right, up } = basis(c);
  const q = rotation(up, -yawDeg).multiply(rotation(right, -pitchDeg));
  const around = (p: Vector3) => p.clone().sub(pivot).applyQuaternion(q).add(pivot);
  return { pos: around(c.pos), target: around(c.target), up: up.applyQuaternion(q), zoom: c.zoom };
}

export function pan(c: CamState, dx: number, dy: number, worldPerPx: number): CamState {
  const { right, up } = basis(c);
  const shift = right.multiplyScalar(-dx).add(up.clone().multiplyScalar(dy)).multiplyScalar(worldPerPx);
  return { pos: c.pos.clone().add(shift), target: c.target.clone().add(shift), up, zoom: c.zoom };
}

/**
 * Zoom by `factor` (> 1 = in) keeping the point under the cursor still. `offsetPx` = cursor position
 * relative to the viewport centre. Perspective: move the camera toward the anchor; orthographic: raise
 * the zoom and shift sideways.
 */
export function zoom(c: CamState, factor: number, offsetPx: [number, number], worldPerPx: number, ortho: boolean): CamState {
  const { right, up } = basis(c);
  const anchor = c.target
    .clone()
    .add(right.multiplyScalar(offsetPx[0] * worldPerPx))
    .add(up.clone().multiplyScalar(-offsetPx[1] * worldPerPx));
  const toward = (p: Vector3) => anchor.clone().add(p.clone().sub(anchor).divideScalar(factor));
  if (!ortho) return { pos: toward(c.pos), target: toward(c.target), up, zoom: c.zoom };
  const shift = toward(c.target).sub(c.target);
  return { pos: c.pos.clone().add(shift), target: c.target.clone().add(shift), up, zoom: c.zoom * factor };
}

/** Roll: `deg` > 0 = picture turns clockwise. */
export function roll(c: CamState, deg: number): CamState {
  const { up, fwd } = basis(c);
  return { pos: c.pos.clone(), target: c.target.clone(), up: up.applyQuaternion(rotation(fwd, -deg)), zoom: c.zoom };
}

/** World mm per screen px at the target plane. */
export function worldPerPx(
  c: CamState,
  heightPx: number,
  proj: { ortho: false; fovDeg: number } | { ortho: true; halfH: number },
): number {
  const h = Math.max(heightPx, 1);
  if (proj.ortho) return (2 * proj.halfH) / c.zoom / h;
  return (2 * c.pos.distanceTo(c.target) * Math.tan((proj.fovDeg * Math.PI) / 360)) / h;
}

// --- Named views. Promap is Y-up (SOLIDWORKS STEP); Front looks from +Z. ---------------------------

export type ViewName = "front" | "back" | "left" | "right" | "top" | "bottom" | "iso";

const U = new Vector3(0, 1, 0);
const F = new Vector3(0, 0, 1);
const R = U.clone().cross(F);

/** Sides of the view cube: normal, right and up on the screen. */
export function viewFaces(): Record<string, [Vector3, Vector3, Vector3]> {
  const n = (x: Vector3) => x.clone().negate();
  return { FRONT: [F, R, U], BACK: [n(F), n(R), U], RIGHT: [R, n(F), U], LEFT: [n(R), F, U], TOP: [U, R, n(F)], BOTTOM: [n(U), R, F] };
}

/** (direction target -> camera, view up) when looking from `direction`. */
export function viewToward(direction: Vector3): [Vector3, Vector3] {
  const d = direction.clone().normalize();
  const c = d.dot(U);
  if (Math.abs(c) > 0.99) return [d, c > 0 ? F.clone().negate() : F.clone()]; // from above: front edge at the bottom
  return [d, U.clone()];
}

export function namedView(name: ViewName): [Vector3, Vector3] {
  if (name === "iso") return [F.clone().add(R).add(U).normalize(), U.clone()];
  const dirs: Record<Exclude<ViewName, "iso">, Vector3> = {
    front: F, back: F.clone().negate(), left: R.clone().negate(), right: R, top: U, bottom: U.clone().negate(),
  };
  return viewToward(dirs[name]);
}

/** Camera looking at `target` from `dir` (target -> camera), keeping distance and zoom. */
export function lookFrom(c: CamState, dir: Vector3, up: Vector3): CamState {
  const d = c.pos.distanceTo(c.target) || 1;
  return { pos: c.target.clone().addScaledVector(dir.clone().normalize(), d), target: c.target.clone(), up: up.clone(), zoom: c.zoom };
}

// --- Smooth transitions (§8.7) ---------------------------------------------------------------------

function frame(c: CamState): Quaternion {
  const back = c.pos.clone().sub(c.target).normalize();
  const right = c.up.clone().cross(back).normalize();
  const up = back.clone().cross(right);
  return new Quaternion().setFromRotationMatrix(new Matrix4().makeBasis(right, up, back));
}

/** Slerp of the view direction, geometric interpolation of distance/zoom, linear target. */
export function interpolate(a: CamState, b: CamState, t: number): CamState {
  const q = frame(a).slerp(frame(b), t);
  const d0 = a.pos.distanceTo(a.target);
  const d1 = b.pos.distanceTo(b.target);
  const d = d0 > 0 && d1 > 0 ? d0 * (d1 / d0) ** t : d0 + (d1 - d0) * t;
  const target = a.target.clone().lerp(b.target, t);
  const back = new Vector3(0, 0, 1).applyQuaternion(q);
  return {
    pos: target.clone().addScaledVector(back, d),
    target,
    up: new Vector3(0, 1, 0).applyQuaternion(q),
    zoom: a.zoom * (b.zoom / a.zoom) ** t,
  };
}

export function ease(t: number): number {
  const x = Math.min(Math.max(t, 0), 1);
  return x * x * (3 - 2 * x);
}

export function sameCam(a: CamState, b: CamState, eps = 1e-6): boolean {
  const s = Math.max(a.pos.distanceTo(a.target), 1) * eps;
  return a.pos.distanceTo(b.pos) < s && a.target.distanceTo(b.target) < s && a.up.distanceTo(b.up) < 1e-6 && Math.abs(a.zoom - b.zoom) < 1e-9;
}
