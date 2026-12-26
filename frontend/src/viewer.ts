/** Everything of three.js, for as long as the 3D view is open. Draws only when something changed. */
import {
  AlwaysStencilFunc, AmbientLight, BackSide, Box3, BufferAttribute, BufferGeometry, CanvasTexture, Color, DecrementWrapStencilOp, DirectionalLight,
  FrontSide, GridHelper, Group, IncrementWrapStencilOp, Line, LineBasicMaterial, LineDashedMaterial, LineLoop, LineSegments, type Material,
  Matrix4, Mesh, MeshBasicMaterial, MeshStandardMaterial, NotEqualStencilFunc, OrthographicCamera, PerspectiveCamera, Plane, PlaneGeometry,
  Points, PointsMaterial, Raycaster, RepeatWrapping, ReplaceStencilOp, Scene, Sphere, SphereGeometry, Vector2, Vector3, WebGLRenderer,
} from "three";
import { type Band, makeBand } from "./band";
import { buildKey, type Solid } from "./gearMesh";
import { apart, type Drive, driveOf, poseOf, snap } from "./motion";
import { AxisTriad } from "./nav/AxisTriad";
import { type CamState, lookFrom, namedView, type ViewName } from "./nav/camera";
import { type Cam, Navigator } from "./nav/Navigator";
import { SpaceMouseLink } from "./nav/spacemouse";
import { ViewCube } from "./nav/ViewCube";
import { raycast } from "./picking";
import type { ViewState } from "./store";
import { ACCENT, colors, partColor, type ThemeName } from "./theme";
import type { Design, GearData, Kind } from "./types";

const KEY_COLOR = "#8d97a3";
const LOOP_COLOR = { belt: "#4d535b", chain: "#9aa3ad" };
const DARK_LINE = 0x2a2f36;
/** Half the height of the orthographic picture at zoom 1. */
const H0 = 100;
const FOV = 35;
/** Snapping of the measuring tool, pixels. */
const REACH = 11;

export interface Hooks {
  gpu: (state: "ok" | "lost") => void;
  pick: (part: number) => void;
  /** Turn of the input, radians. */
  angle: (a: number) => void;
  /** The gear of a train was dragged so that its axis is at x, y. */
  move: (part: number, x: number, y: number) => void;
}

/** The 3D view as a camera for a video; the window shows nothing new until `end`. */
export interface Film {
  canvas: HTMLCanvasElement;
  /** Draws one picture. `angle`: turn of the input, `around`: way of the camera around the gears, radians. */
  frame: (angle: number, around: number) => void;
  end: () => void;
}
export interface FilmOptions {
  width: number;
  height: number;
  /** Everything in the picture, else what is seen now. */
  whole: boolean;
  /** The camera will go around the gears. */
  around: boolean;
  /** On white paper, else on the background of the window. */
  white: boolean;
}

interface Body {
  part: number;
  place: number;
  group: Group;
  mesh: Mesh;
  edges: LineSegments;
  color: string;
  key: boolean;
}
type Ref = { place: number; key: boolean; local: Vector3 };

function geometry(s: Solid): [BufferGeometry, BufferGeometry] {
  const body = new BufferGeometry(), edges = new BufferGeometry();
  body.setAttribute("position", new BufferAttribute(s.positions, 3));
  body.setAttribute("normal", new BufferAttribute(s.normals, 3));
  edges.setAttribute("position", new BufferAttribute(s.lines, 3));
  return [body, edges];
}
/** Grey on white: multiplied with the colour of the gear. */
function hatch(): CanvasTexture {
  const c = document.createElement("canvas");
  c.width = c.height = 64;
  const g = c.getContext("2d")!;
  g.fillStyle = "#ffffff";
  g.fillRect(0, 0, 64, 64);
  g.strokeStyle = "#5a5a5a";
  g.lineWidth = 5;
  g.beginPath();
  for (const x of [-64, 0, 64]) { g.moveTo(x - 8, 72); g.lineTo(x + 72, -8); }
  g.stroke();
  const t = new CanvasTexture(c);
  t.wrapS = t.wrapT = RepeatWrapping;
  t.anisotropy = 4;
  return t;
}
const lineGeometry = (points: Vector3[]) => new BufferGeometry().setFromPoints(points);

