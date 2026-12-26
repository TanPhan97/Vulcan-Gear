"""Bevel gears (Tredgold): the tooth space of the virtual spur gear, drawn in the plane that
touches the back cone, and lines from it to the common apex. They are straight, or turn about the axis as
they come nearer to it: then they meet every line through the apex at the same angle (spiral teeth).

Part frame: large pitch circle at z = 0, apex on the axis at z = +height.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .curves import Arc, Point, area, flatten, rotated
from .tooth import GearError, Space

Point3 = tuple[float, float, float]


@dataclass(frozen=True)
class Bevel:
    z: int
    m: float  # at the large end
    delta: float  # pitch cone angle
    face: float  # face width, along the pitch cone
    ha: float
    hf: float
    rim: float  # material below the tooth roots, along the back cone
    inside: float  # radius that the bore needs
    space: Space  # of the virtual spur gear, centre = tip of the back cone
    spiral: float = 0.0  # turn (radians) per ln of the distance from the apex; > 0: right hand

    @property
    def r(self) -> float:
        return self.z * self.m / 2

    @property
    def cone(self) -> float:
        """Outer cone distance."""
        return self.r / math.sin(self.delta)

    @property
    def height(self) -> float:
        return self.r / math.tan(self.delta)

    @property
    def back(self) -> float:
        """z of the tip of the back cone."""
        return -self.r * math.tan(self.delta)

    @property
    def k(self) -> float:
        """Size of the small end over that of the large end."""
        return 1 - self.face / self.cone

    @property
    def rv(self) -> float:
        return self.r / math.cos(self.delta)

    @property
    def tip(self) -> float:
        return self.rv + self.ha

    @property
    def root(self) -> float:
        return self.rv - self.hf

    @property
    def inner(self) -> float:
        """Distance along the back cone where the flat faces start."""
        need = 1.05 * self.inside / (self.k * math.cos(self.delta))
        v = max(self.root - self.rim, need, 0.1 * self.root)
        if v >= self.root:
            raise GearError("Gear {n}: the bore cuts into the teeth", n=0)
        return v

    def on_back(self, v: float) -> Point:
        """Radius and z of a point of the back cone."""
        return v * math.cos(self.delta), self.back + v * math.sin(self.delta)

    def on_front(self, v: float) -> Point:
        r, z = self.on_back(v)
        return self.k * r, self.height + self.k * (z - self.height)

    def in_plane(self, p: Point) -> Point3:
        """Point (across, along the back cone) of the plane that touches the back cone at +Y."""
        return p[0], p[1] * math.cos(self.delta), self.back + p[1] * math.sin(self.delta)

    def project(self, p: Point) -> Point3:
        """From that plane to the back cone, on the straight line to the apex."""
        x, y, z = self.in_plane(p)
        s = (self.height - self.back) / (math.tan(self.delta) * math.hypot(x, y) - (z - self.height))
        return s * x, s * y, self.height + s * (z - self.height)

    def top(self) -> float:
        """Radius of the virtual flank whose projection lies on the tip cone."""
        want = self.on_back(self.tip)[0]
        lo, hi = self.space.r_form, self.tip * 1.2
        for _ in range(60):
            mid = (lo + hi) / 2
            x, y, _ = self.project(self.space.flank.at(mid))
            lo, hi = (mid, hi) if math.hypot(x, y) < want else (lo, mid)
        return lo

    def cut(self) -> list:
        """Closed loop of the tooth space in the touching plane, a little higher than the teeth."""
        r = self.top() + 0.25 * self.m
        chain = self.space.chain(r)
        a = self.space.flank.angle(r)
        return [*chain, Arc((0, 0), r, math.pi / 2 + a, math.pi / 2 - a)]

    def tip_angle(self) -> float:
        """Half the angle of a tooth space at the tip, about the gear axis."""
        x, y, _ = self.project(self.space.flank.at(self.top()))
        return math.atan2(x, y)

    def loop(self, detail: int = 1) -> list[Point3]:
        """Toothed outline on the back cone, counter-clockwise."""
        one = [self.project(p) for p in flatten(self.space.chain(self.top()), math.radians(5 / detail))]
        r, z = self.on_back(self.tip)
        a, half = self.tip_angle(), math.pi / self.z
        n = max(1, math.ceil((2 * half - 2 * a) / math.radians(2 / detail)))
        for i in range(1, n):
            t = math.pi / 2 + a + (2 * half - 2 * a) * i / n
            one.append((r * math.cos(t), r * math.sin(t), z))
        out = []
        for i in range(self.z):
            out += [(x, y, p[2]) for p, (x, y) in zip(one, rotated([q[:2] for q in one], 2 * half * i), strict=True)]
        return out

    def turn(self, t: float) -> float:
        """Of the teeth where they are t times as far from the apex as at the large end."""
        return self.spiral * math.log(t)

    def scaled(self, p: Point3, t: float) -> Point3:
        """The place to which a point of the large end moves along its tooth."""
        a = self.turn(t)
        c, s = t * math.cos(a), t * math.sin(a)
        return c * p[0] - s * p[1], s * p[0] + c * p[1], self.height + t * (p[2] - self.height)

    def small(self, pts: list[Point3]) -> list[Point3]:
        """The same outline at the small end."""
        return [self.scaled(p, self.k) for p in pts]

    def sections(self) -> list[tuple[Point3, list[list[Point3]]]]:
        """For the lofted cut of spiral teeth: planes that touch the cones like the back cone, each with a
        point of the pitch cone and the pieces of one tooth space. The plane is square to the line from
        this point to the apex. The first one touches the back cone, the last one lies behind the front."""
        last = 0.96 * self.k
        n = max(5, min(12, math.ceil(abs(self.turn(last)) / math.radians(6)) + 2))
        n_y, n_z = -math.sin(self.delta), math.cos(self.delta)  # towards the apex
        pieces = [s.flat() if not isinstance(s, Arc) else s.flat(abs(s.a1 - s.a0) / 4) for s in self.cut()]
        out = []
        for i in range(n):
            here = last ** (i / (n - 1))
            turn = self.turn(here)
            c, s = math.cos(turn), math.sin(turn)

            def meet(q: Point, here: float = here, turn: float = turn) -> Point3:
                """Where the tooth line through a point of the large end crosses the plane."""
                x, y, z = self.project(q)

                def beside(t: float) -> float:
                    a = self.turn(t) - turn
                    return t * (n_y * (x * math.sin(a) + y * math.cos(a)) + n_z * (z - self.height)) + here * self.cone

                lo, hi = 0.8 * here, 1.25 * here
                for _ in range(50):
                    mid = (lo + hi) / 2
                    lo, hi = (mid, hi) if beside(mid) > 0 else (lo, mid)
                return self.scaled((x, y, z), lo)

            middle = -s * here * self.r, c * here * self.r, self.height * (1 - here)
            out.append((middle, [[meet(q) for q in piece] for piece in pieces]))
        return out

    @property
    def faces(self) -> tuple[float, float]:
        """z of the flat back and front face."""
        return self.on_back(self.inner)[1], self.on_front(self.inner)[1]

    def volume(self, detail: int = 1) -> float:
        """Without bore and hub. Every plane that touches the back cone is `cone` away from the apex."""
        r, _ = self.on_back(self.inner)
        section = area([p[:2] for p in self.loop(detail)]) - math.pi * r * r
        z0, z1 = self.faces
        teeth = (1 - self.k**3) / 3 * self.cone * section / math.cos(self.delta)
        return teeth + math.pi / 3 * (z1 - z0) * r * r * (1 + self.k + self.k**2)
