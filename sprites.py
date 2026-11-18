"""Atlas de sprites (mapa de sprites).

Todo el arte del juego se pide por NOMBRE a este módulo. El atlas es una imagen
(`assets/img/atlas.png`) más un JSON (`assets/img/atlas.json`) que dice dónde está
cada sprite dentro de la imagen:

    "sprites": {
      "p1_idle": {
          "rect":   [x, y, w, h],        # posición dentro del PNG (obligatorio)
          "pivot":  [px, py],            # punto de anclaje (def. centro)
          "scale":  1.0,                 # escala propia del sprite (def. 1)
          "points": {"shoulder": [x, y]} # puntos extra, en píxeles del sprite
      }, ...
    },
    "animations": {"p1_run": {"frames": ["p1_run_0", ...], "fps": 12}},
    "global_scale": 1.0                  # multiplica TODOS los sprites

Para cambiar el arte basta con reemplazar el PNG y editar los rects del JSON.
"""
import json
import math

import pygame
from pygame.math import Vector2

from settings import ATLAS_JSON, ATLAS_PNG, TILE


def blit_rotated(dst, img, pos, pivot, angle_deg):
    """Dibuja `img` rotada `angle_deg` (antihorario, como pygame) alrededor de `pivot`,
    de modo que el pivote quede exactamente en `pos`."""
    pos = Vector2(pos)
    pivot = Vector2(pivot)
    rect = img.get_rect(topleft=(pos.x - pivot.x, pos.y - pivot.y))
    offset = pos - Vector2(rect.center)
    rotated_offset = offset.rotate(-angle_deg)
    rimg = pygame.transform.rotate(img, angle_deg)
    center = (pos.x - rotated_offset.x, pos.y - rotated_offset.y)
    dst.blit(rimg, rimg.get_rect(center=(round(center[0]), round(center[1]))))


class Atlas:
    def __init__(self, png=ATLAS_PNG, js=ATLAS_JSON):
        self.sheet = pygame.image.load(png).convert_alpha()
        with open(js, encoding="utf-8") as f:
            data = json.load(f)
        self.sprites = data.get("sprites", {})
        self.anims = data.get("animations", {})
        self.global_scale = float(data.get("global_scale", 1.0))
        self._cache = {}
        self._tiles = {}
        self._warned = set()

    # ------------------------------------------------------------ consulta
    def has(self, name):
        return name in self.sprites

    def _scale(self, name, scale):
        return self.sprites.get(name, {}).get("scale", 1.0) * self.global_scale * scale

    def get(self, name, flip_x=False, flip_y=False, scale=1.0, angle=0):
        key = (name, flip_x, flip_y, round(scale, 3), int(angle))
        img = self._cache.get(key)
        if img is None:
            img = self._build(name, flip_x, flip_y, scale, angle)
            self._cache[key] = img
        return img

    def _build(self, name, flip_x, flip_y, scale, angle):
        meta = self.sprites.get(name)
        if meta is None:
            if name not in self._warned:
                self._warned.add(name)
                print(f"[atlas] sprite no encontrado: {name}")
            img = pygame.Surface((20, 20))
            img.fill((255, 0, 255))
            pygame.draw.rect(img, (0, 0, 0), (0, 0, 10, 10))
            pygame.draw.rect(img, (0, 0, 0), (10, 10, 10, 10))
            return img.convert_alpha()
        x, y, w, h = meta["rect"]
        img = self.sheet.subsurface((x, y, w, h))
        s = self._scale(name, scale)
        if abs(s - 1.0) > 0.001:
            size = (max(1, round(w * s)), max(1, round(h * s)))
            img = pygame.transform.smoothscale(img, size)
        else:
            img = img.copy()
        if flip_x or flip_y:
            img = pygame.transform.flip(img, flip_x, flip_y)
        if angle:
            img = pygame.transform.rotate(img, angle)
        return img

    def pivot(self, name, flip_x=False, flip_y=False, scale=1.0):
        meta = self.sprites.get(name)
        if not meta:
            return Vector2(10, 10)
        _, _, w, h = meta["rect"]
        px, py = meta.get("pivot", [w / 2, h / 2])
        if flip_x:
            px = w - px
        if flip_y:
            py = h - py
        s = self._scale(name, scale)
        return Vector2(px * s, py * s)

    def point(self, name, key, flip_x=False, flip_y=False, scale=1.0, default=None):
        meta = self.sprites.get(name)
        if not meta or key not in meta.get("points", {}):
            return default
        _, _, w, h = meta["rect"]
        px, py = meta["points"][key]
        if flip_x:
            px = w - px
        if flip_y:
            py = h - py
        s = self._scale(name, scale)
        return Vector2(px * s, py * s)

    def offset(self, name, key, flip_x=False, flip_y=False, scale=1.0, default=None):
        """Vector desde el pivote del sprite hasta el punto `key`."""
        p = self.point(name, key, flip_x, flip_y, scale)
        if p is None:
            return default
        return p - self.pivot(name, flip_x, flip_y, scale)

    def tile(self, name):
        img = self._tiles.get(name)
        if img is None:
            src = self.get(name)
            img = src if src.get_size() == (TILE, TILE) else pygame.transform.smoothscale(src, (TILE, TILE))
            self._tiles[name] = img
        return img

    # ------------------------------------------------------------ animaciones
    def frame(self, anim, t):
        """Nombre del sprite de la animación `anim` en el tiempo normalizado `t` (segundos)."""
        a = self.anims.get(anim)
        if not a:
            return anim
        frames = a["frames"]
        return frames[int(t * a.get("fps", 10)) % len(frames)]
