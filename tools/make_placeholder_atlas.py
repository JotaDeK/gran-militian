"""Genera un atlas de sprites TEMPORAL (atlas.png + atlas.json) dibujado con código.

Sirve para probar el juego sin arte. Cuando tengas tu spritesheet real:
  1) reemplaza assets/img/atlas.png,
  2) usa  python tools/slice_sheet.py  para obtener los rects,
  3) edita assets/img/atlas.json con los nombres que el juego espera.
(La lista completa de nombres está en este archivo y en el README.)
"""
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pygame  # noqa: E402

from settings import ATLAS_JSON, ATLAS_PNG  # noqa: E402

OUT = (26, 30, 38)
SKIN = (250, 205, 160)

SKINS = {
    "p1": dict(body=(47, 128, 230), helmet=(96, 104, 48), sc=1.0),
    "p2": dict(body=(232, 76, 60), helmet=(128, 44, 36), sc=1.0),
    "soldier": dict(body=(150, 118, 72), helmet=(92, 84, 58), sc=1.0),
    "sniper": dict(body=(58, 104, 84), helmet=(32, 58, 48), sc=1.0, hood=True),
    "flyer": dict(body=(138, 74, 170), helmet=(70, 42, 92), sc=1.0, pack=(240, 190, 40)),
    "heavy": dict(body=(112, 118, 130), helmet=(66, 72, 84), sc=1.3),
    "boss": dict(body=(176, 42, 42), helmet=(226, 184, 44), sc=1.7),
}


def box(s, rect, col, r=3, w=2):
    pygame.draw.rect(s, OUT, rect, border_radius=r)
    inner = pygame.Rect(rect).inflate(-w * 2, -w * 2)
    if inner.w > 0 and inner.h > 0:
        pygame.draw.rect(s, col, inner, border_radius=max(0, r - 1))


def soldier(cfg, mode="idle", phase=0.0):
    sc = cfg["sc"]
    W, H = int(40 * sc), int(48 * sc)
    s = pygame.Surface((W, H), pygame.SRCALPHA)
    S = lambda v: int(round(v * sc))  # noqa: E731

    def R(x, y, w, h):
        return pygame.Rect(S(x), S(y), max(1, S(w)), max(1, S(h)))

    legc = (52, 56, 66)
    if mode == "run":
        a = math.sin(phase)
        b = -a
        la = R(12 + a * 4, 34, 7, 14 - max(0, a) * 5)
        lb = R(21 + b * 4, 34, 7, 14 - max(0, b) * 5)
    elif mode == "air":
        la, lb = R(10, 34, 7, 10), R(23, 34, 7, 8)
    else:
        la, lb = R(12, 34, 7, 14), R(21, 34, 7, 14)
    pack = cfg.get("pack", (140, 150, 150))
    box(s, R(2, 19, 10, 19), pack, 2)
    box(s, R(4, 37, 6, 4), (60, 60, 70), 1, 1)
    box(s, la, legc, 2, 1)
    box(s, lb, legc, 2, 1)
    box(s, R(11, 21, 19, 15), cfg["body"], 3)
    pygame.draw.line(s, OUT, (S(12), S(32)), (S(28), S(32)), max(1, S(2)))
    if cfg.get("hood"):
        pygame.draw.polygon(s, OUT, [(S(6), S(16)), (S(18), S(2)), (S(22), S(8)), (S(14), S(22))])
        pygame.draw.polygon(s, cfg["helmet"], [(S(8), S(16)), (S(18), S(4)), (S(20), S(9)), (S(14), S(20))])
    c = (S(21), S(13))
    pygame.draw.circle(s, OUT, c, S(10))
    pygame.draw.circle(s, cfg["helmet"], c, S(8))
    pygame.draw.ellipse(s, SKIN, R(20, 11, 10, 8))
    pygame.draw.circle(s, OUT, (S(26), S(14)), max(1, S(1.6)))
    pygame.draw.line(s, OUT, (S(14), S(11)), (S(30), S(11)), max(1, S(2)))
    meta = dict(pivot=[W / 2, H], points=dict(shoulder=[W / 2, 24 * sc]))
    return s, meta


def arm(cfg):
    sc = cfg["sc"]
    W, H = int(24 * sc), int(11 * sc)
    s = pygame.Surface((W, H), pygame.SRCALPHA)
    S = lambda v: int(round(v * sc))  # noqa: E731
    box(s, pygame.Rect(0, S(1), S(17), S(8)), cfg["body"], 2, 1)
    pygame.draw.circle(s, OUT, (S(18), S(5)), S(4.5))
    pygame.draw.circle(s, SKIN, (S(18), S(5)), S(3))
    return s, dict(pivot=[S(4), S(5)], points=dict(hand=[S(18), S(5)]))


