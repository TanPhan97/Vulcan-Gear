import * as THREE from "three";
import { viewFaces } from "./camera";
import { BAND, clickView, rayBox, regionKey, regionOf } from "./cubeMath";
import { THEMES, type ThemeName } from "../theme";

const SIZE = 104;
const MARGIN_RIGHT = 8;
const MARGIN_TOP = 8;

/** Face label drawn on a transparent canvas so face/label colours follow the theme tokens. */
function drawLabel(cv: HTMLCanvasElement, text: string, color: string) {
  // willReadFrequently keeps the canvas in RAM: one on the GPU is blank after a driver reset
  const g = cv.getContext("2d", { willReadFrequently: true });
  if (!g) return;
  g.clearRect(0, 0, cv.width, cv.height);
  g.fillStyle = color;
  g.font = `bold ${text.length > 5 ? 24 : 28}px Segoe UI, Arial`;
  g.textAlign = "center";
  g.textBaseline = "middle";
  g.fillText(text, 64, 66);
}

export class ViewCube {
  readonly scene = new THREE.Scene();
  readonly camera = new THREE.OrthographicCamera(-1.9, 1.9, 1.9, -1.9, 0.1, 20);
  visible = true;
  private cells: {
    mesh: THREE.Mesh<THREE.PlaneGeometry, THREE.MeshBasicMaterial>;
    key: string;
    face: boolean;
  }[] = [];
  private labels: { text: string; canvas: HTMLCanvasElement; tex: THREE.CanvasTexture }[] = [];
  private edgeMat = new THREE.LineBasicMaterial();
  private faceColor = new THREE.Color();
  private bandColor = new THREE.Color();
  private hoverColor = new THREE.Color();
  private hover: string | null = null;
  private pressed: string | null = null;

