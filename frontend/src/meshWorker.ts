/** One of the helpers of meshes.ts. */
import { buildSolid } from "./gearMesh";
import type { GearData } from "./types";

self.onmessage = (e: MessageEvent<{ id: number; gear: GearData; limit: number }>) => {
  const { id, gear, limit } = e.data;
  try {
    const solid = buildSolid(gear, limit);
    self.postMessage({ id, solid }, { transfer: [solid.positions.buffer, solid.normals.buffer, solid.lines.buffer] });
  } catch {
    self.postMessage({ id, solid: null }); // the window tries it itself and reports the error
  }
};