# size, partes (rect, color), pivote (empuñadura), boca del cañón
WEAPON_ART = {
    "pistol": ((22, 15), [((0, 2, 20, 7), (86, 92, 108)), ((3, 7, 6, 8), (50, 54, 64))], (6, 7), (22, 5)),
    "uzi": ((26, 17), [((0, 2, 25, 8), (70, 74, 88)), ((8, 8, 6, 9), (46, 50, 60)), ((20, 3, 6, 3), (150, 150, 160))], (8, 6), (26, 5)),
    "ak47": ((44, 17), [((22, 3, 22, 4), (90, 94, 104)), ((8, 2, 18, 8), (60, 64, 76)), ((0, 3, 10, 8), (140, 90, 50)), ((17, 9, 6, 8), (150, 100, 55))], (15, 6), (44, 5)),
    "shotgun": ((46, 14), [((16, 3, 30, 4), (98, 102, 112)), ((24, 7, 11, 4), (140, 90, 50)), ((0, 3, 18, 8), (140, 90, 50))], (13, 6), (46, 5)),
    "sniper": ((58, 15), [((22, 4, 36, 3), (80, 84, 94)), ((8, 3, 22, 8), (56, 60, 70)), ((26, 0, 14, 4), (30, 34, 44)), ((0, 4, 10, 7), (70, 74, 84))], (16, 7), (58, 5)),
    "bazooka": ((54, 20), [((0, 3, 54, 13), (100, 120, 70)), ((2, 6, 6, 7), (60, 70, 45)), ((40, 4, 4, 11), (230, 190, 50))], (26, 11), (54, 10)),
    "flamethrower": ((42, 18), [((0, 4, 26, 10), (190, 70, 40)), ((26, 7, 14, 4), (110, 114, 124)), ((38, 6, 4, 6), (250, 170, 40)), ((8, 12, 6, 6), (60, 64, 74))], (11, 9), (42, 9)),
    "minigun": ((48, 22), [((17, 3, 31, 14), (88, 92, 104)), ((0, 6, 20, 11), (56, 60, 70)), ((24, 5, 3, 10), (30, 34, 44)), ((34, 5, 3, 10), (30, 34, 44)), ((10, 16, 8, 6), (60, 64, 74))], (12, 11), (48, 10)),
}


def weapon(key):
    (w, h), parts, pivot, muzzle = WEAPON_ART[key]
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    for rect, col in parts:
        box(s, rect, col, 1, 1)
    return s, dict(pivot=list(pivot), points=dict(muzzle=list(muzzle)))


def simple(w, h, draw):
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    draw(s)
    return s, {}


def items():
    out = {}

    def medkit(s):
        box(s, (2, 4, 24, 20), (245, 245, 245), 4)
        pygame.draw.rect(s, (220, 50, 50), (11, 8, 6, 12))
        pygame.draw.rect(s, (220, 50, 50), (8, 11, 12, 6))

    def ammo(s):
        box(s, (2, 6, 24, 18), (90, 110, 60), 3)
        for i in range(4):
            pygame.draw.rect(s, (240, 200, 70), (6 + i * 5, 9, 3, 10))
            pygame.draw.rect(s, (200, 120, 40), (6 + i * 5, 8, 3, 3))

    def shield(s):
        pts = [(14, 2), (25, 6), (23, 18), (14, 26), (5, 18), (3, 6)]
        pygame.draw.polygon(s, OUT, pts)
        pygame.draw.polygon(s, (70, 160, 240), [(14, 5), (22, 8), (20, 17), (14, 23), (8, 17), (6, 8)])
        pygame.draw.line(s, (200, 230, 255), (14, 6), (14, 22), 2)

    def nitro(s):
        pygame.draw.circle(s, OUT, (14, 14), 13)
        pygame.draw.circle(s, (130, 70, 200), (14, 14), 11)
        pygame.draw.polygon(s, (255, 230, 80), [(16, 3), (8, 15), (13, 15), (11, 25), (20, 12), (15, 12)])

    def ghost(s):
        pygame.draw.circle(s, OUT, (14, 12), 12)
        pygame.draw.rect(s, OUT, (2, 12, 24, 14))
        pygame.draw.circle(s, (235, 240, 255), (14, 12), 10)
        pygame.draw.rect(s, (235, 240, 255), (4, 12, 20, 12))
        pygame.draw.circle(s, OUT, (10, 11), 2)
        pygame.draw.circle(s, OUT, (18, 11), 2)

    def crate(s):
        box(s, (1, 4, 26, 21), (140, 98, 58), 3)
        pygame.draw.line(s, OUT, (3, 6), (25, 23), 2)
        pygame.draw.line(s, OUT, (25, 6), (3, 23), 2)
        pygame.draw.rect(s, (245, 155, 20), (11, 11, 6, 6))

    for n, f in dict(medkit=medkit, ammo=ammo, shield=shield, nitro=nitro, ghost=ghost, crate=crate).items():
        out["item_" + n] = simple(28, 28, f)
        out["item_" + n][1].update(pivot=[14, 28])

    def barrel(s):
        box(s, (1, 2, 26, 36), (200, 60, 40), 5)
        pygame.draw.rect(s, OUT, (1, 10, 26, 3))
        pygame.draw.rect(s, OUT, (1, 27, 26, 3))
        pygame.draw.polygon(s, (250, 220, 60), [(14, 14), (20, 25), (8, 25)])
        pygame.draw.rect(s, OUT, (13, 17, 2, 5))
    out["barrel"] = simple(28, 40, barrel)
    out["barrel"][1].update(pivot=[14, 40])
    return out