  constructor(theme: ThemeName = "dark") {
    const cuts = [-1, -1 + BAND, 1 - BAND, 1];
    for (const [label, [n, r, u]] of Object.entries(viewFaces())) {
      for (let i = 0; i < 3; i++)
        for (let j = 0; j < 3; j++) {
          const w = cuts[i + 1] - cuts[i];
          const h = cuts[j + 1] - cuts[j];
          const cr = (cuts[i] + cuts[i + 1]) / 2;
          const cu = (cuts[j] + cuts[j + 1]) / 2;
          const center = i === 1 && j === 1;
          const mat = new THREE.MeshBasicMaterial();
          const mesh = new THREE.Mesh(new THREE.PlaneGeometry(w, h), mat);
          mesh.matrixAutoUpdate = false;
          mesh.matrix
            .makeBasis(r, u, n)
            .setPosition(n.clone().add(r.clone().multiplyScalar(cr)).add(u.clone().multiplyScalar(cu)));
          const region = n
            .clone()
            .add(r.clone().multiplyScalar(Math.sign(Math.round(cr * 10))))
            .add(u.clone().multiplyScalar(Math.sign(Math.round(cu * 10))));
          this.scene.add(mesh);
          this.cells.push({ mesh, key: regionKey(region), face: center });
          if (center) {
            const canvas = document.createElement("canvas");
            canvas.width = canvas.height = 128;
            const tex = new THREE.CanvasTexture(canvas);
            tex.colorSpace = THREE.SRGBColorSpace;
            const lbl = new THREE.Mesh(
              new THREE.PlaneGeometry(w, h),
              new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false }),
            );
            lbl.matrixAutoUpdate = false;
            lbl.matrix.copy(mesh.matrix).setPosition(n.clone().multiplyScalar(1.002));
            this.scene.add(lbl);
            this.labels.push({ text: label, canvas, tex });
          }
        }
    }
    const edges = new THREE.LineSegments(
      new THREE.EdgesGeometry(new THREE.BoxGeometry(2.004, 2.004, 2.004)),
      this.edgeMat,
    );
    this.scene.add(edges);
    this.setTheme(theme);
  }

  /** Recolour faces (`cube_face`), edge/corner bands + outline (`cube_edge`), labels (`cube_label`). */
  setTheme(theme: ThemeName) {
    const c = THEMES[theme] ?? THEMES.dark;
    this.faceColor.set(c.cube_face);
    this.bandColor.set(c.cube_edge);
    this.hoverColor.set(c.accent);
    this.edgeMat.color.set(c.cube_edge).offsetHSL(0, 0, theme === "dark" ? -0.06 : -0.12);
    for (const l of this.labels) {
      drawLabel(l.canvas, l.text, c.cube_label);
      l.tex.needsUpdate = true;
    }
    this.paint();
  }

  private paint() {
    for (const c of this.cells)
      c.mesh.material.color.copy(
        c.key === this.hover ? this.hoverColor : c.face ? this.faceColor : this.bandColor,
      );
  }

  rect(canvasW: number, canvasH: number) {
    const size = Math.min(SIZE, 0.22 * Math.min(canvasW, canvasH));
    return { x: canvasW - MARGIN_RIGHT - size, y: MARGIN_TOP, size };
  }

  sync(main: THREE.Camera) {
    const dir = main.getWorldDirection(new THREE.Vector3());
    this.camera.position.copy(dir).multiplyScalar(-6);
    this.camera.up.copy(main.up);
    this.camera.lookAt(0, 0, 0);
    this.camera.updateMatrixWorld();
  }

  render(renderer: THREE.WebGLRenderer, main: THREE.Camera) {
    if (!this.visible) return;
    const el = renderer.domElement;
    const { x, y, size } = this.rect(el.clientWidth, el.clientHeight);
    if (size < 24) return;
    this.sync(main);
    const yGl = el.clientHeight - y - size;
    renderer.setScissorTest(true);
    renderer.setScissor(x, yGl, size, size);
    renderer.setViewport(x, yGl, size, size);
    renderer.clearDepth();
    renderer.render(this.scene, this.camera);
    renderer.setScissorTest(false);
    renderer.setViewport(0, 0, el.clientWidth, el.clientHeight);
  }

  regionAt(el: HTMLElement, clientX: number, clientY: number): THREE.Vector3 | null {
    if (!this.visible) return null;
    const b = el.getBoundingClientRect();
    const { x, y, size } = this.rect(b.width, b.height);
    const px = clientX - b.left - x;
    const py = clientY - b.top - y;
    if (px < 0 || py < 0 || px > size || py > size) return null;
    const ray = new THREE.Raycaster();
    ray.setFromCamera(new THREE.Vector2((px / size) * 2 - 1, -(py / size) * 2 + 1), this.camera);
    const hit = rayBox(ray.ray.origin, ray.ray.direction);
    return hit ? regionOf(hit) : null;
  }

  inside(el: HTMLElement, clientX: number, clientY: number): boolean {
    if (!this.visible) return false;
    const b = el.getBoundingClientRect();
    const { x, y, size } = this.rect(b.width, b.height);
    const px = clientX - b.left - x;
    const py = clientY - b.top - y;
    return px >= 0 && py >= 0 && px <= size && py <= size;
  }

  /** True when it has to be drawn again. */
  setHover(region: THREE.Vector3 | null): boolean {
    const key = region ? regionKey(region) : null;
    if (key === this.hover) return false;
    this.hover = key;
    this.paint();
    return true;
  }

  press(region: THREE.Vector3 | null) {
    this.pressed = region ? regionKey(region) : null;
  }

  release(region: THREE.Vector3 | null, main: THREE.Camera): [THREE.Vector3, THREE.Vector3] | null {
    const ok = region && this.pressed === regionKey(region);
    this.pressed = null;
    if (!ok) return null;
    const curDir = main.getWorldDirection(new THREE.Vector3()).negate();
    return clickView(region, curDir, main.up);
  }
}
