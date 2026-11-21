"""Carga y manejo de los mapas (tiles + colisiones) y el fondo con parallax."""
import json
import math
import os
import random

import pygame
from pygame.math import Vector2

from settings import MAP_DIR, MAP_RESOURCE_DIR, MAP_INFO, TILE

SOLID = set("#><")

# ------------------------------------------------------------------ fondo
THEMES = {
    "meadow": dict(sky=((84, 160, 232), (205, 232, 250)), sun=True, clouds=True, stars=False,
                   layers=[("hills", (130, 190, 170), .12, 260), ("hills", (88, 156, 108), .25, 190),
                           ("hills", (56, 124, 84), .45, 130)]),
    "cave": dict(sky=((16, 14, 28), (58, 44, 70)), sun=False, clouds=False, stars=False,
                 layers=[("rocks", (44, 38, 62), .12, 300), ("stalac", (34, 30, 50), .2, 240),
                         ("rocks", (28, 24, 42), .4, 180)]),
    "fortress": dict(sky=((74, 62, 120), (248, 160, 110)), sun=True, clouds=True, stars=False,
                     layers=[("towers", (118, 84, 126), .12, 330), ("towers", (88, 60, 96), .25, 260),
                             ("hills", (60, 42, 70), .45, 120)]),
    "rooftops": dict(sky=((10, 14, 42), (74, 62, 128)), sun=False, clouds=False, stars=True,
                     layers=[("city", (36, 40, 84), .12, 340), ("city", (24, 28, 66), .25, 260),
                             ("city", (16, 18, 46), .45, 180)]),
    "factory": dict(sky=((56, 50, 48), (170, 124, 78)), sun=False, clouds=False, stars=False,
                    layers=[("factory", (92, 74, 62), .12, 320), ("factory", (66, 54, 48), .25, 250),
                            ("factory", (44, 36, 34), .45, 170)]),
}
LAYER_W = 1600


