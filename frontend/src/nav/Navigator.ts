/**
 * SOLIDWORKS-style mouse/keyboard navigation (docs/ui_navigation_guide.md §8), ported from Vulcan Instruct
 * `nav/Navigator.ts`; replaces OrbitControls.
 *
 * | Input                             | Result                                           |
 * | Middle drag                       | Rotate about the surface point under the cursor  |
 * | Ctrl / Shift / Alt + middle drag  | Pan / zoom (drag up = in) / roll                 |
 * | Wheel                             | Zoom about the cursor, toward you = zoom in      |
 * | Middle double-click, F            | Fit                                              |
 * | Z / Shift+Z                       | Zoom out / in                                    |
 * | Arrows (Ctrl: pan, Alt: roll)     | Rotate 15° about the scene centre                |
 * | 1…7 or Ctrl+1…7                   | Front, Back, Left, Right, Top, Bottom, Isometric |
 * | Left button                       | Select only - never moves the camera             |
 */
import * as THREE from "three";
import {
  ANIM_MS, type CamState, DRAG_ZOOM_PER_PX, KEY_PAN_PX, KEY_ROTATE_DEG, ROTATE_DEG_PER_PX, type ViewName,
  WHEEL_ZOOM_STEP, ease, interpolate, orbit, pan, roll, sameCam, worldPerPx, zoom,
} from "./camera";

export type Cam = THREE.PerspectiveCamera | THREE.OrthographicCamera;
const isOrtho = (c: Cam): c is THREE.OrthographicCamera => c instanceof THREE.OrthographicCamera;

export type NavHooks = {
  camera: () => Cam;
  /** Surface point under the cursor (client px), null on a miss. */
  pick: (clientX: number, clientY: number) => THREE.Vector3 | null;
  /** Centre + radius of the visible scene (default pivot, clipping). */
  bounds: () => THREE.Sphere | null;
  fit: () => void;
  view: (name: ViewName) => void;
  /** Camera moved: render a frame. */
  changed: () => void;
};

const VIEW_KEYS: Record<string, ViewName> = { "1": "front", "2": "back", "3": "left", "4": "right", "5": "top", "6": "bottom", "7": "iso" };

type Drag = "rotate" | "pan" | "zoom" | "roll";
const CURSOR: Record<Drag, string> = { rotate: "grabbing", pan: "move", zoom: "ns-resize", roll: "crosshair" };

export class Navigator {
  readonly target = new THREE.Vector3();
  private drag: Drag | null = null;
  private last = { x: 0, y: 0 };
  private pivot = new THREE.Vector3();
  private lastMiddle = { t: 0, x: 0, y: 0 };
  private anim: { a: CamState; b: CamState; t0: number; ms: number } | null = null;
  private readonly off: (() => void)[] = [];

  constructor(
    private readonly dom: HTMLElement,
    private readonly hooks: NavHooks,
  ) {
    dom.tabIndex = 0; // receives keys
    dom.style.outline = "none";
    const on = <K extends keyof HTMLElementEventMap>(type: K, fn: (e: HTMLElementEventMap[K]) => void, opts?: AddEventListenerOptions) => {
      dom.addEventListener(type, fn, opts);
      this.off.push(() => dom.removeEventListener(type, fn, opts));
    };
    on("pointerdown", (e) => this.onDown(e));
    on("pointermove", (e) => this.onMove(e));
    on("pointerup", (e) => this.onUp(e));
    on("pointercancel", (e) => this.onUp(e));
    on("mousedown", (e) => e.button === 1 && e.preventDefault()); // no Windows autoscroll
    on("auxclick", (e) => e.button === 1 && e.preventDefault());
    on("wheel", (e) => this.onWheel(e), { passive: false });
    on("keydown", (e) => this.onKey(e));
  }

  dispose() {
    for (const f of this.off) f();
  }

  get state(): CamState {
    const c = this.hooks.camera();
    return { pos: c.position.clone(), target: this.target.clone(), up: c.up.clone(), zoom: c.zoom };
  }

  apply(s: CamState) {
    const c = this.hooks.camera();
    this.target.copy(s.target);
    c.position.copy(s.pos);
    c.up.copy(s.up);
    c.lookAt(s.target);
    if (isOrtho(c)) c.zoom = s.zoom;
    this.updateClipping();
    this.hooks.changed();
  }

  /** near/far from the scene bounds. */
  updateClipping() {
    const c = this.hooks.camera();
    const b = this.hooks.bounds();
    if (b) {
      const d = c.position.distanceTo(b.center);
      const r = Math.max(b.radius, 1);
      c.near = isOrtho(c) ? d - r * 2 : Math.max(d - r * 1.05, r * 1e-4); // parallel rays may start behind the camera
      c.far = d + r * 2;
    }
    c.updateProjectionMatrix();
  }

  animateTo(end: CamState, animate = true, ms = ANIM_MS) {
    const start = this.state;
    if (!animate || sameCam(start, end)) {
      this.anim = null;
      this.apply(end);
      return;
    }
    this.anim = { a: start, b: end, t0: performance.now(), ms };
    this.hooks.changed();
  }

  get animating() {
    return this.anim !== null;
  }

  stop() {
    this.anim = null;
  }

  /** Call every frame while `animating`. */
  tick(now: number) {
    if (!this.anim) return;
    const { a, b, t0, ms } = this.anim;
    const t = (now - t0) / ms;
    if (t >= 1) {
      this.anim = null;
      this.apply(b);
    } else this.apply(interpolate(a, b, ease(t)));
  }

