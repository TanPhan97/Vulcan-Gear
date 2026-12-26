"""What the user types: the project that a .vgear file holds. Lengths in mm, angles in degrees."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Kind = Literal["single", "external", "internal", "rack", "planetary", "train", "worm", "bevel", "belt", "chain",
               "spline"]
Belts = Literal["gt2-2m", "gt2-3m", "gt2-5m", "htd-3m", "htd-5m", "htd-8m", "t2.5", "t5", "t10", "mxl", "xl"]
Chains = Literal["05b", "06b", "08a", "08b", "10a", "10b", "12a", "12b", "16a", "16b", "20a", "20b", "24a", "24b"]
Bore = Literal["none", "round", "keyway", "dcut"]


class _Model(BaseModel):
    model_config = ConfigDict(extra="ignore", allow_inf_nan=False)


class GearSpec(_Model):
    """One gear or wheel. For a rack `teeth` is the number of tooth spaces, `rim` the height below them."""

    teeth: int = Field(20, ge=1, le=1000)
    shift: float = Field(0.0, ge=-3, le=3)  # profile shift coefficient x (times normal module)
    width: float = Field(10.0, gt=0, le=2000)
    bore_type: Bore = "round"
    bore: float = Field(6.0, ge=0, le=5000)
    key_width: float = Field(0.0, ge=0, le=500)  # 0 = from DIN 6885-1
    key_depth: float = Field(0.0, ge=0, le=500)  # hub depth t2; 0 = from the standard
    key: bool = False  # draw the key itself, as a part of its own
    key_length: float = Field(0.0, ge=0, le=2000)  # 0 = as long as gear and hub
    flat: float = Field(0.0, ge=0, le=5000)  # D bore: flat to the opposite wall; 0 = 0.9 x bore
    hub_diameter: float = Field(0.0, ge=0, le=5000)
    hub_length: float = Field(0.0, ge=0, le=2000)
    rim: float = Field(5.0, gt=0, le=2000)  # ring gear / rack / bevel: material behind the tooth roots
    chamfer: float = Field(0.0, ge=0, le=100)  # 45 degrees, on the tip edges of both faces
    holes: int = Field(0, ge=0, le=60)  # lightening holes
    hole_diameter: float = Field(0.0, ge=0, le=2000)
    hole_circle: float = Field(0.0, ge=0, le=5000)  # 0 = half way between bore or hub and tooth roots
    material: str = Field("c45", max_length=40)  # strength.MATERIALS
    sigma_h: float = Field(0.0, ge=0, le=5000)  # MPa, limits of the material "custom"
    sigma_f: float = Field(0.0, ge=0, le=5000)
    modulus: float = Field(0.0, ge=0, le=1e6)
    flange: Literal["none", "both", "front", "back"] = "none"  # discs beside the teeth of a pulley
    flange_width: float = Field(0.0, ge=0, le=200)  # 0 = from the belt
    flange_diameter: float = Field(0.0, ge=0, le=5000)
    color: str = Field("", pattern=r"^(#[0-9a-fA-F]{6})?$")  # "" = the usual one of its place


class TrainGear(GearSpec):
    """A gear of a train and where it sits."""

    name: str = Field("", max_length=60)
    shape: Literal["external", "internal"] = "external"
    # mesh: in mesh with gear `to`, in direction `angle` from it; shaft: on the shaft of gear `to`; free: at x, y
    link: Literal["mesh", "shaft", "free"] = "mesh"
    to: int = Field(1, ge=1, le=24)
    angle: float = Field(0.0, ge=-360, le=360)
    x: float = Field(0.0, ge=-10000, le=10000)
    y: float = Field(0.0, ge=-10000, le=10000)
    z: float = Field(0.0, ge=-10000, le=10000)  # along the axis, from the gear it is linked to
    # a gear on a shaft or a free one may start another tooth system; 0 / None = that of the project
    module: float = Field(0.0, ge=0, le=100)
    helix_angle: float | None = Field(None, ge=0, le=60)
    hand: Literal["right", "left"] = "right"


class LoadStep(_Model):
    """One level of a load spectrum, compared with the torque, speed and time of the load."""

    torque: float = Field(100.0, ge=0, le=500)  # %
    speed: float = Field(100.0, ge=0, le=500)  # %
    share: float = Field(50.0, ge=0, le=1e6)  # of the time; the shares are divided by their sum


class Load(_Model):
    """For the strength check. Torque and speed belong to gear 1."""

    on: bool = False
    torque: float = Field(1.0, ge=0, le=1e7)  # N m
    speed: float = Field(100.0, ge=0, le=200000)  # rpm
    hours: float = Field(1000.0, gt=0, le=1e6)
    ka: float = Field(1.25, ge=1, le=5)  # application factor
    kb: float = Field(1.3, ge=1, le=5)  # load distribution over the face width, KH beta
    crowned: bool = False  # the ends of the teeth carry little: KF beta = KH beta
    spectrum: list[LoadStep] = Field([], max_length=12)  # empty: the same load all the time
    safety_h: float = Field(1.0, ge=0.5, le=5)
    safety_f: float = Field(1.4, ge=0.5, le=5)
    friction: float = Field(0.08, ge=0.001, le=0.5)  # worm gears


class Links(_Model):
    """The SOLIDWORKS files that were built from this project, for updating them."""

    folder: str = ""
    parts: dict[str, str] = {}  # part key ("1", "2", "key1") -> path
    assembly: str = ""


class Project(_Model):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex, max_length=40)
    name: str = Field("Gear pair", max_length=100)
    kind: Kind = "external"
    module: float = Field(1.0, ge=0.05, le=100)  # normal module; worm: axial; bevel: at the large end
    pitch_unit: Literal["module", "dp"] = "module"  # only how the UI shows it
    pressure_angle: float = Field(20.0, ge=10, le=35)  # normal
    helix_angle: float = Field(0.0, ge=0, le=60)
    hand: Literal["right", "left"] = "right"  # of gear 1
    herringbone: bool = False
    addendum: float = Field(1.0, ge=0.3, le=1.5)  # ha*
    dedendum: float = Field(1.25, ge=0.4, le=2.0)  # hf*
    fillet: float = Field(0.38, ge=0, le=0.6)  # tool tip radius rho*
    backlash: float = Field(0.0, ge=0, le=5)  # circumferential, shared by both gears
    tip_shortening: bool = True  # external pairs: keeps the tip clearance (k = y - x1 - x2)
    center_mode: Literal["auto", "fixed"] = "auto"
    center: float = Field(0.0, ge=0, le=10000)  # used by "fixed": x2 follows from it
    gear1: GearSpec = GearSpec()
    gear2: GearSpec = GearSpec(teeth=40, bore=8.0)
    gear3: GearSpec = GearSpec(teeth=1, rim=4.0)  # ring gear of a planetary set
    gear4: GearSpec = GearSpec(teeth=1, width=5.0, rim=3.0, bore=8.0)  # planet carrier; rim: around the pins
    carrier: bool = False  # a part of its own, with a pin for every planet
    planets: int = Field(3, ge=1, le=12)
    ring_teeth: int = Field(0, ge=0, le=1000)  # 0 = sun + 2 x planet
    fixed: Literal["ring", "sun", "carrier"] = "ring"
    train: list[TrainGear] = Field(default_factory=lambda: [
        TrainGear(teeth=18, link="free", name="Input"),
        TrainGear(teeth=40, bore=8, to=1),
        TrainGear(teeth=18, width=12, bore=8, link="shaft", to=2, z=10),
        TrainGear(teeth=36, bore=10, to=3, angle=60),
    ], min_length=1, max_length=24)  # fmt: skip
    throated: bool = False  # worm wheel that embraces the worm
    belt: Belts = "gt2-2m"
    chain: Chains = "08b"
    loop: int = Field(0, ge=0, le=5000)  # teeth of the belt, links of the chain; 0 = from the wished centre distance
    wished: float = Field(0.0, ge=0, le=10000)  # centre distance of belt or chain; 0 = a usual one
    belt_width: float = Field(0.0, ge=0, le=1000)  # 0 = a little less than the pulleys
    spline_diameter: float = Field(30.0, gt=0, le=2000)  # DIN 5480 reference diameter dB
    spline_teeth: int = Field(0, ge=0, le=500)  # 0 = from diameter and module
    worm_diameter: float = Field(0.0, ge=0, le=2000)  # reference diameter d1; 0 = 10 x module
    quality: int = Field(8, ge=1, le=11)  # ISO 1328-1 flank tolerance class
    thick_upper: float = Field(0.0, ge=-5000, le=0)  # um, allowances of the normal tooth thickness
    thick_lower: float = Field(0.0, ge=-5000, le=0)
    pin: float = Field(0.0, ge=0, le=200)  # measuring pin diameter; 0 = the usual one
    load: Load = Load()
    links: Links = Links()


# DIN 6885-1: shaft diameter up to, key width b, height h, shaft depth t1, hub depth t2
KEYS = [
    (8, 2, 2, 1.2, 1.0), (10, 3, 3, 1.8, 1.4), (12, 4, 4, 2.5, 1.8), (17, 5, 5, 3, 2.3), (22, 6, 6, 3.5, 2.8),
    (30, 8, 7, 4, 3.3), (38, 10, 8, 5, 3.3), (44, 12, 8, 5, 3.3), (50, 14, 9, 5.5, 3.8), (58, 16, 10, 6, 4.3),
    (65, 18, 11, 7, 4.4), (75, 20, 12, 7.5, 4.9), (85, 22, 14, 9, 5.4), (95, 25, 14, 9, 5.4), (110, 28, 16, 10, 6.4),
    (130, 32, 18, 11, 7.4), (150, 36, 20, 12, 8.4), (170, 40, 22, 13, 9.4), (200, 45, 25, 15, 10.4),
    (230, 50, 28, 17, 11.4),
]  # fmt: skip


def _standard_key(d: float) -> tuple[float, float, float, float]:
    """b, h, t1, t2; outside of the table in proportion."""
    if d < 6:
        return d / 3, d / 3, d / 5, d / 6
    return next(((b, h, t1, t2) for top, b, h, t1, t2 in KEYS if d <= top), (d / 4.5, d / 8, d / 13, d / 20))


def keyway(spec: GearSpec) -> tuple[float, float]:
    """Width and hub depth of the keyway: typed, or from the table."""
    b, _, _, t2 = _standard_key(spec.bore)
    return spec.key_width or b, spec.key_depth or t2


def key_box(spec: GearSpec) -> tuple[float, float, float]:
    """Width of the key, and the heights of its bottom and top above the bore axis."""
    b, t2 = keyway(spec)
    _, h, t1, standard = _standard_key(spec.bore)
    gap = min(t1 + standard - h, t2 / 2)  # above the key
    return b, spec.bore / 2 - t1, spec.bore / 2 + t2 - gap


def auto_values(spec: GearSpec) -> dict[str, float]:
    """What stands behind the fields that are left at 0."""
    out: dict[str, float] = {}
    if spec.bore > 0:
        b, _, _, t2 = _standard_key(spec.bore)
        out = {"key_width": b, "key_depth": t2, "flat": 0.9 * spec.bore}
    out["key_length"] = spec.width + (spec.hub_length if spec.hub_diameter else 0)
    return {k: round(v, 4) for k, v in out.items()}
