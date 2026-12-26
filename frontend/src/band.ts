/** Timing belt or roller chain around its two wheels (design.py, Loop); it moves with them. */
import { BufferAttribute, BufferGeometry, Group, InstancedMesh, LineBasicMaterial, LineSegments, Matrix4, Mesh, MeshStandardMaterial } from "three";
import { chainLink } from "./gearMesh";
import type { LoopData } from "./types";

type P2 = [number, number];
/** Teeth of a longer belt are too small to be seen, and would take too long to move. */
const MOST = 1500;

/** Point of the pitch line at `s`, and the direction that looks out of the loop (drives.py, Band.at). */
export function pathOf(q: LoopData): { length: number; at: (s: number) => { p: P2; out: number } } {
  const b = Math.acos((q.r1 - q.r2) / q.a), sin = Math.sin(b), cos = Math.cos(b), straight = q.a * sin;
  const one = q.rho1 * (2 * Math.PI - 2 * b), two = one + straight, three = two + q.rho2 * 2 * b, length = three + straight;
  return {
    length,
    at: (s) => {
      s = ((s % length) + length) % length;
      if (s <= one) {
        const t = b + s / q.rho1;
        return { p: [q.r1 * Math.cos(t), q.r1 * Math.sin(t)], out: t };
      }
      if (s <= two) return { p: [q.r1 * cos + (s - one) * sin, -q.r1 * sin + (s - one) * cos], out: -b };
      if (s <= three) {
        const t = -b + (s - two) / q.rho2;
        return { p: [q.a + q.r2 * Math.cos(t), q.r2 * Math.sin(t)], out: t };
      }
      return { p: [q.a + q.r2 * cos - (s - three) * sin, q.r2 * sin + (s - three) * cos], out: b };
    },
  };
}

/** Corners between two teeth and one tooth of the belt: way along the belt, height above the ground between
 * the teeth. The way is cut into steps, so that the back and the ground follow the pulleys. */
export function beltTooth(tooth: number[], pitch: number, step: number): P2[] {
  const one = Array.from({ length: tooth.length / 2 }, (_, i): P2 => [tooth[2 * i], tooth[2 * i + 1]]);
  const all: P2[] = [[one[one.length - 1][0] - pitch, 0], ...one], out: P2[] = [];
  for (let i = 1; i < all.length; i++) {
    const [a, b] = [all[i - 1], all[i]], n = Math.max(1, Math.ceil(Math.abs(b[0] - a[0]) / step));
    for (let j = 1; j <= n; j++) out.push([a[0] + ((b[0] - a[0]) * j) / n, a[1] + ((b[1] - a[1]) * j) / n]);
  }
  return out;
}

export interface Band {
  group: Group;
  material: MeshStandardMaterial;
  ink: LineBasicMaterial;
  lines: Group;
  /** Everything of it is between these corners. */
  box: [number, number, number, number, number, number];
  move: (angle: number) => void;
  dispose: () => void;
}

export function makeBand(q: LoopData): Band {
  const material = new MeshStandardMaterial({ metalness: q.kind === "chain" ? 0.45 : 0.05, roughness: q.kind === "chain" ? 0.4 : 0.85, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 8, side: 2 });
  const ink = new LineBasicMaterial();
  const group = new Group(), lines = new Group();
  group.add(lines);
  const body = q.kind === "belt" ? belt(q, group, material, lines, ink) : chain(q, group, material, lines, ink);
  const far = Math.max(q.r1, q.r2) + body.out, wide = q.width / 2;
  return {
    group, material, ink, lines, move: body.move,
    box: [-q.r1 - body.out, -far, q.z - wide, q.a + q.r2 + body.out, far, q.z + wide],
    dispose: () => { body.dispose(); material.dispose(); ink.dispose(); },
  };
}

type Body = { out: number; move: (angle: number) => void; dispose: () => void };