  private wpp(): number {
    const c = this.hooks.camera();
    return worldPerPx(this.state, this.dom.clientHeight, isOrtho(c) ? { ortho: true, halfH: c.top } : { ortho: false, fovDeg: c.fov });
  }

  /** Cursor position relative to the viewport centre (px, y down). */
  private offset(clientX: number, clientY: number): [number, number] {
    const r = this.dom.getBoundingClientRect();
    return [clientX - r.left - r.width / 2, clientY - r.top - r.height / 2];
  }

  zoomBy(factor: number, offsetPx: [number, number] = [0, 0]) {
    this.apply(zoom(this.state, factor, offsetPx, this.wpp(), isOrtho(this.hooks.camera())));
  }

  private center(): THREE.Vector3 {
    return this.hooks.bounds()?.center.clone() ?? this.target.clone();
  }

  private onDown(e: PointerEvent) {
    this.stop();
    if (e.button !== 1) return; // left/right: selection is handled by the viewport
    e.preventDefault();
    this.dom.focus();
    const now = performance.now();
    const dbl = now - this.lastMiddle.t < 350 && Math.hypot(e.clientX - this.lastMiddle.x, e.clientY - this.lastMiddle.y) < 6;
    this.lastMiddle = { t: dbl ? 0 : now, x: e.clientX, y: e.clientY };
    if (dbl) {
      this.drag = null;
      this.hooks.fit();
      return;
    }
    this.drag = e.ctrlKey ? "pan" : e.shiftKey ? "zoom" : e.altKey ? "roll" : "rotate";
    if (this.drag === "rotate") this.pivot = this.hooks.pick(e.clientX, e.clientY) ?? this.center(); // picked once
    this.last = { x: e.clientX, y: e.clientY };
    this.dom.setPointerCapture(e.pointerId);
    this.dom.style.cursor = CURSOR[this.drag];
  }

  private onMove(e: PointerEvent) {
    if (!this.drag) return;
    const dx = e.clientX - this.last.x;
    const dy = e.clientY - this.last.y;
    const prev = this.last;
    this.last = { x: e.clientX, y: e.clientY };
    const s = this.state;
    if (this.drag === "rotate") this.apply(orbit(s, this.pivot, dx * ROTATE_DEG_PER_PX, dy * ROTATE_DEG_PER_PX));
    else if (this.drag === "pan") this.apply(pan(s, dx, dy, this.wpp()));
    else if (this.drag === "zoom") this.zoomBy(Math.exp(-dy * DRAG_ZOOM_PER_PX));
    else {
      const [x0, y0] = this.offset(prev.x, prev.y);
      const [x1, y1] = this.offset(e.clientX, e.clientY);
      const deg = ((Math.atan2(y1, x1) - Math.atan2(y0, x0)) * 180) / Math.PI;
      this.apply(roll(s, ((deg + 540) % 360) - 180));
    }
  }

  private onUp(e: PointerEvent) {
    if (!this.drag || e.button !== 1) return;
    this.drag = null;
    this.dom.style.cursor = "";
    if (this.dom.hasPointerCapture(e.pointerId)) this.dom.releasePointerCapture(e.pointerId);
  }

  private onWheel(e: WheelEvent) {
    e.preventDefault();
    this.stop();
    const px = e.deltaY * (e.deltaMode === 1 ? 33 : e.deltaMode === 2 ? 100 : 1);
    const notches = Math.max(-3, Math.min(3, px / 100));
    if (!notches) return;
    // deltaY > 0 = rolling toward you = zoom in (SOLIDWORKS default)
    this.zoomBy(WHEEL_ZOOM_STEP ** notches, this.offset(e.clientX, e.clientY));
  }

  private onKey(e: KeyboardEvent) {
    const k = e.key;
    if (VIEW_KEYS[k] && !e.altKey && !e.shiftKey) {
      e.preventDefault();
      this.hooks.view(VIEW_KEYS[k]);
      return;
    }
    if (e.ctrlKey || e.metaKey) {
      const d = ({ ArrowLeft: [-KEY_PAN_PX, 0], ArrowRight: [KEY_PAN_PX, 0], ArrowUp: [0, -KEY_PAN_PX], ArrowDown: [0, KEY_PAN_PX] } as Record<string, number[]>)[k];
      if (d) {
        e.preventDefault();
        this.stop();
        this.apply(pan(this.state, d[0], d[1], this.wpp()));
      }
      return;
    }
    if (k === "f" || k === "F") {
      e.preventDefault();
      this.hooks.fit();
    } else if (k === "z" || k === "Z") {
      e.preventDefault();
      this.stop();
      this.zoomBy(e.shiftKey ? WHEEL_ZOOM_STEP : 1 / WHEEL_ZOOM_STEP);
    } else if (k.startsWith("Arrow")) {
      e.preventDefault();
      this.stop();
      const a = KEY_ROTATE_DEG;
      if (e.altKey) {
        if (k === "ArrowLeft" || k === "ArrowRight") this.apply(roll(this.state, k === "ArrowRight" ? a : -a));
        return;
      }
      const [yaw, pitch] = ({ ArrowLeft: [-a, 0], ArrowRight: [a, 0], ArrowUp: [0, -a], ArrowDown: [0, a] } as Record<string, number[]>)[k] ?? [0, 0];
      this.apply(orbit(this.state, this.center(), yaw, pitch));
    } else if (k === "Alt") {
      e.preventDefault(); // Alt must not open the browser menu while rolling
    }
  }
}
