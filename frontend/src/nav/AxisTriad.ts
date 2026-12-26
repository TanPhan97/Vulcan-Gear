import * as THREE from "three";

const SIZE = 84;
const MARGIN = 6;
const AXES: [THREE.Vector3, number, string][] = [
  [new THREE.Vector3(1, 0, 0), 0xe03c31, "X"],
  [new THREE.Vector3(0, 1, 0), 0x3fae49, "Y"],
  [new THREE.Vector3(0, 0, 1), 0x2f6fde, "Z"],
];

function labelSprite(text: string, color: number): THREE.Sprite {
  const cv = document.createElement("canvas");
  cv.width = cv.height = 64;
  // willReadFrequently keeps the canvas in RAM: one on the GPU is blank after a driver reset
  const g = cv.getContext("2d", { willReadFrequently: true })!;
  g.font = "bold 44px Segoe UI, Arial, sans-serif";
  g.textAlign = "center";
  g.textBaseline = "middle";
  g.fillStyle = `#${color.toString(16).padStart(6, "0")}`;
  g.fillText(text, 32, 34);
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, depthTest: false, transparent: true }));
  sp.scale.setScalar(0.42);
  return sp;
}

export class AxisTriad {
  readonly scene = new THREE.Scene();
  readonly camera = new THREE.OrthographicCamera(-1.45, 1.45, 1.45, -1.45, 0.1, 20);
  visible = true;

  constructor() {
    const up = new THREE.Vector3(0, 1, 0);
    for (const [dir, color, text] of AXES) {
      const mat = new THREE.MeshBasicMaterial({ color });
      const shaft = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.035, 0.78, 10), mat);
      shaft.position.copy(dir).multiplyScalar(0.39);
      shaft.quaternion.setFromUnitVectors(up, dir);
      const head = new THREE.Mesh(new THREE.ConeGeometry(0.1, 0.26, 14), mat);
      head.position.copy(dir).multiplyScalar(0.91);
      head.quaternion.setFromUnitVectors(up, dir);
      const label = labelSprite(text, color);
      label.position.copy(dir).multiplyScalar(1.22);
      this.scene.add(shaft, head, label);
    }
    const origin = new THREE.Mesh(
      new THREE.SphereGeometry(0.06, 12, 8),
      new THREE.MeshBasicMaterial({ color: 0x9a9a9a }),
    );
    this.scene.add(origin);
  }

  render(renderer: THREE.WebGLRenderer, main: THREE.Camera) {
    if (!this.visible) return;
    const el = renderer.domElement;
    const size = Math.min(SIZE, 0.2 * Math.min(el.clientWidth, el.clientHeight));
    if (size < 24) return;
    const dir = main.getWorldDirection(new THREE.Vector3());
    this.camera.position.copy(dir).multiplyScalar(-6);
    this.camera.up.copy(main.up);
    this.camera.lookAt(0, 0, 0);
    this.camera.updateMatrixWorld();
    renderer.setScissorTest(true);
    renderer.setScissor(MARGIN, MARGIN, size, size);
    renderer.setViewport(MARGIN, MARGIN, size, size);
    renderer.clearDepth();
    renderer.render(this.scene, this.camera);
    renderer.setScissorTest(false);
    renderer.setViewport(0, 0, el.clientWidth, el.clientHeight);
  }

  dispose() {
    this.scene.traverse((o) => {
      const m = o as THREE.Mesh | THREE.Sprite;
      m.geometry?.dispose();
      const mat = m.material as THREE.Material & { map?: THREE.Texture | null };
      mat?.map?.dispose();
      mat?.dispose();
    });
  }
}
