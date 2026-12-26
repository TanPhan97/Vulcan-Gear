"""SpaceMouse 3Dconnexion qua 3DxWare Navigation Library (`TDxNavLib.dll`) — ui_navigation_guide §9.

Driver tự tính chuyển động, nên các thiết lập của profile "Vulcan Instruct" trong 3Dconnexion Home
(speed, reverse, dominant axis, zoom direction, tâm xoay) và nút cứng (Fit, view chuẩn, pie menu)
chạy giống SolidWorks. App chỉ trả lời các câu hỏi của driver về view và model (property accessor).

Camera nằm ở frontend (three.js), nên:
- JS đẩy trạng thái view lên mỗi khi camera đổi do chuột/phím (`DesktopApi.nav_state`);
  navlib đọc từ bản cache này (không round-trip JS mỗi frame).
- navlib đặt camera (`view.affine`, `view.extents`) -> cập nhật cache; hết frame (`transaction` = 0)
  thì gửi xuống JS (`window.__viNav.apply`) qua thread gửi gộp (chỉ giữ trạng thái mới nhất).
- Hit test (tâm xoay trên bề mặt) hỏi JS đồng bộ: `window.__viNav.hit(origin, dir)`.

ABI (header navlib, đối chiếu wrapper .NET; dùng lại từ Vulcan Plastic `ui/navlib.py`):
value_t = {int32 type; union ở offset 8, tối đa 16 double}; ma trận row-major, vector hàng
(hàng: camera x, camera y, camera z = hướng ra sau, vị trí mắt); thế giới tay phải, Y lên, mm.

Không có DLL (chưa cài 3DxWare) hoặc không phải Windows -> `connected = False`, app vẫn chạy.
"""

from __future__ import annotations

import ctypes
import logging
import math
import sys
import threading
from collections.abc import Callable, Sequence
from ctypes import c_char_p, c_double, c_float, c_int32, c_size_t, c_uint32, c_uint64, c_void_p
from dataclasses import dataclass, field
from typing import Any

import numpy as np

log = logging.getLogger(__name__)

PROFILE = "Vulcan Gear"
UNITS_TO_METERS = 0.001  # model mm

# kiểu value_t
BOOL, LONG, FLOAT, DOUBLE, POINT, VECTOR, MATRIX = 1, 2, 3, 4, 5, 6, 7
PLANE, BOX, FRUSTUM = 10, 11, 12


def _error(code: int) -> int:
    return (0x80040000 | code) - (1 << 32)  # HRESULT có dấu 32 bit


OK, INVALID_OPERATION, NOT_SUPPORTED, NO_DATA = 0, _error(1), _error(40), _error(120)


class _Union(ctypes.Union):
    _fields_ = [
        ("b", c_uint32),
        ("l", c_int32),
        ("f", c_float),
        ("d", c_double),
        ("m", c_double * 16),
    ]


class Value(ctypes.Structure):
    _fields_ = [("type", c_int32), ("u", _Union)]


class _Accessor(ctypes.Structure):
    _fields_ = [("name", c_char_p), ("fnGet", c_void_p), ("fnSet", c_void_p), ("param", c_uint64)]


class _CreateOptions(ctypes.Structure):
    _fields_ = [("size", c_uint32), ("multiThreaded", c_uint32), ("options", c_uint32)]


_CALLBACK = ctypes.CFUNCTYPE(c_int32, c_uint64, c_char_p, ctypes.POINTER(Value))
_COUNT = {POINT: 3, VECTOR: 3, MATRIX: 16, PLANE: 4, BOX: 6, FRUSTUM: 6}


def write(value: Value, vtype: int, data: Any) -> None:
    """Ghi giá trị Python (bool, số, dãy số) vào value_t."""
    value.type = vtype
    if vtype == BOOL:
        value.u.b = 1 if data else 0
    elif vtype == LONG:
        value.u.l = int(data)
    elif vtype == FLOAT:
        value.u.f = float(data)
    elif vtype == DOUBLE:
        value.u.d = float(data)
    else:
        flat = np.asarray(data, float).ravel()
        if len(flat) != _COUNT[vtype]:
            raise ValueError(f"kiểu {vtype} cần {_COUNT[vtype]} số, nhận {len(flat)}")
        for i, x in enumerate(flat):
            value.u.m[i] = x


