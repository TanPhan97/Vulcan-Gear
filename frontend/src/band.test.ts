import { describe, expect, it } from "vitest";
import { Box3, type InstancedMesh, Matrix4, Vector3 } from "three";
import { beltTooth, makeBand, pathOf } from "./band";
import { chainLink } from "./gearMesh";
import { type NavView, viewKey } from "./nav/spacemouse";
import { stlOf } from "./stl";
import designs from "./testdata/designs.json";
import type { Design } from "./types";

const loops = Object.entries(designs as unknown as Record<string, Design>).filter(([, d]) => d.loop);

/** Distance to the nearest whole number. */
const off = (v: number) => Math.abs(v - Math.round(v));

describe("belt and chain", () => {
  it("both are among the designs", () => {
    expect(new Set(loops.map(([, d]) => d.loop!.kind))).toEqual(new Set(["belt", "chain"]));
  });

  it.each(loops)("%s: every tooth or roller sits in a tooth space of both wheels, also while they turn", (_, d) => {
    const q = d.loop!, path = pathOf(q);
    expect(path.length).toBeCloseTo(q.count * q.pitch, 5);
    for (const angle of [0, 0.7, -3.1]) {
      const onWheel = [0, 0];
      for (let i = 0; i < q.count; i++) {
        const { p: [x, y], out } = path.at(q.start + q.rho1 * angle + i * q.pitch);
        [q.r1, q.r2].forEach((r, k) => {
          const at = d.placed[k], dx = x - at.at[0];
          // well inside the arc: a roller at its end may already hang on the straight strand
          if (Math.abs(Math.hypot(dx, y) - r) > 1e-6 || Math.abs(out - Math.atan2(y, dx)) % (2 * Math.PI) > 1e-6) return;
          const own = Math.atan2(y, dx) - Math.PI / 2 - at.phase - at.spin * angle; // seen from the wheel: space 0 looks up
          expect(off((own * d.gears[k].teeth) / (2 * Math.PI))).toBeLessThan(1e-3);
          onWheel[k]++;
        });
      }
      expect(Math.min(...onWheel)).toBeGreaterThan(2);
    }
  });

  it.each(loops)("%s: everything that is drawn is inside the box, and without holes in the numbers", (_, d) => {
    const band = makeBand(d.loop!);
    band.move(0.3);
    const corner = new Vector3(), box = new Box3(), place = new Matrix4();
    let count = 0;
    band.group.traverse((o) => {
      const mesh = o as InstancedMesh;
      const at = mesh.geometry?.getAttribute("position");
      for (let n = 0; at && n < (mesh.isInstancedMesh ? mesh.count : 1); n++) {
        if (mesh.isInstancedMesh) place.fromArray(mesh.instanceMatrix.array, 16 * n);
        for (let i = 0; i < at.count; i++, count++) box.expandByPoint(corner.fromBufferAttribute(at, i).applyMatrix4(place));
      }
    });
    expect(count).toBeGreaterThan(1000);
    for (const [k, v] of box.min.toArray().entries()) expect(v).toBeGreaterThan(band.box[k] - 1e-3);
    for (const [k, v] of box.max.toArray().entries()) expect(v).toBeLessThan(band.box[k + 3] + 1e-3);
    band.dispose();
  });

  it("circles are round to the eye: no corner turns by more than a few degrees", () => {
    const [belt, chain] = ["belt", "chain"].map((k) => loops.find(([, d]) => d.loop!.kind === k)![1].loop!);
    const turns = (points: [number, number][]) => points.slice(2).map((c, i) => {
      const [a, b] = [points[i], points[i + 1]];
      const t = Math.atan2(c[1] - b[1], c[0] - b[0]) - Math.atan2(b[1] - a[1], b[0] - a[0]);
      return Math.abs(((((t * 180) / Math.PI + 180) % 360) + 360) % 360 - 180);
    });
    expect(Math.max(...turns(beltTooth(belt.belt!.tooth, belt.pitch, 1)))).toBeLessThan(12);
    const { lines } = chainLink(chain.chain!, chain.pitch, true);
    const pin: [number, number][] = [];
    for (let i = 0; i < lines.length; i += 6) if (Math.abs(lines[i + 2] - chain.chain!.heights[4]) < 1e-4 && lines[i] > 0) pin.push([lines[i], lines[i + 1]]);
    expect(Math.max(...turns(pin))).toBeLessThan(6);
  });
});

describe("files and devices", () => {
  it("binary STL: header, count, normals of length 1", () => {
    const bytes = stlOf(new Float32Array([0, 0, 0, 2, 0, 0, 0, 3, 0, 0, 0, 1, 0, 1, 1, 1, 0, 1]));
    const view = new DataView(bytes.buffer);
    expect([bytes.length, view.getUint32(80, true)]).toEqual([184, 2]);
    expect([0, 4, 8].map((k) => view.getFloat32(84 + k, true))).toEqual([0, 0, 1]);
    expect(view.getFloat32(84 + 24, true)).toBe(2);
  });

  it("SpaceMouse: rounding errors of the camera are not sent, changes are", () => {
    const v: NavView = {
      pos: [100, 50, 200], target: [0, 0, 0], up: [0, 1, 0], zoom: 1, projection: "persp", fov: 35, aspect: 1.5, near: 10, far: 1000, orthoH0: 100, bounds: null,
    };
    expect(viewKey({ ...v, pos: [100.000001, 50, 200] })).toBe(viewKey(v));
    expect(viewKey({ ...v, pos: [100.01, 50, 200] })).not.toBe(viewKey(v));
    expect(viewKey({ ...v, projection: "ortho" })).not.toBe(viewKey(v));
  });
});