def _layer_surface(kind, color, h, seed):
    rng = random.Random(seed)
    s = pygame.Surface((LAYER_W, h), pygame.SRCALPHA)
    dark = tuple(max(0, c - 18) for c in color)
    light = tuple(min(255, c + 22) for c in color)
    if kind == "hills":
        ph = [rng.random() * 6.28 for _ in range(3)]
        pts = [(0, h)]
        for x in range(0, LAYER_W + 1, 16):
            a = 2 * math.pi * x / LAYER_W
            y = h * (0.45 + 0.22 * math.sin(a + ph[0]) + 0.12 * math.sin(3 * a + ph[1]) + 0.06 * math.sin(7 * a + ph[2]))
            pts.append((x, y))
        pts.append((LAYER_W, h))
        pygame.draw.polygon(s, color, pts)
    elif kind in ("rocks", "stalac"):
        pts = [(0, h)]
        x = 0
        while x < LAYER_W:
            pts.append((x, h * (0.35 + 0.4 * rng.random()) if kind == "rocks" else h * 0.05))
            x += rng.randint(40, 110)
        pts.append((LAYER_W, h))
        if kind == "stalac":                      # estalactitas colgando
            for x in range(0, LAYER_W, 70):
                w = rng.randint(24, 50)
                d = rng.randint(h // 3, int(h * 0.8))
                pygame.draw.polygon(s, color, [(x, 0), (x + w, 0), (x + w // 2, d)])
        else:
            pygame.draw.polygon(s, color, pts)
    elif kind == "towers":
        x = 0
        while x < LAYER_W - 80:
            w = rng.randint(50, 110)
            th = rng.randint(h // 3, h - 20)
            pygame.draw.rect(s, color, (x, h - th, w, th))
            for i in range(0, w, 16):
                pygame.draw.rect(s, color, (x + i, h - th - 10, 9, 10))
            pygame.draw.polygon(s, light, [(x + w // 2 - 14, h - th - 10), (x + w // 2 + 14, h - th - 10), (x + w // 2, h - th - 46)])
            pygame.draw.rect(s, dark, (x + w // 2 - 4, h - th + 24, 8, 18))
            x += w + rng.randint(30, 120)
    elif kind == "city":
        x = 0
        while x < LAYER_W - 60:
            w = rng.randint(50, 120)
            th = rng.randint(h // 3, h - 10)
            pygame.draw.rect(s, color, (x, h - th, w, th))
            for wy in range(h - th + 10, h - 12, 18):
                for wx in range(x + 8, x + w - 10, 14):
                    if rng.random() < 0.28:
                        pygame.draw.rect(s, (250, 220, 120), (wx, wy, 6, 8))
            x += w + rng.randint(4, 30)
    elif kind == "factory":
        x = 0
        while x < LAYER_W - 100:
            w = rng.randint(80, 170)
            th = rng.randint(h // 3, int(h * 0.75))
            pygame.draw.rect(s, color, (x, h - th, w, th))
            for cx in (x + 14, x + w - 30):
                ch = rng.randint(40, 110)
                pygame.draw.rect(s, dark, (cx, h - th - ch, 16, ch))
                pygame.draw.rect(s, light, (cx - 3, h - th - ch, 22, 6))
            pygame.draw.circle(s, dark, (x + w // 2, h - th // 2), 22, 5)
            x += w + rng.randint(10, 60)
    return s


class Background:
    def __init__(self, theme, world_h):
        cfg = THEMES[theme]
        self.cfg = cfg
        self.world_h = world_h
        top, bot = cfg["sky"]
        self.sky = pygame.Surface((4, 256))
        for y in range(256):
            k = y / 255
            self.sky.fill(tuple(int(top[i] + (bot[i] - top[i]) * k) for i in range(3)), (0, y, 4, 1))
        self._sky_cache = (None, None)
        self.layers = []
        for i, (kind, color, fac, h) in enumerate(cfg["layers"]):
            self.layers.append((_layer_surface(kind, color, h, sum(map(ord, theme)) * 10 + i), fac, kind))
        rng = random.Random(3)
        self.stars = [(rng.randint(0, LAYER_W), rng.randint(0, 500), rng.random()) for _ in range(90)]
        self.clouds = [(rng.randint(0, 2400), rng.randint(20, 260), rng.uniform(.6, 1.4), rng.uniform(8, 22)) for _ in range(9)]

    def draw(self, surf, off, t):
        vw, vh = surf.get_size()
        if self._sky_cache[0] != (vw, vh):
            self._sky_cache = ((vw, vh), pygame.transform.smoothscale(self.sky, (vw, vh)))
        surf.blit(self._sky_cache[1], (0, 0))
        ox, oy = off
        cfg = self.cfg
        if cfg["stars"]:
            for x, y, b in self.stars:
                tw = 150 + int(100 * math.sin(t * 2 + b * 9))
                sx = (x - ox * 0.03) % LAYER_W
                if sx < vw and y < vh:
                    surf.fill((tw, tw, min(255, tw + 30)), (sx, y, 2, 2))
        if cfg["sun"]:
            pygame.draw.circle(surf, (255, 244, 200), (int(vw * .8), int(vh * .2)), 54)
            pygame.draw.circle(surf, (255, 252, 230), (int(vw * .8), int(vh * .2)), 40)
        if cfg["clouds"]:
            for cx, cy, sc, sp in self.clouds:
                x = (cx + t * sp - ox * 0.06) % (vw + 400) - 200
                y = cy - oy * 0.03
                for dx, dy, r in ((0, 0, 24), (26, -8, 30), (56, 0, 24), (28, 8, 22)):
                    pygame.draw.circle(surf, (255, 255, 255), (int(x + dx * sc), int(y + dy * sc)), int(r * sc))
        max_oy = max(0, self.world_h - vh)
        for img, fac, kind in self.layers:
            lh = img.get_height()
            sx = int(-(ox * fac) % LAYER_W)
            if kind == "stalac":
                y = int(-20 + (max_oy - oy) * fac * 0.2)
            else:
                y = int(vh - lh + (max_oy - oy) * fac)
            x = sx - LAYER_W
            while x < vw:
                surf.blit(img, (x, y))
                x += LAYER_W


# ------------------------------------------------------------------ nivel
class Level:
    def __init__(self, index, atlas):
        resource_file = os.path.join(MAP_RESOURCE_DIR, f"map{index + 1}.json")
        generated_file = os.path.join(MAP_DIR, f"map{index + 1}.json")
        map_file = resource_file if os.path.exists(resource_file) else generated_file
        with open(map_file, encoding="utf-8") as f:
            data = json.load(f)
        self.index = index
        self.name = data["name"]
        self.theme = data["theme"]
        # convertir cada fila a una lista mutable permite destruir bloques dinámicamente.
        self.tiles = [list(row) for row in data["tiles"]]
        self.h = len(self.tiles)
        self.w = len(self.tiles[0])
        self.open_bottom = data.get("open_bottom", False)
        self.pixel_w, self.pixel_h = self.w * TILE, self.h * TILE
        feet = lambda p: Vector2(p[0] * TILE + TILE // 2, (p[1] + 1) * TILE)  # noqa: E731
        self.player_spawns = [feet(p) for p in data["player_spawns"]]
        self.enemy_spawns = [feet(p) for p in data["enemy_spawns"]]
        self.perches = [feet(p) for p in data.get("perches", [])] or self.enemy_spawns
        self.item_spawns = [feet(p) for p in data["items"]]
        self.barrel_spawns = [feet(p) for p in data.get("barrels", [])]
        self.atlas = atlas
        self.conveyors = []
        self._prerender()
        self.bg = Background(self.theme, self.pixel_h)

    # --- consulta de tiles
    def char(self, tx, ty):
        if 0 <= tx < self.w and 0 <= ty < self.h:
            return self.tiles[ty][tx]
        return None

    def solid_tile(self, tx, ty):
        if tx < 0 or tx >= self.w or ty < 0:
            return True
        if ty >= self.h:
            return not self.open_bottom
        return self.tiles[ty][tx] in SOLID

    def solid_at(self, px, py):
        return self.solid_tile(int(px // TILE), int(py // TILE))

    def rects_in(self, rect):
        out = []
        for ty in range(rect.top // TILE, (rect.bottom - 1) // TILE + 1):
            for tx in range(rect.left // TILE, (rect.right - 1) // TILE + 1):
                if self.solid_tile(tx, ty):
                    out.append(pygame.Rect(tx * TILE, ty * TILE, TILE, TILE))
        return out

    def conveyor_at(self, px, py):
        c = self.char(int(px // TILE), int(py // TILE))
        return 1 if c == ">" else -1 if c == "<" else 0

    def line_clear(self, a, b):
        """True si no hay bloques entre a y b (línea de visión)."""
        a, b = Vector2(a), Vector2(b)
        d = a.distance_to(b)
        n = int(d // 12) + 1
        for i in range(1, n):
            p = a.lerp(b, i / n)
            if self.solid_at(p.x, p.y):
                return False
        return True

    # --- dibujo
    def _prerender(self):
        a = self.atlas
        self.surf = pygame.Surface((self.pixel_w, self.pixel_h), pygame.SRCALPHA)
        top = a.tile(f"tile_top_{self.theme}")
        fill = a.tile(f"tile_fill_{self.theme}")
        for ty, row in enumerate(self.tiles):
            for tx, c in enumerate(row):
                if c == "#":
                    above = self.solid_tile(tx, ty - 1) and ty > 0
                    self.surf.blit(fill if above else top, (tx * TILE, ty * TILE))
                elif c in "><":
                    self.conveyors.append((tx, ty, 1 if c == ">" else -1))

    def draw(self, surf, off, t):
        ox, oy = off
        vw, vh = surf.get_size()
        view = pygame.Rect(ox, oy, vw, vh).clip(self.surf.get_rect())
        if view.w > 0 and view.h > 0:
            surf.blit(self.surf, (view.x - ox, view.y - oy), view)
        fr = int(t * 8) % 2
        for tx, ty, d in self.conveyors:
            x, y = tx * TILE - ox, ty * TILE - oy
            if -TILE < x < vw and -TILE < y < vh:
                surf.blit(self.atlas.tile(f"tile_conv_{'r' if d > 0 else 'l'}_{fr}"), (x, y))

    def spawn_points(self, n):
        """Puntos de aparición repartidos por el mapa (hasta ``n``) para partidas de muchos jugadores.

        Empieza por los spawns del mapa y añade suelos libres lejanos entre sí, de modo que
        10 jugadores no aparezcan unos encima de otros.
        """
        chosen = [Vector2(p) for p in self.player_spawns]
        if len(chosen) >= n:
            return chosen[:n]
        candidates = []
        for ty in range(3, self.h):
            for tx in range(2, self.w - 2):
                if self.tiles[ty][tx] != "#":
                    continue
                if any(self.solid_tile(x, y) for x in (tx - 1, tx, tx + 1) for y in (ty - 1, ty - 2)):
                    continue
                candidates.append(Vector2(tx * TILE + TILE // 2, ty * TILE))
        for p in self.enemy_spawns:
            candidates.append(Vector2(p))
        while len(chosen) < n and candidates:
            best = max(candidates, key=lambda c: min((c.distance_to(q) for q in chosen), default=1e9))
            chosen.append(best)
            candidates.remove(best)
        while len(chosen) < n:
            chosen.append(Vector2(self.player_spawns[len(chosen) % len(self.player_spawns)]))
        return chosen

    def remove_tile(self, tx, ty):
        if 0 <= tx < self.w and 0 <= ty < self.h:
            self.tiles[ty][tx] = "."
            self.conveyors = []
            self._prerender()