/** The outline in a plane, moved for every picture; everything else follows from it. */
function belt(q: LoopData, group: Group, material: MeshStandardMaterial, lines: Group, ink: LineBasicMaterial): Body {
  const b = q.belt!, path = pathOf(q), { outer, pld } = b;
  // 3 degrees on the smaller pulley, but not more corners than can be moved 60 times a second
  const step = Math.max((3 * Math.PI) / 180 * Math.min(q.rho1, q.rho2), (q.count * q.pitch) / 6000);
  const tooth = beltTooth(q.count > MOST ? [0, 0] : b.tooth, q.pitch, step);
  const m = tooth.length, n = q.count * m, half = q.count > MOST ? 0 : b.tooth[b.tooth.length - 2];
  const first = tooth.findIndex(([x]) => x >= -half - 1e-9); // corners before it are the ground
  const z0 = q.z - q.width / 2, z1 = q.z + q.width / 2;
  const geometry = new BufferGeometry(), edges = new BufferGeometry();
  // for every corner: the back at both sides, the inside at both sides; again for the two flat sides
  const attribute = (g: BufferGeometry, name: string, corners: number) => {
    const a = new BufferAttribute(new Float32Array(corners * 3), 3);
    g.setAttribute(name, a);
    return a;
  };
  const pos = attribute(geometry, "position", n * 8), nor = attribute(geometry, "normal", n * 8), lin = attribute(edges, "position", n * 4);
  const [p, v, l] = [pos.array as Float32Array, nor.array as Float32Array, lin.array as Float32Array];
  const index = new Uint32Array(n * 24), along = new Uint32Array(n * 8);
  for (let i = 0; i < n; i++) {
    const a = 8 * i, c = 8 * ((i + 1) % n);
    index.set([a, c, c + 1, a, c + 1, a + 1, a + 2, a + 3, c + 3, a + 2, c + 3, c + 2,
      a + 4, a + 6, c + 6, a + 4, c + 6, c + 4, a + 5, c + 5, c + 7, a + 5, c + 7, a + 7], 24 * i);
    for (let k = 0; k < 4; k++) along.set([4 * i + k, 4 * ((i + 1) % n) + k], 8 * i + 2 * k);
    for (const [k, z] of [z0, z1, z0, z1, z0, z1, z0, z1].entries()) p[3 * (a + k) + 2] = z;
    for (const k of [4, 6]) { v[3 * (a + k) + 2] = -1; v[3 * (a + k + 1) + 2] = 1; }
    for (const [k, z] of [z0, z1, z0, z1].entries()) l[3 * (4 * i + k) + 2] = z;
  }
  geometry.setIndex(new BufferAttribute(index, 1));
  edges.setIndex(new BufferAttribute(along, 1));
  const mesh = new Mesh(geometry, material), drawn = new LineSegments(edges, ink);
  mesh.frustumCulled = drawn.frustumCulled = false;
  group.add(mesh);
  lines.add(drawn);
  const inside = new Float64Array(2 * n);
  const move = (angle: number) => {
    const s0 = q.start + q.rho1 * angle;
    for (let t = 0, i = 0; t < q.count; t++) {
      const s = s0 + t * q.pitch;
      // a tooth keeps its shape: it stands on the straight line between the ends of its foot
      const a = path.at(s - half), c = path.at(s + half);
      const ax = a.p[0] - pld * Math.cos(a.out), ay = a.p[1] - pld * Math.sin(a.out);
      const ux = half ? (c.p[0] - pld * Math.cos(c.out) - ax) / (2 * half) : 0, uy = half ? (c.p[1] - pld * Math.sin(c.out) - ay) / (2 * half) : 0;
      for (let k = 0; k < m; k++, i++) {
        const [x, up] = tooth[k], at = path.at(s + x), cos = Math.cos(at.out), sin = Math.sin(at.out);
        const bx = at.p[0] + outer * cos, by = at.p[1] + outer * sin;
        const foot = k < first || !half;
        const ix = foot ? at.p[0] - pld * cos : ax + (x + half) * ux - up * uy;
        const iy = foot ? at.p[1] - pld * sin : ay + (x + half) * uy + up * ux;
        inside[2 * i] = ix; inside[2 * i + 1] = iy;
        for (let j = 0, o = 24 * i; j < 8; j++, o += 3) {
          const back = j === 0 || j === 1 || j === 4 || j === 5;
          p[o] = back ? bx : ix; p[o + 1] = back ? by : iy;
        }
        v[24 * i] = v[24 * i + 3] = cos; v[24 * i + 1] = v[24 * i + 4] = sin;
        for (let j = 0, o = 12 * i; j < 4; j++, o += 3) { l[o] = j < 2 ? bx : ix; l[o + 1] = j < 2 ? by : iy; }
      }
    }
    for (let i = 0; i < n; i++) { // the inside is round: every corner looks between its two sides
      const a = 2 * ((i + n - 1) % n), c = 2 * ((i + 1) % n);
      const x = inside[c] - inside[a], y = inside[c + 1] - inside[a + 1], k = Math.sqrt(x * x + y * y) || 1;
      v[24 * i + 6] = v[24 * i + 9] = -y / k; v[24 * i + 7] = v[24 * i + 10] = x / k;
    }
    pos.needsUpdate = nor.needsUpdate = lin.needsUpdate = true;
  };
  return { out: outer, move, dispose: () => { geometry.dispose(); edges.dispose(); } };
}

