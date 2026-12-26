import { beforeEach, describe, expect, it, vi } from "vitest";
import { formatNumber, parseNumber } from "./numbers";
import { edit, editGear, isDirty, load, redo, undo, useStore } from "./store";
import type { Project } from "./types";

const P = { name: "A", module: 1, helix_angle: 0, gear1: { teeth: 20 }, gear2: { teeth: 40 } } as unknown as Project;
const s = () => useStore.getState();

beforeEach(() => { vi.useFakeTimers(); load(P); });

describe("undo", () => {
  it("typing in one field is one step, another field is the next one", () => {
    editGear(1, { teeth: 2 });
    editGear(1, { teeth: 24 });
    editGear(2, { teeth: 50 });
    expect(s().past.length).toBe(2);
    undo();
    expect([s().project!.gear1.teeth, s().project!.gear2.teeth]).toEqual([24, 40]);
    undo();
    expect(s().project).toEqual(P);
    expect(isDirty(s())).toBe(false);
    redo(); redo(); redo();
    expect([s().project!.gear1.teeth, s().project!.gear2.teeth]).toEqual([24, 50]);
  });

  it("a pause starts a new step, and an edit after undo drops the redo steps", () => {
    edit({ module: 2 });
    vi.advanceTimersByTime(5000);
    edit({ module: 3 });
    expect(s().past.length).toBe(2);
    undo();
    edit({ module: 4 });
    expect(s().future).toEqual([]);
    undo();
    expect(s().project!.module).toBe(2);
  });

  it("the same value again is no change to save", () => {
    edit({ module: 2 });
    expect(isDirty(s())).toBe(true);
    edit({ module: 1 });
    expect(isDirty(s())).toBe(false);
  });
});

describe("numbers", () => {
  it("reads comma and point, and refuses what is outside", () => {
    expect([parseNumber("1,25", 0, 10), parseNumber(" 1.25", 0, 10), parseNumber(".5", 0, 1), parseNumber("-0.2", -1, 1)]).toEqual([1.25, 1.25, 0.5, -0.2]);
    for (const x of ["", "a", "1.2.3", "1e3", "11", "-"]) expect(parseNumber(x, 0, 10), x).toBeNull();
    expect(parseNumber("2.5", 0, 10, true)).toBeNull();
  });
  it("shows no rounding noise", () => expect(formatNumber(25.4 / 8)).toBe("3.175"));
});