def read(value: Value) -> Any:
    """Giá trị Python của value_t: bool, int, float hoặc mảng NumPy."""
    t = value.type
    if t == BOOL:
        return bool(value.u.b & 0xFF)
    if t == LONG:
        return int(value.u.l)
    if t == FLOAT:
        return float(value.u.f)
    if t == DOUBLE:
        return float(value.u.d)
    if t in _COUNT:
        return np.array(value.u.m[: _COUNT[t]], float)
    raise TypeError(f"kiểu navlib không hỗ trợ: {t}")


# --- camera <-> ma trận navlib (thuần NumPy, có test) ------------------------------------------


def _unit(v: Any) -> np.ndarray:
    a = np.asarray(v, float)
    return a / (np.linalg.norm(a) or 1.0)


def camera_matrix(pos: Any, target: Any, up: Any) -> np.ndarray:
    """Affine camera->world của camera look-at (hàng: x phải, y lên, z ra sau, mắt)."""
    back = _unit(np.subtract(pos, target))
    right = _unit(np.cross(up, back))
    m = np.eye(4)
    m[0, :3], m[1, :3], m[2, :3], m[3, :3] = right, np.cross(back, right), back, pos
    return m


def camera_from_matrix(
    m: Any, reference: Any | None, fallback_distance: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Camera look-at từ affine. Target đặt ngang `reference` (tâm xoay) theo trục nhìn, để
    xoay/zoom bằng chuột sau đó vẫn đúng tỉ lệ."""
    mm = np.asarray(m, float).reshape(4, 4)
    pos, fwd, up = mm[3, :3].copy(), -_unit(mm[2, :3]), _unit(mm[1, :3])
    d = float(np.dot(np.subtract(reference, pos), fwd)) if reference is not None else 0.0
    if not d > 1e-6:
        d = fallback_distance
    return pos, pos + fwd * d, up


# --- trạng thái view (do JS gửi lên) ------------------------------------------------------------


@dataclass
class ViewState:
    pos: np.ndarray = field(default_factory=lambda: np.array([300.0, 300.0, 300.0]))
    target: np.ndarray = field(default_factory=lambda: np.zeros(3))
    up: np.ndarray = field(default_factory=lambda: np.array([0.0, 1.0, 0.0]))
    perspective: bool = True
    fov: float = 30.0  # độ, dọc (PerspectiveCamera.fov)
    aspect: float = 1.6
    near: float = 1.0
    far: float = 10000.0
    ortho_h0: float = 100.0  # nửa chiều cao frustum ortho khi zoom = 1
    zoom: float = 1.0
    bounds: tuple[np.ndarray, np.ndarray] | None = None

    def update(self, s: dict[str, Any], camera: bool = True) -> None:
        """Nhận dict từ JS (`nav/spacemouse.ts`). `camera=False`: bỏ qua pos/target/up/zoom."""
        if camera:
            self.pos = np.asarray(s["pos"], float)
            self.target = np.asarray(s["target"], float)
            self.up = np.asarray(s["up"], float)
            self.zoom = float(s.get("zoom", self.zoom))
        self.perspective = s.get("projection", "persp") != "ortho"
        for k in ("fov", "aspect", "near", "far"):
            if k in s:
                setattr(self, k, float(s[k]))
        self.ortho_h0 = float(s.get("orthoH0", self.ortho_h0))
        b = s.get("bounds")
        self.bounds = (np.asarray(b[0], float), np.asarray(b[1], float)) if b else None

    def payload(self) -> dict[str, Any]:
        """Camera gửi xuống JS."""
        return {
            "pos": self.pos.tolist(),
            "target": self.target.tolist(),
            "up": self.up.tolist(),
            "zoom": self.zoom,
        }


# --- kết nối DLL --------------------------------------------------------------------------------

Accessors = dict[str, tuple[int, Callable[[], Any] | None, Callable[[Any], Any] | None]]


class Navlib:
    """Kết nối mỏng tới TDxNavLib; accessor là hàm Python."""

    def __init__(self, profile: str, accessors: Accessors) -> None:
        self.handle = c_uint64(0)
        self.connected = False
        self._keep: list[Any] = []  # giữ tham chiếu callback/bảng/chuỗi: GC thu hồi -> driver crash
        self._spec = accessors
        self._dll: Any = None
        if sys.platform != "win32":
            return
        try:
            self._dll = ctypes.CDLL("TDxNavLib.dll")
        except OSError:
            return
        dll = self._dll
        dll.NlCreate.argtypes = [
            ctypes.POINTER(c_uint64),
            c_char_p,
            ctypes.POINTER(_Accessor),
            c_size_t,
            ctypes.POINTER(_CreateOptions),
        ]
        dll.NlCreate.restype = c_int32
        for fn in (dll.NlWriteValue, dll.NlReadValue):
            fn.argtypes = [c_uint64, c_char_p, ctypes.POINTER(Value)]
            fn.restype = c_int32
        dll.NlClose.argtypes = [c_uint64]
        dll.NlClose.restype = c_int32

        get_cb, set_cb = _CALLBACK(self._get), _CALLBACK(self._set)
        self._keep += [get_cb, set_cb]
        table = (_Accessor * len(accessors))()
        for i, (name, (_, getter, setter)) in enumerate(accessors.items()):
            key = name.encode()
            self._keep.append(key)
            table[i] = _Accessor(
                key,
                ctypes.cast(get_cb, c_void_p) if getter else None,
                ctypes.cast(set_cb, c_void_p) if setter else None,
                0,
            )
        self._keep.append(table)
        opts = _CreateOptions(ctypes.sizeof(_CreateOptions), 0, 0)
        rc = dll.NlCreate(
            ctypes.byref(self.handle), profile.encode(), table, len(accessors), ctypes.byref(opts)
        )
        self.connected = rc == 0
        if not self.connected:
            log.warning("NlCreate lỗi 0x%08x", rc & 0xFFFFFFFF)

    def _get(self, _param: int, name: bytes, value: Any) -> int:
        try:
            vtype, getter, _ = self._spec[name.decode()]
            data = getter() if getter else None
            if data is None:
                return NO_DATA
            write(value.contents, vtype, data)
            return OK
        except Exception:  # không để exception đi qua driver
            log.exception("navlib get %s", name)
            return INVALID_OPERATION

    def _set(self, _param: int, name: bytes, value: Any) -> int:
        try:
            _, _, setter = self._spec[name.decode()]
            if setter is None:
                return NOT_SUPPORTED
            return OK if setter(read(value.contents)) is not False else INVALID_OPERATION
        except Exception:
            log.exception("navlib set %s", name)
            return INVALID_OPERATION

    def write_value(self, name: str, vtype: int, data: Any) -> bool:
        if not self.connected:
            return False
        v = Value()
        write(v, vtype, data)
        return self._dll.NlWriteValue(self.handle, name.encode(), ctypes.byref(v)) == 0

    def close(self) -> None:
        if self.connected:
            self._dll.NlClose(self.handle)
            self.connected = False


# --- cầu nối view JS <-> navlib -----------------------------------------------------------------

Push = Callable[[str, dict[str, Any]], None]  # (kênh "camera" | "pivot", dữ liệu) -> JS
Hit = Callable[[Sequence[float], Sequence[float]], Sequence[float] | None]


class _Sender:
    """Thread gửi xuống JS, gộp theo kênh: chỉ gửi trạng thái mới nhất (JS chậm không dồn frame)."""

    def __init__(self, push: Push) -> None:
        self._push = push
        self._slots: dict[str, dict[str, Any]] = {}
        self._cv = threading.Condition()
        self._stop = False
        self._thread = threading.Thread(target=self._run, name="vi-spacemouse-send", daemon=True)
        self._thread.start()

    def send(self, channel: str, data: dict[str, Any]) -> None:
        with self._cv:
            self._slots[channel] = data
            self._cv.notify()

    def _run(self) -> None:
        while True:
            with self._cv:
                while not self._slots and not self._stop:
                    self._cv.wait()
                if self._stop:
                    return
                slots, self._slots = self._slots, {}
            for ch, data in slots.items():
                try:
                    self._push(ch, data)
                except Exception:
                    log.exception("Gửi %s xuống giao diện lỗi", ch)

    def close(self) -> None:
        with self._cv:
            self._stop = True
            self._cv.notify()


class SpaceMouse:
    """Accessor navlib trên `ViewState`. Logic thuần (test được không cần DLL); `start()` mở kết nối
    trong thread riêng có message loop Win32 (navlib gọi callback qua message của thread tạo nó)."""

    def __init__(self, push: Push, hit: Hit) -> None:
        self.view = ViewState()
        self.motion = False
        self.focus = False
        self.connected = False
        self.frames = 0
        self._hit = hit
        self._pivot: np.ndarray | None = None
        self._pivot_shown = False
        self._ray: list[np.ndarray] = [np.zeros(3), np.array([0.0, 0.0, -1.0])]
        self._dirty = False
        self._lock = threading.RLock()
        self._sender: _Sender | None = None
        self._push = push
        self._thread: threading.Thread | None = None
        self._running = False
        self._link: Navlib | None = None
        self._pending_focus: bool | None = None
        self._got_view = False

    # --- từ JS ---
    def update_view(self, s: dict[str, Any]) -> None:
        if not self._got_view:
            self._got_view = True
            log.info("SpaceMouse: nhận view đầu tiên (bounds=%s)", bool(s.get("bounds")))
        with self._lock:
            # đang điều khiển bằng SpaceMouse: camera do navlib giữ, chỉ nhận kích thước/model
            self.view.update(s, camera=not self.motion)

    def set_focus(self, on: bool) -> None:
        if bool(on) != self.focus:
            log.info("SpaceMouse: focus %s", "on" if on else "off")
        self.focus = bool(on)
        self._pending_focus = self.focus  # ghi trong thread navlib

    # --- property ---
    def accessors(self) -> Accessors:
        identity = np.eye(4)
        return {
            "coordinateSystem": (MATRIX, lambda: identity, None),
            "views.front": (MATRIX, lambda: identity, None),
            "model.unitsToMeters": (DOUBLE, lambda: UNITS_TO_METERS, None),
            "view.affine": (MATRIX, self._get_affine, self._set_affine),
            "view.perspective": (BOOL, lambda: self.view.perspective, None),
            "view.rotatable": (BOOL, lambda: True, None),
            "view.fov": (FLOAT, self._get_fov, lambda _v: True),
            "view.frustum": (FRUSTUM, self._get_frustum, None),
            "view.extents": (BOX, self._get_extents, self._set_extents),
            "model.extents": (BOX, self._get_model_extents, None),
            "selection.empty": (BOOL, lambda: True, None),
            "pivot.position": (POINT, self._get_pivot, self._set_pivot),
            "pivot.user": (BOOL, lambda: False, None),
            "pivot.visible": (BOOL, None, self._show_pivot),
            "hit.lookfrom": (POINT, None, lambda v: self._ray.__setitem__(0, v)),
            "hit.direction": (VECTOR, None, lambda v: self._ray.__setitem__(1, v)),
            "hit.aperture": (DOUBLE, None, lambda _v: True),
            "hit.selectionOnly": (BOOL, None, lambda _v: True),
            "hit.lookat": (POINT, self._get_hit, None),
            "motion": (BOOL, None, self._set_motion),
            "transaction": (LONG, None, self._transaction),
        }

    def _get_affine(self) -> np.ndarray:
        with self._lock:
            v = self.view
            return camera_matrix(v.pos, v.target, v.up)

    def _set_affine(self, m: np.ndarray) -> None:
        with self._lock:
            v = self.view
            ref = self._pivot if self._pivot is not None else self._center()
            dist = float(np.linalg.norm(v.target - v.pos)) or 1.0
            v.pos, v.target, v.up = camera_from_matrix(m, ref, dist)
            self._dirty = True

    def _get_fov(self) -> float:
        half = math.radians(self.view.fov) / 2
        return 2 * math.atan(math.tan(half) * self.view.aspect)  # ngang, rad

    def _get_frustum(self) -> list[float] | None:
        v = self.view
        if not v.perspective:
            return None
        hh = v.near * math.tan(math.radians(v.fov) / 2)
        hw = hh * v.aspect
        return [-hw, hw, -hh, hh, v.near, v.far]

    def _get_extents(self) -> list[float]:
        v = self.view
        hh = v.ortho_h0 / max(v.zoom, 1e-9)
        hw = hh * v.aspect
        return [-hw, -hh, -v.far, hw, hh, v.far]

    def _set_extents(self, box: np.ndarray) -> None:
        with self._lock:
            hh = max(float(box[4] - box[1]) / 2, 1e-6)
            self.view.zoom = self.view.ortho_h0 / hh
            self._dirty = True

    def _get_model_extents(self) -> np.ndarray | None:
        b = self.view.bounds
        return None if b is None else np.concatenate(b)

    def _center(self) -> np.ndarray | None:
        b = self.view.bounds
        return None if b is None else (b[0] + b[1]) / 2

    def _get_pivot(self) -> np.ndarray | None:
        return self._pivot if self._pivot is not None else self._center()

    def _set_pivot(self, p: np.ndarray) -> None:
        self._pivot = np.asarray(p, float)
        if self._pivot_shown:
            self._send_pivot()

    def _show_pivot(self, visible: bool) -> None:
        self._pivot_shown = bool(visible)
        self._send_pivot()

    def _send_pivot(self) -> None:
        p = self._get_pivot()
        pos = None if p is None else p.tolist()
        self._send("pivot", {"visible": self._pivot_shown and p is not None, "pos": pos})

    def _get_hit(self) -> list[float] | None:
        p = self._hit(self._ray[0].tolist(), self._ray[1].tolist())
        return None if p is None else [float(x) for x in p]

    def _set_motion(self, on: bool) -> None:
        if on and not self.motion:
            log.info("SpaceMouse: bắt đầu điều khiển (frame %d)", self.frames)
        self.motion = bool(on)

    def _transaction(self, value: int) -> None:
        if value != 0:
            return
        with self._lock:  # hết 1 frame -> gửi camera xuống JS
            if not self._dirty:
                return
            self._dirty = False
            self.frames += 1
            data = self.view.payload()
        self._send("camera", data)

    def _send(self, channel: str, data: dict[str, Any]) -> None:
        if self._sender is None:
            self._push(channel, data)
        else:
            self._sender.send(channel, data)

    # --- vòng đời ---
    def start(self) -> None:
        """Mở kết nối navlib trong thread riêng (không chặn GUI thread của pywebview)."""
        ready = threading.Event()
        self._running = True
        self._sender = _Sender(self._push)
        self._thread = threading.Thread(
            target=self._run, args=(ready,), name="vi-spacemouse", daemon=True
        )
        self._thread.start()
        ready.wait(5)

    def _run(self, ready: threading.Event) -> None:
        link = Navlib(PROFILE, self.accessors())
        self._link = link
        self.connected = link.connected
        ready.set()
        if not link.connected:
            log.info("SpaceMouse: không có 3DxWare Navigation Library (TDxNavLib.dll) -> bỏ qua")
            return
        link.write_value("active", BOOL, True)
        link.write_value("focus", BOOL, self.focus)
        log.info("SpaceMouse: đã kết nối 3DxWare navlib (profile %r)", PROFILE)
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        msg = wintypes.MSG()
        try:
            while self._running:
                if self._pending_focus is not None:
                    f, self._pending_focus = self._pending_focus, None
                    link.write_value("focus", BOOL, f)
                while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):  # PM_REMOVE
                    user32.TranslateMessage(ctypes.byref(msg))
                    user32.DispatchMessageW(ctypes.byref(msg))
                # chờ message mới hoặc tối đa 10 ms (QS_ALLINPUT)
                user32.MsgWaitForMultipleObjects(0, None, False, 10, 0x04FF)
        finally:
            link.close()
            log.info("SpaceMouse: đóng (%d frame)", self.frames)

    def close(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join(timeout=2)
        if self._sender:
            self._sender.close()


def available() -> bool:
    """Có TDxNavLib.dll (3DxWare 10) không — dùng cho selfcheck."""
    if sys.platform != "win32":
        return False
    try:
        ctypes.CDLL("TDxNavLib.dll")
    except OSError:
        return False
    return True
