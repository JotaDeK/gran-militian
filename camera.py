"""cámara 2d: sigue al grupo con suavizado, zoom dinámico y sacudida."""
import math
import random

from pygame.math import Vector2

from settings import SCREEN_H, SCREEN_W


class Camera:
    MAX_ZOOM = 1.15

    def __init__(self, world_w, world_h):
        self.ww, self.wh = world_w, world_h
        self.center = Vector2(world_w / 2, world_h / 2)
        self.zoom = 1.0
        self.trauma = 0.0
        self.kick = Vector2()
        self.shake_on = True
        self.zmin = max(SCREEN_H / world_h, SCREEN_W / world_w, 0.55)
        self._origin = (0, 0)
        self._compute_origin()

    # --- efectos
    def add_trauma(self, amount):
        self.trauma = min(1.0, self.trauma + amount)

    def add_kick(self, vec):
        self.kick += Vector2(vec)

    # --- actualización
    def snap(self, points):
        if points:
            self.center = Vector2(sum(p.x for p in points) / len(points), sum(p.y for p in points) / len(points))
        self._compute_origin()

    def update(self, dt, points, bias=None):
        tz = 1.0
        if points:
            cx = sum(p.x for p in points) / len(points)
            cy = sum(p.y for p in points) / len(points)
            target = Vector2(cx, cy)
            if len(points) > 1:
                dx = max(p.x for p in points) - min(p.x for p in points)
                dy = max(p.y for p in points) - min(p.y for p in points)
                span = max(dx, dy * 1.35)
                nearest = min(
                    math.hypot(a.x - b.x, a.y - b.y)
                    for i, a in enumerate(points)
                    for b in points[i + 1:]
                ) if len(points) > 1 else 0

                base = min(1.0, SCREEN_W / (dx + 620), SCREEN_H / (dy + 380))
                if span > SCREEN_W * 1.85:
                    # Vuelve a acercarse progresivamente cuando el grupo está extremadamente separado.
                    base = min(1.0, max(base + 0.16, 0.78))
                    if nearest < 420:
                        # Hay dos o más jugadores próximos: conserva el alejamiento para enseñar el combate local.
                        base = min(base, 0.58)
                tz = base
            if bias:
                target += bias
            tz = max(self.zmin, min(self.MAX_ZOOM, tz))
            self.center += (target - self.center) * (1 - math.exp(-dt * 5.5))
        self.zoom += (tz - self.zoom) * (1 - math.exp(-dt * 2.5))
        self.zoom = max(self.zmin, min(self.MAX_ZOOM, self.zoom))
        self.trauma = max(0.0, self.trauma - dt * 1.5)
        self.kick *= math.exp(-dt * 9)
        self._compute_origin()

    def view_size(self):
        return int(SCREEN_W / self.zoom), int(SCREEN_H / self.zoom)

    def _compute_origin(self):
        vw, vh = self.view_size()
        ox = self.center.x - vw / 2
        oy = self.center.y - vh / 2
        ox = (self.ww - vw) / 2 if vw >= self.ww else max(0, min(self.ww - vw, ox))
        oy = (self.wh - vh) / 2 if vh >= self.wh else max(0, min(self.wh - vh, oy))
        if self.shake_on:
            s = (self.trauma ** 2) * 24
            ox += random.uniform(-1, 1) * s + self.kick.x
            oy += random.uniform(-1, 1) * s + self.kick.y
        self._origin = (round(ox), round(oy))

    @property
    def origin(self):
        return self._origin

    def to_world(self, sx, sy):
        vw, vh = self.view_size()
        return Vector2(self._origin[0] + sx * vw / SCREEN_W, self._origin[1] + sy * vh / SCREEN_H)

    def to_screen(self, wx, wy):
        vw, vh = self.view_size()
        return ((wx - self._origin[0]) * SCREEN_W / vw, (wy - self._origin[1]) * SCREEN_H / vh)
