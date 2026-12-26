/** What the 3D view does with a design: picking, meshes, movement, sets. */
import { BufferAttribute, BufferGeometry, type Intersection, Matrix4, Mesh, Ray, Raycaster, Vector3 } from "three";
import { describe, expect, it } from "vitest";
import { buildKey, buildSolid, volume } from "./gearMesh";
import { addGear, removeGear, switchKind } from "./kinds";
import { solidsOf } from "./meshes";
import { cycle, driveOf, poseOf, snap } from "./motion";
import { raycast } from "./picking";
import designs from "./testdata/designs.json";
import project from "./testdata/project.json";
import type { Design, Kind, Placed, Project } from "./types";
import { type Clip, frames, show } from "./video";

const ALL = designs as unknown as Record<string, Design>;

describe("picking", () => {
  it.each(["helical", "internal", "bevel", "worm"])("%s: finds what three.js finds", (name) => {
    const geometry = new BufferGeometry();
    geometry.setAttribute("position", new BufferAttribute(buildSolid(ALL[name].gears[0]).positions, 3));
    const mesh = new Mesh(geometry);
    mesh.matrixWorld.copy(new Matrix4().makeRotationX(0.4).setPosition(3, -2, 1));
    geometry.computeBoundingSphere();
    const size = geometry.boundingSphere!.radius;
    let seed = 7, met = 0;
    const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647 - 0.5;
    for (let i = 0; i < 40; i++) {
      const from = new Vector3(random(), random(), random()).normalize().multiplyScalar(5 * size);
      const to = new Vector3(random(), random(), random()).multiplyScalar(size);
      const caster = new Raycaster();
      caster.ray = new Ray(from, to.sub(from).normalize());
      const mine: Intersection[] = [], theirs: Intersection[] = [];
      raycast.call(mesh, caster, mine);
      Mesh.prototype.raycast.call(mesh, caster, theirs);
      const sorted = (x: Intersection[]) => x.map((h) => h.distance).sort((p, q) => p - q);
      expect(mine.length).toBe(theirs.length);
      sorted(theirs).forEach((d, k) => expect(sorted(mine)[k]).toBeCloseTo(d, 6));
      met += mine.length;
    }
    expect(met).toBeGreaterThan(10);
  });
});

describe("meshes", () => {
  it("are kept until the shape changes", () => {
    const g = ALL.spur.gears;
    const first = solidsOf(g) as ReturnType<typeof buildSolid>[];
    expect(first).toHaveLength(g.length);
    expect((solidsOf(structuredClone(g)) as typeof first)[0]).toBe(first[0]);
    const other = solidsOf([{ ...g[0], width: g[0].width + 1 }, g[1]]) as typeof first;
    expect(other[0]).not.toBe(first[0]);
    expect(other[1]).toBe(first[1]);
  });

  it("stay below the limit", () => {
    const g = ALL.helical.gears[0];
    const s = buildSolid({ ...g, width: 5000, twist: 0.5 }, 50_000);
    expect(s.positions.length / 9).toBeLessThan(60_000);
  });

  it("the key has its volume", () => {
    const key = { width: 4, y0: 2, y1: 6, z: 0, length: 10 };
    expect(Math.abs(volume(buildKey(key)))).toBeCloseTo(160, 3);
  });
});

describe("movement", () => {
  it.each(Object.keys(ALL))("%s: every gear stays on its axis", (name) => {
    for (const p of ALL[name].placed) {
      const m = poseOf(p, 0.7, new Vector3());
      expect(m.determinant()).toBeCloseTo(1, 6);
      const drive = driveOf(p, 0.7);
      if (drive && "center" in drive && !p.orbit) {
        expect(new Vector3().setFromMatrixPosition(m).distanceTo(drive.center)).toBeLessThan(1e-9);
      }
    }
  });

  it("snaps to a corner, then an edge, then the face", () => {
    const lines = [0, 0, 0, 10, 0, 0];
    expect(snap(lines, new Vector3(0.3, 0.2, 0), 1)).toMatchObject({ what: "corner", point: { x: 0 } });
    const edge = snap(lines, new Vector3(5, 0.2, 0), 1);
    expect([edge.what, edge.point.x, edge.point.y]).toEqual(["edge", 5, 0]);
    expect(snap(lines, new Vector3(5, 4, 0), 1).what).toBe("face");
  });
});

describe("video", () => {
  const spin = (...spins: number[]) => spins.map((s) => ({ spin: s, orbit: 0 }) as Placed);

  it("finds the turns after which every gear is back", () => {
    expect(cycle(spin(1, -20 / 40))).toBe(2);
    expect(cycle(spin(1, -17 / 45))).toBe(45);
    expect(cycle(spin(1, -1 / 211))).toBeNull();
    expect(cycle([{ spin: 1, orbit: 0 }, { spin: -0.25, orbit: 0.2 }] as Placed[])).toBe(20);
  });

  it("a loop goes on with the picture after the last one", () => {
    const seen: [number, number][] = [], clip: Clip = { seconds: 1.5, fps: 20, turns: 3, around: true };
    const film = { frame: (a: number, b: number) => seen.push([a, b]), end: () => undefined } as unknown as Parameters<typeof show>[0];
    expect(frames(clip)).toBe(30);
    for (const i of [0, 29, 30]) show(film, clip, i);
    expect(seen[0]).toEqual([0, 0]);
    expect(seen[2]).toEqual([6 * Math.PI, 2 * Math.PI]);
    expect(seen[2][0] - seen[1][0]).toBeCloseTo((6 * Math.PI) / 30);
  });
});

describe("sets", () => {
  const start = project as unknown as Project;
  it("going to another kind and back leaves the usual numbers", () => {
    for (const kind of ["internal", "planetary", "worm", "bevel", "rack", "single"] as Kind[]) {
      const there = { ...start, ...switchKind(start, kind) };
      const back = { ...there, ...switchKind(there, "external") };
      expect(back.kind).toBe("external");
      expect([back.gear1.teeth, back.gear1.shift, back.gear2.shift, back.fillet]).toEqual([20, 0, 0, 0.38]);
    }
  });

  it("a gear of a train that is removed leaves no link to it", () => {
    let p: Project = { ...start, kind: "train" };
    p = { ...p, train: addGear(p, 1) };
    p = { ...p, train: addGear(p, p.train.length) };
    const n = p.train.length;
    for (let k = 1; k <= n; k++) {
      const left = removeGear(p, k, null);
      expect(left).toHaveLength(n - 1);
      left.forEach((g, i) => { if (g.link !== "free") expect(g.to).toBeLessThanOrEqual(i); });
    }
  });
});
