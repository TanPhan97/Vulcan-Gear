/** Meshes of the gears of a design. What did not change is taken from the last ones; much work is spread over
 * the processor cores (meshWorker.ts), so that the window goes on answering. */
import { buildSolid, LIMIT, type Solid, triangles } from "./gearMesh";
import type { GearData } from "./types";

/** Below this many triangles the way to the workers and back takes longer than the work. */
const ALONE = 30_000;
/** Of the whole set. */
const TOTAL = 2_400_000;
const KEEP = 40;

const kept = new Map<string, Solid>(); // the last used at the end

const shapeOf = (g: GearData) =>
  JSON.stringify([g.shape, g.width, g.twist, g.herringbone, g.chamfer, g.tip, g.worm, g.hub, g.stack ?? g.outer, g.holes, g.bevel, g.discs, g.relief]);

function keep(key: string, solid: Solid): Solid {
  kept.delete(key);
  kept.set(key, solid);
  if (kept.size > KEEP) kept.delete(kept.keys().next().value!);
  return solid;
}

// --- workers ----------------------------------------------------------------------------------------

type Job = { id: number; gear: GearData; limit: number; done: (s: Solid | null) => void };
const workers: { worker: Worker; job: Job | null }[] = [];
const waiting: Job[] = [];
let broken = typeof Worker === "undefined";
let count = 0;

function hire(): void {
  const most = Math.max(1, Math.min((navigator.hardwareConcurrency || 4) - 1, 24)); // one core for the window itself
  while (!broken && workers.length < most && workers.filter((w) => !w.job).length < waiting.length) {
    let worker: Worker;
    try {
      worker = new Worker(new URL("./meshWorker.ts", import.meta.url), { type: "module" });
    } catch {
      broken = true;
      break;
    }
    const mine: (typeof workers)[number] = { worker, job: null };
    const finish = (s: Solid | null) => {
      const job = mine.job;
      mine.job = null;
      job?.done(s);
      give();
    };
    worker.onmessage = (e: MessageEvent<{ id: number; solid: Solid | null }>) => { if (e.data.id === mine.job?.id) finish(e.data.solid); };
    worker.onerror = () => { // did not load, or out of memory
      broken = true;
      worker.terminate();
      workers.splice(workers.indexOf(mine), 1);
      finish(null);
    };
    workers.push(mine);
  }
}

function give(): void {
  if (broken) {
    for (const job of waiting.splice(0)) job.done(null);
    return;
  }
  for (const w of workers) {
    if (w.job || !waiting.length) continue;
    w.job = waiting.shift()!;
    w.worker.postMessage({ id: w.job.id, gear: w.job.gear, limit: w.job.limit });
  }
}

function inWorker(gear: GearData, limit: number): Promise<Solid> {
  return new Promise((resolve, reject) => {
    waiting.push({
      id: ++count, gear, limit,
      done: (s) => { try { resolve(s ?? buildSolid(gear, limit)); } catch (e) { reject(e as Error); } },
    });
  });
}

/** One for every gear: at once when there is little to do, else a promise. */
export function solidsOf(gears: GearData[]): Solid[] | Promise<Solid[]> {
  const limit = Math.min(LIMIT, Math.round(TOTAL / Math.max(gears.length, 1)));
  const keys = gears.map((g) => `${limit}${shapeOf(g)}`);
  const missing = new Map(keys.map((k, i) => [k, gears[i]] as const).filter(([k]) => !kept.has(k)));
  const work = [...missing.values()].reduce((sum, g) => sum + triangles(g, limit), 0);
  if (work <= ALONE || broken) return keys.map((k, i) => keep(k, kept.get(k) ?? buildSolid(gears[i], limit)));
  waiting.splice(0).forEach((job) => job.done(EMPTY)); // for a design that is not wanted any more
  const here = new Map(keys.filter((k) => kept.has(k)).map((k) => [k, kept.get(k)!]));
  const made = [...missing].map(async ([k, g]) => { here.set(k, await inWorker(g, limit)); });
  hire();
  give();
  return Promise.all(made).then(() => keys.map((k) => {
    const s = here.get(k)!;
    return s === EMPTY ? s : keep(k, s);
  }));
}
const EMPTY: Solid = { positions: new Float32Array(), normals: new Float32Array(), lines: new Float32Array() };
