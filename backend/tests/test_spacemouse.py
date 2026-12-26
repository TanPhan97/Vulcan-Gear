"""SpaceMouse (navlib): phần thuần — ABI value_t, ma trận <-> camera, accessor trên ViewState.

Không cần thiết bị/driver: accessor gọi trực tiếp như driver gọi qua callback.
"""

import ctypes

import numpy as np
import pytest

from vulcan_gear import spacemouse as sm

VIEW = {
    "pos": [100.0, 50.0, 200.0],
    "target": [0.0, 0.0, 0.0],
    "up": [0.0, 1.0, 0.0],
    "zoom": 2.0,
    "projection": "persp",
    "fov": 30.0,
    "aspect": 1.5,
    "near": 10.0,
    "far": 1000.0,
    "orthoH0": 120.0,
    "bounds": [[-200.0, -10.0, -20.0], [200.0, 10.0, 20.0]],
}


def test_value_layout_matches_navlib_abi():
    assert ctypes.sizeof(sm.Value) == 8 + 16 * 8  # int32 type + đệm, union 16 double ở offset 8
    assert sm.Value.u.offset == 8


@pytest.mark.parametrize(
    ("vtype", "data"),
    [
        (sm.BOOL, True),
        (sm.LONG, -7),
        (sm.DOUBLE, 0.001),
        (sm.POINT, [1.0, 2.0, 3.0]),
        (sm.MATRIX, np.arange(16.0)),
        (sm.BOX, [-1, -2, -3, 4, 5, 6]),
    ],
)
def test_value_roundtrip(vtype, data):
    v = sm.Value()
    sm.write(v, vtype, data)
    assert np.allclose(sm.read(v), data)


def test_value_wrong_count_rejected():
    with pytest.raises(ValueError):
        sm.write(sm.Value(), sm.POINT, [1.0, 2.0])


def test_camera_matrix_roundtrip():
    pos, target, up = np.array([100.0, 50.0, 200.0]), np.zeros(3), np.array([0.0, 1.0, 0.0])
    m = sm.camera_matrix(pos, target, up)
    assert np.allclose(m[:3, :3] @ m[:3, :3].T, np.eye(3))  # trực chuẩn
    assert np.allclose(m[2, :3], (pos - target) / np.linalg.norm(pos - target))  # z ra sau
    p2, t2, u2 = sm.camera_from_matrix(m, target, 1.0)
    assert np.allclose(p2, pos) and np.allclose(t2, target)
    assert np.dot(u2, up) > 0.9


def test_camera_from_matrix_target_level_with_pivot():
    m = sm.camera_matrix([0, 0, 100], [0, 0, 0], [0, 1, 0])
    _, t, _ = sm.camera_from_matrix(m, [30.0, 5.0, 40.0], 1.0)
    assert np.allclose(t, [0, 0, 40])  # ngang tâm xoay theo trục nhìn
    _, t, _ = sm.camera_from_matrix(m, [0, 0, 500.0], 25.0)  # tâm xoay sau mắt -> khoảng cách cũ
    assert np.allclose(t, [0, 0, 75])


def make(hit=None):
    sent: list[tuple[str, dict]] = []
    mouse = sm.SpaceMouse(lambda ch, d: sent.append((ch, d)), hit or (lambda o, d: None))
    mouse.update_view(VIEW)
    return mouse, sent, mouse.accessors()


def test_accessors_report_view():
    mouse, _, acc = make()
    assert acc["view.perspective"][1]() is True
    assert acc["model.unitsToMeters"][1]() == 0.001
    assert np.allclose(acc["model.extents"][1](), [-200, -10, -20, 200, 10, 20])
    assert np.allclose(acc["pivot.position"][1](), [0, 0, 0])  # chưa đặt -> tâm bbox
    fr = acc["view.frustum"][1]()
    assert fr[4] == 10.0 and fr[5] == 1000.0 and fr[1] == pytest.approx(fr[3] * 1.5)
    hfov = acc["view.fov"][1]()
    assert hfov > np.radians(30)  # ngang rộng hơn dọc khi aspect > 1
    ext = acc["view.extents"][1]()
    assert ext[4] == pytest.approx(60.0)  # orthoH0 / zoom


def test_set_affine_sends_camera_once_per_frame():
    mouse, sent, acc = make()
    m = sm.camera_matrix([0, 300, 0.001], [0, 0, 0], [0, 0, -1])
    acc["motion"][2](True)
    acc["transaction"][2](1)
    acc["view.affine"][2](m)
    acc["view.affine"][2](m)
    assert sent == []  # chưa hết frame
    acc["transaction"][2](0)
    assert len(sent) == 1 and sent[0][0] == "camera"
    assert np.allclose(sent[0][1]["pos"], [0, 300, 0.001])
    acc["transaction"][2](0)  # không đổi -> không gửi lại
    assert len(sent) == 1


def test_js_camera_ignored_during_motion():
    mouse, _, acc = make()
    acc["motion"][2](True)
    mouse.update_view({**VIEW, "pos": [1.0, 1.0, 1.0], "aspect": 2.0})
    assert np.allclose(mouse.view.pos, VIEW["pos"])  # camera do navlib giữ
    assert mouse.view.aspect == 2.0  # kích thước vẫn nhận
    acc["motion"][2](False)
    mouse.update_view({**VIEW, "pos": [1.0, 1.0, 1.0]})
    assert np.allclose(mouse.view.pos, [1, 1, 1])


def test_set_extents_sets_ortho_zoom():
    mouse, sent, acc = make()
    acc["view.extents"][2](np.array([-90, -30, -5, 90, 30, 5.0]))
    acc["transaction"][2](0)
    assert sent[-1][1]["zoom"] == pytest.approx(120.0 / 30.0)


def test_hit_and_pivot():
    mouse, sent, acc = make(hit=lambda o, d: [o[0] + d[0], 0.0, 0.0])
    acc["hit.lookfrom"][2](np.array([5.0, 0, 0]))
    acc["hit.direction"][2](np.array([1.0, 0, 0]))
    assert acc["hit.lookat"][1]() == [6.0, 0.0, 0.0]
    acc["pivot.position"][2](np.array([6.0, 0, 0]))
    acc["pivot.visible"][2](True)
    assert sent[-1] == ("pivot", {"visible": True, "pos": [6.0, 0.0, 0.0]})
    mouse2, _, acc2 = make()
    assert acc2["hit.lookat"][1]() is None  # trượt -> driver nhận NO_DATA


def test_sender_coalesces_latest():
    import threading

    got: list[tuple[str, dict]] = []
    gate = threading.Event()

    def push(ch, d):
        gate.wait(2)
        got.append((ch, d))

    s = sm._Sender(push)
    s.send("camera", {"n": 1})  # đang gửi cái này (bị chặn ở gate)
    import time

    time.sleep(0.05)
    for n in range(2, 6):
        s.send("camera", {"n": n})
    gate.set()
    for _ in range(100):
        if got and got[-1][1]["n"] == 5:
            break
        time.sleep(0.01)
    s.close()
    assert [d["n"] for _, d in got] == [1, 5]  # bỏ frame trung gian
