import { describe, expect, it } from "vitest";
import { buildSolid, volume } from "./gearMesh";
import designs from "./testdata/designs.json";
import type { Design } from "./types";

const all = Object.entries(designs as unknown as Record<string, Design>)
  .flatMap(([name, d]) => d.gears.map((g) => [`${name} ${g.index}`, g] as const));

describe("3D preview", () => {
  it.each(all)("%s is closed and has the volume of the calculation", (_, g) => {
    const s = buildSolid(g);
    // every edge of a closed surface is used once in each direction, so its vector area is 0
    const area = [0, 0, 0];
    const p = s.positions;
    for (let i = 0; i < p.length; i += 9) {
      const [ax, ay, az] = [p[i + 3] - p[i], p[i + 4] - p[i + 1], p[i + 5] - p[i + 2]];
      const [bx, by, bz] = [p[i + 6] - p[i], p[i + 7] - p[i + 1], p[i + 8] - p[i + 2]];
      area[0] += ay * bz - az * by; area[1] += az * bx - ax * bz; area[2] += ax * by - ay * bx;
    }
    for (const a of area) expect(Math.abs(a)).toBeLessThan(0.05);
    expect(Math.abs(volume(s) / g.values.volume - 1)).toBeLessThan(0.01);
    expect(s.normals.length).toBe(p.length);
  });

  it.each(all)("%s: the normals point out of the material", (_, g) => {
    const { positions: p, normals: n } = buildSolid(g);
    let wrong = 0;
    for (let i = 0; i < p.length; i += 9) {
      const a = [p[i + 3] - p[i], p[i + 4] - p[i + 1], p[i + 5] - p[i + 2]];
      const b = [p[i + 6] - p[i], p[i + 7] - p[i + 1], p[i + 8] - p[i + 2]];
      const c = [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
      if (Math.hypot(...c) > 1e-5 && c[0] * n[i] + c[1] * n[i + 1] + c[2] * n[i + 2] <= 0) wrong++;
    }
    expect(wrong).toBe(0);
  });
});
