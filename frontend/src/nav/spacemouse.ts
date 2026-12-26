/**
 * SpaceMouse 3Dconnexion (chỉ ở chế độ desktop, ui_navigation_guide §9).
 *
 * Driver 3DxWare (navlib) chạy phía Python (`backend/.../spacemouse.py`) và tự tính chuyển động:
 * - JS đẩy trạng thái view lên (`pywebview.api.nav_state`) khi camera đổi do chuột/phím/animation;
 * - Python gửi camera xuống (`window.__viNav.apply`) mỗi frame SpaceMouse, hỏi hit test bề mặt
 *   (`__viNav.hit`) để đặt tâm xoay, và bật/tắt dấu tâm xoay (`__viNav.pivot`).
 * Ở chế độ web (`serve`, trình duyệt) không có `window.pywebview` -> không làm gì.
 */

export type V3 = [number, number, number];

/** Trạng thái view gửi lên Python (khớp `ViewState.update`). */
export type NavView = {
  pos: V3;
  target: V3;
  up: V3;
  zoom: number;
  projection: "persp" | "ortho";
  fov: number; // độ, dọc
  aspect: number;
  near: number;
  far: number;
  orthoH0: number;
  bounds: [V3, V3] | null;
};

export type NavCamera = { pos: V3; target: V3; up: V3; zoom: number };

export type SpaceMouseHooks = {
  view: () => NavView | null;
  apply: (cam: NavCamera) => void;
  hit: (origin: V3, dir: V3) => V3 | null;
  pivot: (visible: boolean, pos: V3 | null) => void;
};

type PyApi = {
  nav_state: (s: NavView) => Promise<boolean>;
  nav_focus: (on: boolean) => Promise<void>;
};
type PyWindow = Window & {
  pywebview?: { api?: Partial<PyApi> };
  __viNav?: { apply: (c: NavCamera) => void; hit: (o: V3, d: V3) => V3 | null; pivot: (p: { visible: boolean; pos: V3 | null }) => void };
};

const r4 = (x: number) => Math.round(x * 1e4) / 1e4;

/** Khoá so sánh trạng thái view (làm tròn 1e-4 để không gửi lại vì sai số float). Thuần. */
export function viewKey(v: NavView): string {
  return JSON.stringify(v, (_k, x: unknown) => (typeof x === "number" ? r4(x) : x));
}

const MIN_INTERVAL_MS = 30; // tối đa ~33 lần/s lên Python khi kéo chuột

export class SpaceMouseLink {
  private api: PyApi | null = null;
  private last = "";
  private lastSent = 0;
  private readonly off: (() => void)[] = [];
  /** Python báo đã nối được navlib (3DxWare có cài). */
  connected = false;

  constructor(private readonly hooks: SpaceMouseHooks) {
    const w = window as PyWindow;
    w.__viNav = {
      apply: (cam) => {
        hooks.apply(cam);
        const v = hooks.view();
        if (v) this.last = viewKey(v); // không dội camera vừa nhận ngược lên Python
      },
      hit: (o, d) => hooks.hit(o, d),
      pivot: (p) => hooks.pivot(p.visible, p.pos),
    };
    const attach = () => {
      const api = w.pywebview?.api;
      if (!api?.nav_state || !api.nav_focus) return;
      this.api = api as PyApi;
      this.sendFocus();
    };
    attach();
    if (!this.api) {
      window.addEventListener("pywebviewready", attach);
      this.off.push(() => window.removeEventListener("pywebviewready", attach));
    }
    // navlib chỉ điều khiển khi cửa sổ app đang active
    const focus = () => this.sendFocus();
    for (const ev of ["focus", "blur"] as const) {
      window.addEventListener(ev, focus);
      this.off.push(() => window.removeEventListener(ev, focus));
    }
    document.addEventListener("visibilitychange", focus);
    this.off.push(() => document.removeEventListener("visibilitychange", focus));
  }

  private sendFocus() {
    void this.api?.nav_focus(document.hasFocus() && document.visibilityState === "visible");
  }

  /** Gọi mỗi frame: gửi trạng thái view nếu đổi. */
  tick(now: number) {
    if (!this.api || now - this.lastSent < MIN_INTERVAL_MS) return;
    const v = this.hooks.view();
    if (!v) return;
    const k = viewKey(v);
    if (k === this.last) return;
    this.last = k;
    this.lastSent = now;
    this.api.nav_state(v).then(
      (ok) => (this.connected = ok),
      () => undefined,
    );
  }

  dispose() {
    for (const f of this.off) f();
    delete (window as PyWindow).__viNav;
  }
}