def projectiles():
    out = {}

    def bullet(col):
        def f(s):
            pygame.draw.ellipse(s, col, (0, 0, 16, 5))
            pygame.draw.ellipse(s, (255, 255, 255), (4, 1, 9, 3))
        return f

    out["bullet"] = simple(16, 5, bullet((255, 210, 70)))
    out["bullet_enemy"] = simple(16, 5, bullet((255, 90, 70)))

    def pellet(s):
        pygame.draw.circle(s, (255, 210, 90), (3, 3), 3)
    out["pellet"] = simple(6, 6, pellet)

    def rocket(s):
        pygame.draw.polygon(s, OUT, [(0, 4), (4, 0), (4, 9)])
        box(s, (4, 1, 16, 7), (210, 210, 220), 2, 1)
        pygame.draw.polygon(s, (230, 70, 50), [(20, 1), (26, 4), (20, 8)])
        pygame.draw.polygon(s, (230, 70, 50), [(4, 0), (8, 0), (4, 3)])
    out["rocket"] = simple(26, 10, rocket)

    def grenade(s):
        pygame.draw.circle(s, OUT, (7, 8), 7)
        pygame.draw.circle(s, (70, 110, 60), (7, 8), 5)
        pygame.draw.rect(s, OUT, (5, 0, 4, 4))
        pygame.draw.rect(s, (200, 200, 60), (9, 1, 3, 2))
    out["grenade"] = simple(15, 15, grenade)

    def cross(s):
        pygame.draw.circle(s, (240, 60, 50), (14, 14), 10, 2)
        for a, b in (((14, 0), (14, 6)), ((14, 22), (14, 28)), ((0, 14), (6, 14)), ((22, 14), (28, 14))):
            pygame.draw.line(s, (240, 60, 50), a, b, 2)
        pygame.draw.circle(s, (255, 255, 255), (14, 14), 1)
    out["crosshair"] = simple(28, 28, cross)
    return out


THEME_TILES = {
    # theme: (top_color, top_edge, fill_color, fill_detail)
    "meadow": ((96, 180, 70), (60, 130, 50), (139, 94, 60), (112, 74, 46)),
    "cave": ((120, 118, 136), (80, 78, 98), (70, 66, 84), (54, 50, 66)),
    "fortress": ((190, 170, 140), (140, 120, 96), (150, 132, 108), (120, 104, 84)),
    "rooftops": ((120, 130, 160), (80, 90, 120), (80, 88, 116), (62, 70, 96)),
    "factory": ((150, 150, 160), (100, 100, 112), (96, 92, 98), (72, 70, 76)),
}


