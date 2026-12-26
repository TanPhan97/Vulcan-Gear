import { Vector3 } from "three";
import { describe, expect, it } from "vitest";
import { namedView, viewFaces } from "./camera";
import { clickView, rayBox, regionOf } from "./cubeMath";

const near = (a: Vector3, b: Vector3) => expect(a.distanceTo(b)).toBeLessThan(1e-9);

describe("view cube", () => {
  it("each side looks from its named view, with the text upright", () => {
    for (const [label, [normal, right, up]] of Object.entries(viewFaces())) {
      const [dir, viewUp] = namedView(label.toLowerCase() as "front");
      near(dir, normal);
      near(viewUp, up);
      near(right.clone().cross(up), normal); // readable from outside, not mirrored
    }
  });

  it("finds the side, edge or corner under the mouse", () => {
    const at = (x: number, y: number) => regionOf(rayBox(new Vector3(x, y, 5), new Vector3(0, 0, -1))!);
    near(at(0, 0), new Vector3(0, 0, 1));
    near(at(0.9, 0), new Vector3(1, 0, 1));
    near(at(0.9, -0.9), new Vector3(1, -1, 1));
    expect(rayBox(new Vector3(3, 0, 5), new Vector3(0, 0, -1))).toBeNull();
  });

  it("a click turns to the side; a second one on it turns the picture by 90°", () => {
    const front = new Vector3(0, 0, 1);
    const [dir, up] = clickView(front, new Vector3(1, 1, 1), new Vector3(0, 1, 0));
    near(dir, front);
    near(up, new Vector3(0, 1, 0));
    const [again, turned] = clickView(front, front, up);
    near(again, front);
    expect(Math.abs(turned.x)).toBe(1);
  });
});
