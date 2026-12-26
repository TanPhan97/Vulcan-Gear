/** Which triangle is under the mouse. three.js tests every one of them; here they are in groups of
 * neighbours with a box around each, so that a gear of 200 000 triangles costs no more than a small one. */
import { type BufferGeometry, type Intersection, Matrix4, type Mesh, Ray, type Raycaster, Vector3 } from "three";

const GROUP = 96;
const boxes = new WeakMap<BufferGeometry, Float32Array>();

function boxesOf(g: BufferGeometry): Float32Array {
  const known = boxes.get(g);
  if (known) return known;
  const p = g.getAttribute("position").array, size = GROUP * 9;
  const out = new Float32Array(Math.ceil(p.length / size) * 6);
  for (let i = 0, b = 0; i < p.length; i += size, b += 6) {
    out.fill(Infinity, b, b + 3);
    out.fill(-Infinity, b + 3, b + 6);
    for (let j = i; j < Math.min(i + size, p.length); j += 3) {
      for (let k = 0; k < 3; k++) {
        if (p[j + k] < out[b + k]) out[b + k] = p[j + k];
        if (p[j + k] > out[b + 3 + k]) out[b + 3 + k] = p[j + k];
      }
    }
  }
  boxes.set(g, out);
  return out;
}

function misses(o: number[], d: number[], b: Float32Array, at: number): boolean {
  let near = 0, far = Infinity;
  for (let k = 0; k < 3; k++) {
    const t0 = (b[at + k] - o[k]) / d[k], t1 = (b[at + 3 + k] - o[k]) / d[k];
    if (Number.isNaN(t0) || Number.isNaN(t1)) continue; // along the face of the box
    near = Math.max(near, Math.min(t0, t1));
    far = Math.min(far, Math.max(t0, t1));
  }
  return near > far;
}

const inverse = new Matrix4(), ray = new Ray(), a = new Vector3(), b = new Vector3(), c = new Vector3(), hit = new Vector3();

/** In place of Mesh.raycast: the front sides that the ray meets. */
export function raycast(this: Mesh, caster: Raycaster, found: Intersection[]): void {
  const p = this.geometry.getAttribute("position").array, groups = boxesOf(this.geometry), size = GROUP * 9;
  ray.copy(caster.ray).applyMatrix4(inverse.copy(this.matrixWorld).invert());
  const o = ray.origin.toArray(), d = ray.direction.toArray();
  for (let i = 0, at = 0; i < p.length; i += size, at += 6) {
    if (misses(o, d, groups, at)) continue;
    for (let j = i; j < Math.min(i + size, p.length); j += 9) {
      a.fromArray(p, j);
      b.fromArray(p, j + 3);
      c.fromArray(p, j + 6);
      if (!ray.intersectTriangle(a, b, c, true, hit)) continue;
      const point = hit.clone().applyMatrix4(this.matrixWorld), distance = caster.ray.origin.distanceTo(point);
      if (distance >= caster.near && distance <= caster.far) found.push({ distance, point, object: this });
    }
  }
}