def tiles():
    out = {}
    T = 32
    for theme, (top, edge, fill, det) in THEME_TILES.items():
        f = pygame.Surface((T, T), pygame.SRCALPHA)
        f.fill(fill)
        for (x, y) in ((6, 8), (20, 6), (12, 20), (26, 24), (4, 26)):
            pygame.draw.rect(f, det, (x, y, 5, 4), border_radius=1)
        if theme in ("fortress", "rooftops", "factory"):
            pygame.draw.line(f, det, (0, 15), (T, 15), 2)
            pygame.draw.line(f, det, (16, 0), (16, 15), 2)
            pygame.draw.line(f, det, (8, 15), (8, 31), 2)
            pygame.draw.line(f, det, (24, 15), (24, 31), 2)
        pygame.draw.rect(f, edge, (0, 0, T, T), 1)
        out[f"tile_fill_{theme}"] = (f, {})
        t = f.copy()
        pygame.draw.rect(t, top, (0, 0, T, 9))
        pygame.draw.rect(t, edge, (0, 8, T, 2))
        if theme == "meadow":
            for x in (3, 11, 19, 27):
                pygame.draw.polygon(t, top, [(x, 9), (x + 2, 14), (x + 4, 9)])
        pygame.draw.rect(t, OUT, (0, 0, T, T), 1)
        out[f"tile_top_{theme}"] = (t, {})
    # cintas transportadoras (2 frames por sentido)
    for d, name in ((1, "r"), (-1, "l")):
        for fr in range(2):
            s = pygame.Surface((T, T), pygame.SRCALPHA)
            s.fill((60, 62, 72))
            pygame.draw.rect(s, (40, 42, 50), (0, 0, T, 10))
            for k in range(-1, 5):
                x = int(k * 10 + (fr * 5 if d > 0 else -fr * 5)) % 40 - 8
                pygame.draw.polygon(s, (250, 190, 40), [(x, 1), (x + 6 * d, 5), (x, 9)], 0) if d > 0 else \
                    pygame.draw.polygon(s, (250, 190, 40), [(x + 6, 1), (x, 5), (x + 6, 9)], 0)
            pygame.draw.rect(s, OUT, (0, 0, T, T), 1)
            pygame.draw.circle(s, (130, 134, 146), (6, 22), 4)
            pygame.draw.circle(s, (130, 134, 146), (26, 22), 4)
            out[f"tile_conv_{name}_{fr}"] = (s, {})
    return out


def build():
    sprites = {}
    anims = {}
    for skin, cfg in SKINS.items():
        sprites[f"{skin}_idle"] = soldier(cfg, "idle")
        sprites[f"{skin}_air"] = soldier(cfg, "air")
        frames = []
        for i in range(4):
            n = f"{skin}_run_{i}"
            sprites[n] = soldier(cfg, "run", i * math.pi / 2)
            frames.append(n)
        sprites[f"{skin}_arm"] = arm(cfg)
        anims[f"{skin}_run"] = dict(frames=frames, fps=12)
        anims[f"{skin}_idle"] = dict(frames=[f"{skin}_idle"], fps=1)
        anims[f"{skin}_air"] = dict(frames=[f"{skin}_air"], fps=1)
    for k in WEAPON_ART:
        sprites["wpn_" + k] = weapon(k)
    sprites.update(items())
    sprites.update(projectiles())
    sprites.update(tiles())
    return sprites, anims


def generate(png=ATLAS_PNG, js=ATLAS_JSON):
    sprites, anims = build()
    order = sorted(sprites.items(), key=lambda kv: -kv[1][0].get_height())
    W = 1024
    x = y = 2
    row_h = 0
    placed = {}
    for name, (surf, _) in order:
        w, h = surf.get_size()
        if x + w + 2 > W:
            x, y, row_h = 2, y + row_h + 2, 0
        placed[name] = (x, y)
        x += w + 2
        row_h = max(row_h, h)
    H = y + row_h + 2
    sheet = pygame.Surface((W, H), pygame.SRCALPHA)
    data = {
        "_help": "rect=[x,y,w,h] en el PNG; pivot=punto de anclaje; points=puntos extra; scale=escala del sprite.",
        "image": "atlas.png",
        "global_scale": 1.0,
        "sprites": {},
        "animations": anims,
    }
    for name, (surf, meta) in sprites.items():
        px, py = placed[name]
        sheet.blit(surf, (px, py))
        entry = {"rect": [px, py, surf.get_width(), surf.get_height()]}
        entry.update({k: (v if k != "pivot" else [round(v[0], 2), round(v[1], 2)]) for k, v in meta.items()})
        data["sprites"][name] = entry
    os.makedirs(os.path.dirname(png), exist_ok=True)
    pygame.image.save(sheet, png)
    with open(js, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    print(f"Atlas temporal generado: {png} ({len(sprites)} sprites)")


if __name__ == "__main__":
    generate()