export function createView(host: HTMLElement, theme: ThemeName, hooks: Hooks) {
  const renderer = new WebGLRenderer({ antialias: true, alpha: true, stencil: true }); // the background is the CSS gradient below it
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.setClearColor(0x000000, 0);
  renderer.localClippingEnabled = true;
  const dom = renderer.domElement;
  const label = document.createElement("div");
  label.className = "measure-label";
  label.hidden = true;
  host.append(dom, label);

  const scene = new Scene();
  scene.add(new AmbientLight(0xffffff, 0.9));
  const sun = new DirectionalLight(0xffffff, 2.4);
  sun.position.set(1, 2, 1.5);
  const back = new DirectionalLight(0xffffff, 0.8);
  back.position.set(-1, -0.5, -1);
  const root = new Group(), caps = new Group(), tools = new Group(), floor = new Group();
  scene.add(sun, back, root, caps, tools, floor);
  const persp = new PerspectiveCamera(FOV, 1, 0.1, 100000), ortho = new OrthographicCamera(-H0, H0, H0, -H0, 0.1, 100000);
  let camera: Cam = persp;
  persp.position.set(60, 50, 90);
  const cube = new ViewCube(theme), triad = new AxisTriad();

  let view: ViewState | null = null;
  let design: Design | null = null;
  let kind: Kind = "single";
  let active = 1;
  let hidden: number[] = [];
  let bodies: Body[] = [];
  let band: Band | null = null; // belt or chain
  let shapes: BufferGeometry[] = []; // of the circles and keys
  let meshes = new Map<Solid, [BufferGeometry, BufferGeometry]>(); // shared by the places of a part, kept while the gear stays the same
  let mats: Material[] = [];
  let turning = false;
  let angle = 0; // of the input
  let last = 0;
  let queued = 0;
  let filming = false;
  let dark = theme === "dark";
  const plane = new Plane(new Vector3(1, 0, 0), 0);
  let clip: Plane[] = [];
  const lines = hatch();

  // --- frames ---------------------------------------------------------------------------------------

  const offset = (place: number) => apart(design!, kind, place).multiplyScalar(view?.explode ?? 0);
  const pose = () => {
    if (!design) return;
    const d = design;
    for (const b of bodies) {
      b.group.matrix.copy(poseOf(d.placed[b.place], angle, offset(b.place)));
      // the key comes out of the bore when the set is pulled apart
      if (b.key && view?.explode) b.group.matrix.multiply(new Matrix4().makeTranslation(0, 0, -view.explode * 1.5 * d.gears[b.part - 1].key!.length));
    }
    band?.move(angle);
    root.updateMatrixWorld(true);
    drawMeasure();
    hooks.angle(angle);
  };
  const draw = () => {
    renderer.autoClear = true;
    renderer.render(scene, camera);
    renderer.autoClear = false; // cube and triad are drawn over it
    cube.render(renderer, camera);
    triad.render(renderer, camera);
    placeLabel();
  };
  const render = () => {
    if (filming) return;
    queued ||= requestAnimationFrame((now) => {
      queued = 0;
      if (turning && design && !drag) {
        const step = (2 * Math.PI) / design.gears[0].teeth;
        angle += step * (view?.speed ?? 1) * Math.min((now - (last || now)) / 1000, 0.1);
        // the rack starts again after one tooth, where the picture is the same
        if (design.placed.some((p) => p.slide)) angle %= step;
        last = now;
        pose();
      }
      nav.tick(now);
      draw();
      tellMouse();
      if (nav.animating || turning) render();
    });
  };

  // --- what is where --------------------------------------------------------------------------------

  const shown = () => bodies.filter((b) => b.group.visible);
  let box: Box3 | null = null; // of what is visible; null: has to be computed
  const bounds = (): Sphere | null => {
    if (!box) {
      box = new Box3();
      root.updateMatrixWorld(true);
      for (const b of shown()) box.expandByObject(b.mesh);
      if (band?.group.visible) box.union(new Box3(new Vector3().fromArray(band.box), new Vector3().fromArray(band.box, 3)));
    }
    return box.isEmpty() ? null : box.getBoundingSphere(new Sphere());
  };
  const ray = new Raycaster();
  const aim = (x: number, y: number) => {
    const r = dom.getBoundingClientRect();
    ray.setFromCamera(new Vector2(((x - r.left) / r.width) * 2 - 1, -((y - r.top) / r.height) * 2 + 1), camera);
    return ray;
  };
  const hitOf = (r: Raycaster): { body: Body; point: Vector3 } | null => {
    const hit = r.intersectObjects(shown().map((b) => b.mesh), false)
      .find((h) => !clip.length || plane.distanceToPoint(h.point) > -1e-6);
    return hit ? { body: bodies.find((b) => b.mesh === hit.object)!, point: hit.point } : null;
  };
  const hitAt = (x: number, y: number) => hitOf(aim(x, y));
  /** Pixels in the window. */
  const toScreen = (p: Vector3): Vector2 => {
    const r = dom.getBoundingClientRect(), v = p.clone().project(camera);
    return new Vector2(r.left + ((v.x + 1) / 2) * r.width, r.top + ((1 - v.y) / 2) * r.height);
  };

  // --- camera ---------------------------------------------------------------------------------------

  const tan = Math.tan((FOV / 2) * (Math.PI / 180));
  // Fit: looking along the current direction, with the sphere around everything visible in the picture
  const fitState = (dir = camera.position.clone().sub(nav.target).normalize(), up = camera.up.clone(), aspect = persp.aspect): CamState | null => {
    const b = bounds();
    if (!b) return null;
    const radius = Math.max(b.radius, 1e-3), half = Math.atan(tan * Math.min(1, aspect)); // the narrower one
    const d = (radius / Math.sin(half)) * 1.02;
    const zoom = camera === ortho ? (H0 * Math.min(1, aspect)) / (radius * 1.04) : 1;
    return { pos: b.center.clone().addScaledVector(dir, d), target: b.center.clone(), up, zoom };
  };
  const fit = (animate = true) => {
    const end = fitState();
    if (end) nav.animateTo(end, animate);
  };
  const look = (name: ViewName) => {
    const [dir, up] = namedView(name);
    nav.animateTo(fitState(dir, up) ?? lookFrom(nav.state, dir, up));
  };
  const nav = new Navigator(dom, {
    camera: () => camera, pick: (x, y) => hitAt(x, y)?.point.clone() ?? null, bounds, fit: () => fit(), view: look, changed: render,
  });
  nav.apply({ pos: camera.position.clone(), target: new Vector3(), up: camera.up.clone(), zoom: 1 });

  /** The other camera shows the same picture. */
  const project = (to: Cam) => {
    if (camera === to) return;
    nav.stop();
    const s = nav.state, dir = s.pos.clone().sub(s.target).normalize();
    const next = to === ortho
      ? { ...s, zoom: H0 / Math.max(s.pos.distanceTo(s.target) * tan, 1e-6) }
      : { ...s, pos: s.target.clone().addScaledVector(dir, H0 / s.zoom / tan), zoom: 1 };
    camera = to;
    nav.apply(next);
  };
  const setAspect = (aspect: number) => {
    persp.aspect = aspect;
    Object.assign(ortho, { left: -H0 * aspect, right: H0 * aspect });
    persp.updateProjectionMatrix();
    ortho.updateProjectionMatrix();
  };
  const resize = () => {
    const { clientWidth: w, clientHeight: h } = host;
    if (!w || !h || filming) return;
    renderer.setSize(w, h);
    setAspect(w / h);
    draw(); // at once: a resized canvas is empty until it is drawn again
  };

  // --- appearance -----------------------------------------------------------------------------------

  const colorOf = (part: number) => design!.gears[part - 1].color || partColor(part, dark ? "dark" : "light");
  const ink = () => (view?.style === "hidden" || view?.style === "wire" ? new Color(colors(dark ? "dark" : "light").text) : new Color(DARK_LINE));

  function look3d(): void {
    if (!view) return;
    const { style, others, circles } = view;
    clip = view.section ? [plane] : [];
    const paint = (m: MeshStandardMaterial, l: LineBasicMaterial, color: string, ghost: boolean) => {
      if (m.transparent !== ghost) m.needsUpdate = true;
      m.color.set(color);
      m.transparent = ghost;
      m.opacity = ghost ? 0.16 : 1;
      m.colorWrite = style === "edges" || style === "shaded";
      m.depthWrite = style !== "wire" && !ghost;
      m.clippingPlanes = clip;
      l.color.copy(ink());
      l.transparent = ghost;
      l.opacity = ghost ? 0.25 : 1;
      l.clippingPlanes = clip;
    };
    if (band) {
      band.group.visible = !hidden.includes(0);
      band.lines.visible = style !== "shaded";
      paint(band.material, band.ink, LOOP_COLOR[design!.loop!.kind], others);
    }
    for (const b of bodies) {
      b.group.visible = !hidden.includes(b.part);
      paint(b.mesh.material as MeshStandardMaterial, b.edges.material as LineBasicMaterial, b.color, others && b.part !== active);
      b.edges.visible = style !== "shaded";
      for (const c of b.group.children) if (c.userData.circle) c.visible = circles;
    }
  }

  /** Lids on the cut bodies: what is behind the plane is counted in the stencil buffer (three.js example "clipping stencil"). */
  function makeCaps(): void {
    clearCaps();
    if (!view?.section || !design) return;
    const b = bounds();
    if (!b) return;
    const axis = "xyz".indexOf(view.section);
    const normal = new Vector3().setComponent(axis, view.flip ? 1 : -1);
    const lo = box!.min.getComponent(axis), hi = box!.max.getComponent(axis);
    // never exactly on a face of a gear, nor beside everything
    const at = lo + (hi - lo) * Math.min(0.9999, Math.max(0.0001, view.cut)) + (hi - lo) * 1e-5;
    plane.setFromNormalAndCoplanarPoint(normal, new Vector3().setComponent(axis, at));
    const size = b.radius * 4;
    lines.repeat.set(110, 110);
    bodies.forEach((body, i) => {
      if (!body.group.visible) return;
      const order = 10 + i;
      for (const [side, op] of [[BackSide, IncrementWrapStencilOp], [FrontSide, DecrementWrapStencilOp]] as const) {
        const m = new MeshBasicMaterial({
          side, clippingPlanes: [plane], depthWrite: false, depthTest: false, colorWrite: false, stencilWrite: true, stencilFunc: AlwaysStencilFunc,
          stencilFail: op, stencilZFail: op, stencilZPass: op,
        });
        const mesh = new Mesh(body.mesh.geometry, m);
        mesh.matrixAutoUpdate = false;
        mesh.matrix = body.group.matrix; // the same object: follows the gear
        mesh.renderOrder = order;
        caps.add(mesh);
      }
      const ghost = view!.others && body.part !== active;
      const lid = new Mesh(new PlaneGeometry(size, size), new MeshBasicMaterial({
        color: new Color(body.color).multiplyScalar(0.8), map: lines, stencilWrite: true, stencilRef: 0, stencilFunc: NotEqualStencilFunc,
        stencilFail: ReplaceStencilOp, stencilZFail: ReplaceStencilOp, stencilZPass: ReplaceStencilOp, side: 2, colorWrite: !ghost, depthWrite: !ghost,
      }));
      lid.position.copy(b.center).addScaledVector(normal, -plane.distanceToPoint(b.center));
      lid.lookAt(lid.position.clone().add(normal));
      lid.renderOrder = order + 0.5;
      lid.onAfterRender = (r) => r.clearStencil();
      lid.userData.own = true;
      caps.add(lid);
    });
  }
  const clearCaps = () => {
    for (const c of caps.children as Mesh[]) {
      if (c.userData.own) c.geometry.dispose();
      (c.material as Material).dispose();
    }
    caps.clear();
  };

  function makeFloor(): void {
    for (const c of floor.children as GridHelper[]) c.dispose();
    floor.clear();
    const b = view?.grid ? bounds() : null;
    if (!b) return;
    const raw = (b.radius * 3) / 20, ten = 10 ** Math.floor(Math.log10(raw));
    const cell = ([1, 2, 5, 10].find((k) => k * ten >= raw) ?? 10) * ten;
    const c = colors(dark ? "dark" : "light");
    const grid = new GridHelper(cell * 24, 24, c.muted, c.grid);
    grid.position.set(Math.round(b.center.x / cell) * cell, box!.min.y - b.radius * 0.02, Math.round(b.center.z / cell) * cell);
    floor.add(grid);
  }

  /** Pitch circle, base circle and axis; for a rack its pitch line. */
  function reference(g: GearData, group: Group): void {
    const line = (points: Vector3[], color: number, closed: boolean, dashed = false) => {
      const material = dashed ? new LineDashedMaterial({ color, depthTest: false, dashSize: g.width / 6, gapSize: g.width / 14 }) : new LineBasicMaterial({ color, depthTest: false });
      mats.push(material);
      const shape = lineGeometry(points);
      shapes.push(shape);
      const o = new (closed ? LineLoop : Line)(shape, material);
      if (dashed) o.computeLineDistances();
      o.renderOrder = 60;
      o.userData.circle = true;
      group.add(o);
    };
    const round = (r: number, z: number) => Array.from({ length: 128 }, (_, i) => new Vector3(r * Math.cos((i * Math.PI) / 64), r * Math.sin((i * Math.PI) / 64), z));
    const heights = g.bevel ? [0] : [0, g.width];
    if (g.shape === "rack") {
      const xs = g.outer.filter((_, i) => i % 2 === 0);
      for (const z of heights) line([Math.min(...xs), Math.max(...xs)].map((x) => new Vector3(x + g.twist * z, 0, z)), 0x3f9bff, false);
      return;
    }
    for (const z of heights) {
      if (g.circles.d) line(round(g.circles.d, z), 0x3f9bff, true);
      if (g.circles.db) line(round(g.circles.db, z), 0x35b36b, true);
    }
    const end = g.width * 0.35, top = g.bevel ? g.bevel.inner_front[1] : g.width;
    line([new Vector3(0, 0, -end - (g.bevel ? (g.hub?.length ?? 0) : 0)), new Vector3(0, 0, top + end)], 0xe0524d, false, true);
  }

  // --- SpaceMouse (Vulcan Instruct, nav/spacemouse.ts) ----------------------------------------------

  const pivot = new Mesh(new SphereGeometry(1, 16, 12), new MeshBasicMaterial({ color: ACCENT, depthTest: false, transparent: true, opacity: 0.85 }));
  pivot.visible = false;
  pivot.renderOrder = 95;
  tools.add(pivot);
  const space = new SpaceMouseLink({
    view: () => {
      const s = nav.state;
      bounds();
      return {
        pos: s.pos.toArray(), target: s.target.toArray(), up: s.up.toArray(), zoom: s.zoom, projection: camera === ortho ? "ortho" : "persp",
        fov: FOV, aspect: persp.aspect, near: camera.near, far: camera.far, orthoH0: H0,
        bounds: box && !box.isEmpty() ? [box.min.toArray(), box.max.toArray()] : null,
      };
    },
    apply: (c) => {
      nav.stop();
      nav.apply({ pos: new Vector3(...c.pos), target: new Vector3(...c.target), up: new Vector3(...c.up), zoom: c.zoom });
    },
    hit: (from, way) => {
      const dir = new Vector3(...way);
      return dir.lengthSq() ? hitOf(new Raycaster(new Vector3(...from), dir.normalize()))?.point.toArray() ?? null : null;
    },
    pivot: (visible, at) => {
      pivot.visible = visible && !!at;
      if (at) pivot.position.set(...at);
      pivot.scale.setScalar((bounds()?.radius ?? 100) * 0.012);
      render();
    },
  });
  // The driver has to know where the camera came to rest too: once more a moment after the last picture
  let telling: ReturnType<typeof setTimeout> | undefined;
  const tellMouse = () => {
    space.tick(performance.now());
    clearTimeout(telling);
    telling = setTimeout(() => space.tick(performance.now()), 80);
  };
  window.addEventListener("pywebviewready", tellMouse);

  // --- measuring ------------------------------------------------------------------------------------

  let picked: Ref[] = [];
  const inkOver = { depthTest: false, transparent: true };
  const ruler = new Line(new BufferGeometry(), new LineBasicMaterial({ color: 0xff5a36, ...inkOver }));
  const dots = new Points(new BufferGeometry(), new PointsMaterial({ color: 0xff5a36, size: 9, sizeAttenuation: false, ...inkOver }));
  const hover = new Points(new BufferGeometry(), new PointsMaterial({ color: 0x35b36b, size: 9, sizeAttenuation: false, ...inkOver }));
  for (const o of [ruler, dots, hover]) {
    o.renderOrder = 90;
    o.frustumCulled = false;
    o.visible = false;
    tools.add(o);
  }
  const bodyOf = (r: Ref) => bodies.find((b) => b.place === r.place && b.key === r.key);
  const worldOf = (r: Ref) => r.local.clone().applyMatrix4(bodyOf(r)!.group.matrix);
  const refAt = (x: number, y: number): Ref | null => {
    const hit = hitAt(x, y);
    if (!hit) return null;
    const p = toScreen(hit.point), q = toScreen(hit.point.clone().add(new Vector3(1, 0, 0).applyQuaternion(camera.quaternion)));
    const local = hit.point.clone().applyMatrix4(hit.body.group.matrix.clone().invert());
    const near = snap(hit.body.edges.geometry.getAttribute("position").array, local, REACH / Math.max(p.distanceTo(q), 1e-6));
    return { place: hit.body.place, key: hit.body.key, local: near.point };
  };
  function drawMeasure(): void {
    picked = picked.filter(bodyOf);
    const points = picked.map(worldOf);
    dots.visible = points.length > 0;
    ruler.visible = points.length === 2;
    if (points.length) dots.geometry.setFromPoints([points[0], points.at(-1)!]); // always two: the buffer cannot grow
    if (points.length === 2) ruler.geometry.setFromPoints(points);
    if (!points.length) label.hidden = true;
  }
  const placeLabel = () => {
    label.hidden = picked.length < 2;
    if (label.hidden) return;
    const [a, b] = picked.map(worldOf);
    const d = b.clone().sub(a), r = dom.getBoundingClientRect(), s = toScreen(a.clone().add(b).multiplyScalar(0.5));
    const mm = (v: number) => Math.abs(v).toFixed(3);
    label.textContent = `${d.length().toFixed(3)} mm  ·  ΔX ${mm(d.x)}  ΔY ${mm(d.y)}  ΔZ ${mm(d.z)}`;
    label.style.transform = `translate(${Math.round(s.x - r.left + 10)}px, ${Math.round(s.y - r.top - 26)}px)`;
  };
  const clearMeasure = () => {
    picked = [];
    hover.visible = false;
    drawMeasure();
    render();
  };

  // --- mouse ----------------------------------------------------------------------------------------
  // The left button chooses a gear, turns or moves it, or turns to a side of the view cube; it never moves the camera

  type Drag =
    | { how: "turn"; center: Vector2; sign: number; rate: number; from: number }
    | { how: "push"; pixels: Vector2; rate: number; x: number; y: number }
    | { how: "move"; body: Body; plane: Plane; grab: Vector3 };
  let down: { x: number; y: number; cube: boolean; hit: { body: Body; point: Vector3 } | null } | null = null;
  let drag: Drag | null = null;

  function startDrag(): Drag | null {
    if (!down?.hit || !design || view?.tool === "measure") return null;
    const { body, point } = down.hit;
    const p = design.placed[body.place];
    if (view?.tool === "move") {
      if (kind !== "train") return null;
      const at = new Vector3(...p.at);
      return { how: "move", body, plane: new Plane(new Vector3(0, 0, 1), -point.z), grab: at.sub(point) };
    }
    const d: Drive | null = driveOf(p, angle);
    if (!d) return null;
    const along = (at: Vector3, way: Vector3): Vector2 => { // pixels per mm
      const e = Math.max(bounds()?.radius ?? 1, 1e-3) * 1e-3;
      return toScreen(at.clone().addScaledVector(way, e)).sub(toScreen(at)).divideScalar(e);
    };
    if ("along" in d) return { how: "push", pixels: along(point, d.along), rate: d.rate, x: down.x, y: down.y };
    const center = d.center.add(offset(body.place));
    const toCamera = camera === ortho ? new Vector3(0, 0, 1).applyQuaternion(camera.quaternion) : camera.position.clone().sub(center).normalize();
    const facing = d.axis.dot(toCamera);
    if (Math.abs(facing) > 0.35) {
      const c = toScreen(center);
      return { how: "turn", center: c, sign: Math.sign(facing), rate: d.rate, from: Math.atan2(c.y - down.y, down.x - c.x) };
    }
    // seen from the side: the front of the gear follows the mouse
    const radius = Math.max(point.clone().sub(center).projectOnPlane(d.axis).length(), 1e-3);
    const front = toCamera.projectOnPlane(d.axis).normalize().multiplyScalar(radius);
    return { how: "push", pixels: along(center.clone().add(front), d.axis.clone().cross(front)), rate: d.rate, x: down.x, y: down.y };
  }
  function doDrag(d: Drag, e: PointerEvent): void {
    if (d.how === "turn") {
      const now = Math.atan2(d.center.y - e.clientY, e.clientX - d.center.x);
      const by = now - d.from;
      angle += ((by - 2 * Math.PI * Math.round(by / (2 * Math.PI))) * d.sign) / d.rate;
      d.from = now;
    } else if (d.how === "push") {
      const by = new Vector2(e.clientX - d.x, e.clientY - d.y).dot(d.pixels) / Math.max(d.pixels.lengthSq(), 1e-9);
      angle += by / d.rate;
      [d.x, d.y] = [e.clientX, e.clientY];
    } else {
      const p = aim(e.clientX, e.clientY).ray.intersectPlane(d.plane, new Vector3());
      if (p) hooks.move(d.body.part, p.x + d.grab.x, p.y + d.grab.y);
      return;
    }
    pose();
    render();
  }

  const onDown = (e: PointerEvent) => {
    if (e.button !== 0) return;
    dom.focus();
    const onCube = cube.inside(dom, e.clientX, e.clientY);
    if (onCube) cube.press(cube.regionAt(dom, e.clientX, e.clientY));
    down = { x: e.clientX, y: e.clientY, cube: onCube, hit: onCube ? null : hitAt(e.clientX, e.clientY) };
    dom.setPointerCapture(e.pointerId);
  };
  const onUp = (e: PointerEvent) => {
    if (e.button !== 0 || !down) return;
    if (latest) moveTo(latest); // the last piece of a drag
    const from = down;
    down = null;
    if (dom.hasPointerCapture(e.pointerId)) dom.releasePointerCapture(e.pointerId);
    if (drag) {
      drag = null;
      last = 0;
      dom.style.cursor = "";
      box = null; // the train may have another size now
      return;
    }
    if (from.cube) {
      const to = cube.release(cube.regionAt(dom, e.clientX, e.clientY), camera);
      if (to) nav.animateTo(lookFrom(nav.state, to[0], to[1]));
      return;
    }
    if (Math.hypot(e.clientX - from.x, e.clientY - from.y) > 4) return;
    if (view?.tool === "measure") {
      const ref = refAt(e.clientX, e.clientY);
      if (ref) picked = picked.length === 2 ? [ref] : [...picked, ref];
      drawMeasure();
      render();
    } else if (from.hit) hooks.pick(from.hit.body.part);
  };
  let moved = 0, latest: PointerEvent | null = null;
  /** Once per picture is enough: a mouse sends up to 1000 moves a second. */
  const onMove = (e: PointerEvent) => {
    latest = e;
    moved ||= requestAnimationFrame(() => {
      moved = 0;
      if (latest) moveTo(latest);
    });
  };
  const moveTo = (e: PointerEvent) => {
    latest = null;
    if (down && !down.cube && e.buttons & 1) {
      if (!drag && Math.hypot(e.clientX - down.x, e.clientY - down.y) > 4) {
        drag = startDrag();
        if (drag) dom.style.cursor = "grabbing";
        else down.hit = null;
      }
      if (drag) doDrag(drag, e);
      return;
    }
    if (e.buttons) return;
    const region = cube.regionAt(dom, e.clientX, e.clientY);
    if (cube.setHover(region)) render();
    const hit = region || turning ? null : view?.tool === "measure" ? refAt(e.clientX, e.clientY) : hitAt(e.clientX, e.clientY);
    const movable = hit && "body" in hit && design && (view?.tool === "move" ? kind === "train" : driveOf(design.placed[hit.body.place], angle));
    dom.style.cursor = region ? "pointer" : view?.tool === "measure" ? "crosshair" : movable ? "grab" : "";
    const mark = hit && "local" in hit ? worldOf(hit) : null;
    if (mark) hover.geometry.setFromPoints([mark]);
    if (mark || hover.visible) {
      hover.visible = !!mark;
      render();
    }
  };
  const onLeave = () => {
    latest = null;
    const seen = hover.visible;
    hover.visible = false;
    if (cube.setHover(null) || seen) render();
  };

  // Driver reset (update, hang, out of memory): three.js uploads everything again after "restored"
  const onLost = () => hooks.gpu("lost");
  const onRestored = () => { hooks.gpu("ok"); render(); };
  const events: [string, (e: never) => void][] = [
    ["pointerdown", onDown], ["pointerup", onUp], ["pointercancel", onUp], ["pointermove", onMove], ["pointerleave", onLeave],
    ["webglcontextlost", onLost], ["webglcontextrestored", onRestored],
  ];
  for (const [name, fn] of events) dom.addEventListener(name, fn as EventListener);
  const observer = new ResizeObserver(resize);
  observer.observe(host);
  resize();

  const clear = () => {
    clearCaps();
    for (const x of [...shapes, ...mats]) x.dispose();
    shapes = [];
    mats = [];
    bodies = [];
    band?.dispose();
    band = null;
    root.clear();
  };
  /** After every change of what is seen. */
  const refresh = () => {
    box = null;
    look3d();
    pose();
    makeCaps();
    makeFloor();
    nav.updateClipping();
    render();
  };
  let fitted = { doc: "", kind: "", radius: 0 };

  return {
    fit,
    view: look,
    clearMeasure,
    /** `built`: the body of every gear (meshes.ts). */
    fill(d: Design, doc: string, k: Kind, built: Solid[]) {
      clear();
      design = d;
      kind = k;
      const make = (s: Solid) => {
        const made = geometry(s);
        shapes.push(...made);
        return made;
      };
      const used = new Map(built.map((s) => [s, meshes.get(s) ?? geometry(s)] as const));
      for (const [s, old] of meshes) if (!used.has(s)) for (const g of old) g.dispose();
      meshes = used;
      const solids = d.gears.map((g, i) => ({ gear: used.get(built[i])!, key: g.key ? make(buildKey(g.key)) : null }));
      d.placed.forEach((p, place) => {
        const g = d.gears[p.part - 1], made = solids[p.part - 1];
        for (const [key, shape] of [[false, made.gear], [true, made.key]] as const) {
          if (!shape) continue;
          const surface = new MeshStandardMaterial({ metalness: 0.15, roughness: 0.55, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 8 });
          const line = new LineBasicMaterial();
          mats.push(surface, line);
          const group = new Group(), mesh = new Mesh(shape[0], surface), edges = new LineSegments(shape[1], line);
          group.matrixAutoUpdate = false;
          mesh.raycast = raycast;
          group.add(mesh, edges);
          root.add(group);
          bodies.push({ part: p.part, place, group, mesh, edges, color: key ? KEY_COLOR : colorOf(p.part), key });
          if (!key) reference(g, group);
        }
      });
      if (d.loop) {
        band = makeBand(d.loop);
        root.add(band.group);
      }
      // a drag that goes on holds the new body
      if (drag?.how === "move") drag.body = bodies.find((b) => b.part === (drag as { body: Body }).body.part) ?? drag.body;
      refresh();
      const radius = bounds()?.radius ?? 0;
      const shape = k + d.gears.map((g) => g.shape).join();
      const change = radius / (fitted.radius || 1);
      if (radius && !drag && (fitted.doc !== doc || fitted.kind !== shape || change > 1.2 || change < 0.6)) {
        // bevel gears are looked at from the side of their teeth
        const from = k === "bevel" ? new Vector3(-0.8, 0.55, 1) : new Vector3(0.45, 0.4, 1);
        if (fitted.kind.startsWith("bevel") !== (k === "bevel") || fitted.doc === "") nav.animateTo(fitState(from.normalize(), new Vector3(0, 1, 0))!, fitted.doc !== "");
        else fit();
        if (fitted.doc !== doc) angle = 0;
        fitted = { doc, kind: shape, radius };
        pose();
      }
    },
    set(v: ViewState, part: number, off: number[]) {
      const before = view;
      view = v;
      active = part;
      hidden = off;
      project(v.projection === "ortho" ? ortho : persp);
      if (v.tool !== "measure" && before?.tool === "measure") clearMeasure();
      refresh();
    },
    turn(on: boolean) {
      turning = on;
      last = 0;
      render();
    },
    setAngle(degrees: number) {
      angle = (degrees * Math.PI) / 180;
      pose();
      render();
    },
    setTheme(name: ThemeName) {
      dark = name === "dark";
      cube.setTheme(name);
      for (const b of bodies) if (!b.key) b.color = colorOf(b.part);
      refresh();
    },
    picture(whole: boolean): string {
      const wide = whole ? 1600 : 2 * host.clientWidth, high = whole ? 1000 : 2 * host.clientHeight;
      const before = nav.state, ratio = renderer.getPixelRatio(), wasDark = dark;
      dark = false; // on white paper
      floor.visible = !whole;
      renderer.setPixelRatio(1);
      renderer.setSize(wide, high, false);
      renderer.setClearColor(0xffffff, 1);
      setAspect(wide / high);
      if (whole) nav.apply(fitState(undefined, undefined, wide / high) ?? before);
      look3d();
      renderer.autoClear = true;
      renderer.render(scene, camera);
      const url = dom.toDataURL("image/png");
      dark = wasDark;
      floor.visible = true;
      renderer.setPixelRatio(ratio);
      renderer.setClearColor(0x000000, 0);
      look3d();
      if (whole) nav.apply(before);
      resize();
      return url;
    },
    film({ width, height, whole, around, white }: FilmOptions): Film {
      const canvas = document.createElement("canvas"); // the background is not a part of the 3D picture
      canvas.width = width;
      canvas.height = height;
      const paper = canvas.getContext("2d", { alpha: false, willReadFrequently: true })!;
      const before = nav.state, ratio = renderer.getPixelRatio(), wasDark = dark, wasAt = angle;
      filming = true;
      cancelAnimationFrame(queued);
      queued = 0;
      nav.stop();
      if (white) dark = false;
      tools.visible = false;
      renderer.setPixelRatio(1);
      renderer.setSize(width, height, false);
      setAspect(width / height);
      let start = (whole && fitState(undefined, undefined, width / height)) || before;
      look3d();
      const c = colors(dark ? "dark" : "light"), back = paper.createLinearGradient(0, 0, 0, height);
      back.addColorStop(0, white ? "#ffffff" : c.view_top);
      back.addColorStop(1, white ? "#ffffff" : c.view_bottom);
      const step = design ? (2 * Math.PI) / design.gears[0].teeth : 1;
      const slides = !!design?.placed.some((p) => p.slide);
      const shoot = (at: number, way: number) => {
        angle = slides ? at % step : at; // a rack starts again after one tooth
        pose();
        nav.apply({ ...start, pos: start.pos.clone().sub(start.target).applyAxisAngle(start.up.clone().normalize(), way).add(start.target) });
        renderer.autoClear = true;
        renderer.render(scene, camera);
      };
      /** The sphere of `fitState` leaves much room around flat sets: closer, by what small test pictures show. */
      const closer = () => {
        const small = document.createElement("canvas"), pen = small.getContext("2d", { willReadFrequently: true })!;
        const w = (small.width = 192), h = (small.height = Math.round((192 * height) / width));
        let [left, right, top, bottom] = [w, 0, h, 0];
        for (let k = 0; k < 8; k++) {
          shoot((k * Math.PI) / 4, around ? (k * Math.PI) / 4 : 0);
          pen.clearRect(0, 0, w, h);
          pen.drawImage(dom, 0, 0, w, h);
          const { data } = pen.getImageData(0, 0, w, h);
          for (let i = 3; i < data.length; i += 4) if (data[i] > 8) {
            const x = (i >> 2) % w, y = Math.floor((i >> 2) / w);
            left = Math.min(left, x); right = Math.max(right, x + 1); top = Math.min(top, y); bottom = Math.max(bottom, y + 1);
          }
        }
        if (right <= left) return;
        const x = left + right - w, y = h - top - bottom; // twice the way from the middle of the picture to that of the gears
        const used = around ? Math.max(Math.max(w - 2 * left, 2 * right - w) / w, Math.max(h - 2 * top, 2 * bottom - h) / h) : Math.max((right - left) / w, (bottom - top) / h);
        const dir = start.pos.clone().sub(start.target), k = used / 0.88;
        const tall = camera === ortho ? (2 * H0) / start.zoom : 2 * tan * dir.length(); // height of the picture in mm
        const move = around ? new Vector3() : new Vector3(1, 0, 0).applyQuaternion(camera.quaternion).multiplyScalar(((x / 2) * tall) / h)
          .add(new Vector3(0, 1, 0).applyQuaternion(camera.quaternion).multiplyScalar(((y / 2) * tall) / h));
        const target = start.target.clone().add(move);
        start = camera === ortho ? { ...start, target, pos: target.clone().add(dir), zoom: start.zoom / k }
          : { ...start, target, pos: target.clone().addScaledVector(dir, k) };
      };
      if (whole) {
        floor.visible = false;
        closer();
        closer(); // nearer by, the perspective is another one
      }
      return {
        canvas,
        frame(at, way) {
          shoot(at, way);
          paper.fillStyle = back;
          paper.fillRect(0, 0, width, height);
          paper.drawImage(dom, 0, 0);
        },
        end() {
          if (!filming) return;
          filming = false;
          dark = wasDark;
          tools.visible = floor.visible = true;
          angle = wasAt;
          last = 0;
          renderer.setPixelRatio(ratio);
          resize();
          nav.apply(before);
          refresh();
        },
      };
    },
    dispose() {
      cancelAnimationFrame(queued);
      turning = false;
      clearTimeout(telling);
      window.removeEventListener("pywebviewready", tellMouse);
      space.dispose();
      observer.disconnect();
      nav.dispose();
      for (const [name, fn] of events) dom.removeEventListener(name, fn as EventListener);
      cancelAnimationFrame(moved);
      clear();
      for (const g of [...meshes.values()].flat()) g.dispose();
      for (const o of [ruler, dots, hover, pivot]) { o.geometry.dispose(); o.material.dispose(); }
      for (const c of floor.children as GridHelper[]) c.dispose();
      lines.dispose();
      triad.dispose();
      renderer.dispose();
      renderer.forceContextLoss(); // its GPU memory now, not at some garbage collection
      dom.remove();
      label.remove();
    },
  };
}