/** Lines that are drawn at many places: three.js does this for every object that looks like an InstancedMesh. */
class InstancedLines extends LineSegments {
  readonly isInstancedMesh = true;
  readonly instanceColor = null;
  readonly morphTexture = null;
  constructor(geometry: BufferGeometry, material: LineBasicMaterial, readonly instanceMatrix: InstancedMesh["instanceMatrix"], readonly count: number) {
    super(geometry, material);
    this.frustumCulled = false;
  }
}

function chain(q: LoopData, group: Group, material: MeshStandardMaterial, lines: Group, ink: LineBasicMaterial): Body {
  const path = pathOf(q), c = q.chain!, fine = q.count <= 200 ? 72 : q.count <= 600 ? 36 : 18;
  const geometries: BufferGeometry[] = [];
  const geometry = (positions: Float32Array, normals?: Float32Array) => {
    const g = new BufferGeometry();
    g.setAttribute("position", new BufferAttribute(positions, 3));
    if (normals) g.setAttribute("normal", new BufferAttribute(normals, 3));
    geometries.push(g);
    return g;
  };
  const kinds = [false, true].map((outside, k) => {
    const s = chainLink(c, q.pitch, outside, fine), count = Math.ceil((q.count - k) / 2);
    const mesh = new InstancedMesh(geometry(s.positions, s.normals), material, count);
    mesh.frustumCulled = false;
    group.add(mesh);
    if (q.count <= MOST) lines.add(new InstancedLines(geometry(s.lines), ink, mesh.instanceMatrix, count));
    return mesh;
  });
  const m = new Matrix4();
  const move = (angle: number) => {
    const s0 = q.start + q.rho1 * angle;
    let next = path.at(s0).p;
    for (let i = 0; i < q.count; i++) {
      const p = next;
      next = path.at(s0 + (i + 1) * q.pitch).p;
      const a = Math.atan2(next[1] - p[1], next[0] - p[0]), cos = Math.cos(a), sin = Math.sin(a);
      kinds[i % 2].setMatrixAt(i >> 1, m.set(cos, -sin, 0, (p[0] + next[0]) / 2, sin, cos, 0, (p[1] + next[1]) / 2, 0, 0, 1, q.z, 0, 0, 0, 1));
    }
    for (const k of kinds) k.instanceMatrix.needsUpdate = true;
  };
  return { out: c.plate / 2, move, dispose: () => { for (const g of geometries) g.dispose(); for (const k of kinds) k.dispose(); } };
}
