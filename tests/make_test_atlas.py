"""Atlas HD temático South Park (mismos nombres de sprite y mismo tamaño EN JUEGO que el original).

Los sprites se dibujan a 4x de resolución con sombreado, brillos y contorno suave; en el
atlas.json cada uno lleva "scale": 0.25, así el juego los reduce (smoothscale) a su tamaño real.
Si quieres aún más detalle, sube K a 6 u 8: no hay que tocar nada más.

    python tools/make_southpark_atlas.py                  -> sobrescribe assets/img/atlas.png/json
    python tools/make_southpark_atlas.py out.png out.json -> escribe en otra ruta

skin -> personaje: p1 Cartman · p2 Kyle · soldier Stan · sniper Kenny · flyer Butters · heavy Randy · boss Sr. Hankey
"""
import json
import math
import os
import random
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pygame  # noqa: E402

from settings import ATLAS_JSON, ATLAS_PNG  # noqa: E402

K = 4                      # factor de supersampling
OUT = (34, 28, 44)         # contorno oscuro con matiz violeta (más suave que negro puro)
SKIN = (254, 224, 188)
SNOW = (247, 251, 255)


def darker(c, f=0.74):
    return tuple(int(v * f) for v in c[:3])


def lighter(c, f=0.45):
    return tuple(int(v + (255 - v) * f) for v in c[:3])


class Cv:
    """Lienzo en 'unidades de diseño' (du); k = píxeles por du."""
    def __init__(self, w, h, k):
        self.k = k
        self.W, self.H = int(math.ceil(w * k)), int(math.ceil(h * k))
        self.s = pygame.Surface((self.W, self.H), pygame.SRCALPHA)

    def R(self, x, y, w, h):
        return pygame.Rect(round(x * self.k), round(y * self.k), max(1, round(w * self.k)), max(1, round(h * self.k)))

    def P(self, x, y):
        return (round(x * self.k), round(y * self.k))

    def layer(self):
        return pygame.Surface((self.W, self.H), pygame.SRCALPHA)


def part(cv, shape, color, shade=None, hi=None, ow=0.8, shade_col=None, hi_col=None):
    """Dibuja una pieza: silueta + sombra + brillo recortados a la silueta + contorno suave."""
    L = cv.layer()
    shape(L, color)
    mask = pygame.mask.from_surface(L)
    if shade or hi:
        mk = L.copy()
        mk.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGB_ADD)
        for fn, col in ((shade, shade_col or darker(color)), (hi, hi_col or lighter(color))):
            if fn:
                t = cv.layer()
                fn(t, col)
                t.blit(mk, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
                L.blit(t, (0, 0))
    if ow > 0:
        sil = mask.to_surface(setcolor=OUT + (255,), unsetcolor=(0, 0, 0, 0))
        r = ow * cv.k
        for rr_ in (r, r * 0.55):
            for a in range(16):
                ang = a * math.pi / 8
                cv.s.blit(sil, (round(rr_ * math.cos(ang)), round(rr_ * math.sin(ang))))
    cv.s.blit(L, (0, 0))


def S_rr(cv, x, y, w, h, r):
    rect, br = cv.R(x, y, w, h), round(r * cv.k)
    return lambda L, c: pygame.draw.rect(L, c, rect, border_radius=br)


def S_ell(cv, x, y, w, h):
    rect = cv.R(x, y, w, h)
    return lambda L, c: pygame.draw.ellipse(L, c, rect)


def S_poly(cv, pts):
    pp = [cv.P(*p) for p in pts]
    return lambda L, c: pygame.draw.polygon(L, c, pp)


def rr(cv, x, y, w, h, col, r=1.5, ow=0.8, shade=0.45, hi=True):
    sh = (lambda L, c: pygame.draw.rect(L, c, cv.R(x, y + h * (1 - shade), w, h * shade + 1))) if shade else None
    if hi:
        if w > h * 1.8:
            hr = cv.R(x + h * 0.35, y + h * 0.12, max(0.5, w - h * 0.7), max(0.4, h * 0.22))
        else:
            hr = cv.R(x + w * 0.14, y + h * 0.1, max(0.4, w * 0.2), h * 0.55)
        hif = lambda L, c: pygame.draw.rect(L, c, hr, border_radius=round(0.4 * cv.k))  # noqa: E731
    else:
        hif = None
    part(cv, S_rr(cv, x, y, w, h, r), col, sh, hif, ow)


def ell(cv, x, y, w, h, col, ow=0.8, shade=True, hi=True):
    rect = cv.R(x, y, w, h)
    off = cv.R(x - w * 0.14, y - h * 0.16, w, h)

    def sh(L, c):
        pygame.draw.ellipse(L, c, rect)
        pygame.draw.ellipse(L, (0, 0, 0, 0), off)

    hr = cv.R(x + w * 0.2, y + h * 0.13, w * 0.26, h * 0.2)
    part(cv, S_ell(cv, x, y, w, h), col, sh if shade else None,
         (lambda L, c: pygame.draw.ellipse(L, c, hr)) if hi else None, ow)


def poly(cv, pts, col, ow=0.8):
    part(cv, S_poly(cv, pts), col, None, None, ow)


def curve(cv, pts, w=0.7, col=OUT):
    pp = [cv.P(*p) for p in pts]
    pygame.draw.lines(cv.s, col, False, pp, max(1, round(w * cv.k)))
    for p in (pp[0], pp[-1]):
        pygame.draw.circle(cv.s, col, p, max(1, round(w * cv.k / 2)))


def dot(cv, x, y, r, col):
    pygame.draw.circle(cv.s, col, cv.P(x, y), max(1, round(r * cv.k)))


def bez(p0, p1, p2, n=10):
    return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
             (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]) for t in [i / (n - 1) for i in range(n)]]


def fluff(cv, cx, cy, r, col, n=7, bump=0.45):
    """Pompón / pelaje: cúmulo de círculos."""
    def shape(L, c):
        pygame.draw.circle(L, c, cv.P(cx, cy), round(r * cv.k))
        for i in range(n):
            a = i * 2 * math.pi / n
            pygame.draw.circle(L, c, cv.P(cx + math.cos(a) * r * 0.85, cy + math.sin(a) * r * 0.85), round(r * bump * cv.k))
    hr = cv.R(cx - r * 0.7, cy - r * 0.8, r * 0.7, r * 0.6)
    part(cv, shape, col, lambda L, c: pygame.draw.rect(L, c, cv.R(cx - r * 2, cy + r * 0.25, r * 4, r * 2)),
         lambda L, c: pygame.draw.ellipse(L, c, hr), 0.7)


# ================================================================= PERSONAJES
CHARS = {
    "p1": dict(kind="cartman", sc=1.0, jacket=(216, 54, 50), pants=(124, 84, 50), mitten=(252, 216, 62), collar=(172, 36, 36), wide=True),
    "p2": dict(kind="kyle", sc=1.0, jacket=(242, 130, 38), pants=(54, 62, 96), mitten=(72, 172, 82), collar=(200, 100, 28)),
    "soldier": dict(kind="stan", sc=1.0, jacket=(150, 104, 62), pants=(58, 84, 170), mitten=(120, 60, 52), collar=(110, 74, 44)),
    "sniper": dict(kind="kenny", sc=1.0, jacket=(244, 134, 30), pants=(224, 112, 26), mitten=(190, 98, 24), collar=(176, 110, 60)),
    "flyer": dict(kind="butters", sc=1.0, jacket=(128, 192, 244), pants=(70, 78, 160), mitten=(250, 250, 255), collar=(250, 250, 255),
                  pack=(252, 204, 64)),
    "heavy": dict(kind="randy", sc=1.3, jacket=(188, 148, 100), pants=(104, 108, 124), mitten=(124, 86, 58), collar=(120, 84, 56), wide=True),
    "boss": dict(kind="hankey", sc=1.7, jacket=(124, 80, 38), pants=(96, 60, 30), mitten=(124, 80, 38), collar=(124, 80, 38)),
}


def jetpack(cv, cfg):
    base = cfg.get("pack", (150, 160, 174))
    rr(cv, 4.5, 14.5, 8, 21, darker(base, .78), r=3.6)                       # tanque trasero
    rr(cv, 1.2, 17.5, 8.4, 21, base, r=3.8)                                   # tanque delantero
    rr(cv, 0.8, 24.5, 9.2, 2.2, (66, 72, 88), r=0.8, shade=0, hi=False)       # correas
    rr(cv, 0.8, 31, 9.2, 1.8, (66, 72, 88), r=0.8, shade=0, hi=False)
    poly(cv, [(2.4, 38), (8.6, 38), (9.6, 42.4), (1.4, 42.4)], (62, 66, 80), ow=0.6)
    part(cv, S_ell(cv, 2.2, 41, 6.8, 2.6), (255, 150, 40), None, None, 0.4)   # boquilla con brasa


def legs(cv, cfg, mode, phase):
    pants, boot = cfg["pants"], (38, 32, 44)
    if mode == "run":
        a = math.sin(phase)
        defs = [(12.2 + a * 3.8, max(0, a) * 4.5), (20.8 - a * 3.8, max(0, -a) * 4.5)]
    elif mode == "air":
        defs = [(10.5, 3.2), (22.5, 4.6)]
    else:
        defs = [(12.2, 0), (20.8, 0)]
    wide = cfg.get("wide")
    for i, (lx, lift) in enumerate(defs):
        hgt = 12.2 - lift
        rr(cv, lx, 33.5, 7.2 + (0.8 if wide else 0), hgt, pants if i == 0 else darker(pants, .9), r=2.6)
        rr(cv, lx - 0.4, 44.6 - lift, 10, 3.4, boot, r=1.7, hi=True)


def torso(cv, cfg):
    j, wide = cfg["jacket"], cfg.get("wide")
    x, w = (8.2, 24.6) if wide else (10.4, 20)
    rr(cv, x, 20.2, w, 16.4, j, r=6.2)
    rr(cv, x + 0.4, 33.6, w - 0.8, 3.2, darker(j, .82), r=1.6, shade=0, hi=False)   # dobladillo
    pygame.draw.line(cv.s, darker(j, .55), cv.P(x + w * 0.52, 23.5), cv.P(x + w * 0.52, 34), max(1, round(.55 * cv.k)))  # cierre
    for yy in (27.5, 31):
        dot(cv, x + w * 0.52 + 1.7, yy, 0.55, darker(j, .7))
    ell(cv, x + w * 0.5 - 6.2, 18.4, 12.4, 5.2, cfg["collar"], ow=0.7)                # cuello


def eyes(cv):
    for ex in (19.4, 24.8):
        part(cv, S_ell(cv, ex, 8.0, 5.5, 7.4), (255, 255, 255), None, None, 0.65)
        pygame.draw.ellipse(cv.s, OUT, cv.R(ex + 3.0, 10.6, 1.9, 2.5))
        dot(cv, ex + 3.9, 11.1, 0.32, (255, 255, 255))


def blush(cv, x=26.8, y=16.2):
    t = cv.layer()
    pygame.draw.ellipse(t, (255, 140, 140, 90), cv.R(x - 2.1, y - 1.2, 4.2, 2.4))
    cv.s.blit(t, (0, 0))


def head(cv, cfg, rng):
    kind = cfg["kind"]
    if kind == "cartman":
        ell(cv, 12.6, 15.0, 16.4, 9.4, darker(SKIN, .93), ow=0.7, shade=False, hi=False)     # papada
    if kind == "kenny":
        ell(cv, 9.6, 1.4, 23, 22.2, cfg["jacket"], ow=0.9)                                    # capucha
        ell(cv, 13.8, 5.0, 18.4, 14.2, cfg["collar"], ow=0.7, shade=False, hi=False)          # pelaje
        part(cv, S_ell(cv, 16.4, 7.0, 15, 9.2), SKIN, None, None, 0.7)                       # abertura de cara
    else:
        ell(cv, 10.0, 10.2, 3.8, 5.0, SKIN, ow=0.7, shade=False, hi=False)                    # oreja
        ell(cv, 10.4, 2.4, 21.4, 20.6, SKIN, ow=0.9)
    eyes(cv)
    brow = {"cartman": [[(19, 7.4), (23.8, 8.4)], [(25, 8.4), (30, 6.9)]],
            "stan": [[(19.4, 7.2), (23.8, 7.0)], [(25, 7.0), (30, 7.4)]],
            "kyle": [[(19.4, 7.0), (23.8, 7.0)], [(25, 7.0), (30, 7.4)]],
            "kenny": [[(19.4, 7.9), (23.8, 8.4)], [(25, 8.4), (30, 7.7)]],
            "butters": [[(19.0, 6.0), (23.6, 6.3)], [(25, 6.3), (30, 5.8)]],
            "randy": [[(19.2, 7.0), (23.8, 8.0)], [(25, 8.0), (30, 7.0)]]}.get(kind)
    for b in brow or []:
        curve(cv, b, 0.65)
    if kind == "cartman":
        curve(cv, bez((22, 19.0), (25.5, 20.8), (29.5, 18.2)), 0.75)
        blush(cv)
    elif kind == "kyle":
        curve(cv, bez((22.4, 18.6), (25.5, 20.0), (29, 18.4)), 0.7)
    elif kind == "stan":
        curve(cv, bez((22.6, 18.4), (25.5, 19.8), (29, 18.0)), 0.7)
    elif kind == "butters":
        curve(cv, bez((22.4, 18.0), (25.5, 20.6), (29, 18.0)), 0.7)
        blush(cv, 26.0, 16.2)
        blush(cv, 20.8, 16.2)
    elif kind == "randy":
        curve(cv, bez((22.4, 18.6), (25.5, 19.6), (29, 18.6)), 0.7)
        t = cv.layer()
        for _ in range(26):                                                                    # barba de 3 días
            pygame.draw.circle(t, (110, 80, 60, 130), cv.P(rng.uniform(15, 29), rng.uniform(17.5, 22)), round(.25 * cv.k))
        cv.s.blit(t, (0, 0))


def hat(cv, cfg):
    kind = cfg["kind"]
    if kind in ("cartman", "stan"):
        hc, trim, pom = {"cartman": ((92, 206, 228), (252, 216, 62), (252, 216, 62)),
                         "stan": ((60, 100, 200), (214, 54, 54), (214, 54, 54))}[kind]

        def dome(L, c):
            pygame.draw.ellipse(L, c, cv.R(9.8, 0.8, 23.4, 20))
            pygame.draw.rect(L, (0, 0, 0, 0), cv.R(0, 11.2, 40, 20))

        def ribs(L, c):
            for i in range(7):
                x = 12 + i * 3.2
                pygame.draw.line(L, c, cv.P(x, 3), cv.P(x - (21.5 - x) * 0.18, 10), max(1, round(.4 * cv.k)))
        part(cv, dome, hc, ribs, lambda L, c: pygame.draw.ellipse(L, c, cv.R(12, 2.4, 6, 3)), 0.9)
        rr(cv, 9.2, 8.8, 24.4, 4.4, trim, r=2.0)
        fluff(cv, 21.5, 1.0, 3.4, pom)
    elif kind == "kyle":
        part(cv, S_ell(cv, 18.4, 7.6, 7, 3.2), (226, 108, 36), None, None, 0.5)                # rizo pelirrojo

        def dome(L, c):
            pygame.draw.ellipse(L, c, cv.R(9.6, 0.4, 23.8, 20.6))
            pygame.draw.rect(L, (0, 0, 0, 0), cv.R(0, 10.8, 40, 20))
        part(cv, dome, (68, 176, 76), lambda L, c: pygame.draw.rect(L, c, cv.R(0, 6, 40, 6)),
             lambda L, c: pygame.draw.ellipse(L, c, cv.R(12, 2, 8, 3)), 0.9)
        rr(cv, 9.0, 8.6, 25, 4.6, (246, 240, 222), r=2.2)                                     # forro de piel
        for i in range(7):
            dot(cv, 10.4 + i * 3.7, 13.1, 1.1, (246, 240, 222))
        rr(cv, 9.2, 11, 5.4, 10.6, (68, 176, 76), r=2.6)                                       # orejeras
        rr(cv, 27.8, 11, 5, 9, (68, 176, 76), r=2.4)
        fluff(cv, 10.9, 21.6, 2.0, (246, 240, 222), 5)
        fluff(cv, 30.3, 20.0, 1.8, (246, 240, 222), 5)
    elif kind == "butters":
        def hair(L, c):
            pygame.draw.ellipse(L, c, cv.R(10, 1.6, 22, 17))
            pygame.draw.rect(L, (0, 0, 0, 0), cv.R(0, 9.6, 40, 20))
            for x, h in ((13, 3.6), (17, 5), (21.5, 5.6), (26, 4.8), (29.4, 3.2)):
                pygame.draw.polygon(L, c, [cv.P(x - 2.2, 4.4), cv.P(x, 4.4 - h), cv.P(x + 2.2, 4.4)])
        part(cv, hair, (252, 228, 108), lambda L, c: pygame.draw.rect(L, c, cv.R(0, 6.5, 40, 5)),
             lambda L, c: pygame.draw.ellipse(L, c, cv.R(14, 3.4, 6, 2.2)), 0.8)
        poly(cv, [(21, 8.4), (25.5, 8.2), (24, 11.0)], (252, 228, 108), ow=0.5)                # flequillo
    elif kind == "randy":
        def hair(L, c):
            pygame.draw.ellipse(L, c, cv.R(10, 1.4, 22, 17))
            pygame.draw.rect(L, (0, 0, 0, 0), cv.R(0, 9.4, 40, 20))
            for x, h in ((13.5, 2.6), (18, 3.4), (23, 3.8), (27.5, 3.0)):
                pygame.draw.polygon(L, c, [cv.P(x - 2.4, 4.2), cv.P(x + 0.5, 4.2 - h), cv.P(x + 2.4, 4.2)])
        part(cv, hair, (120, 78, 44), lambda L, c: pygame.draw.rect(L, c, cv.R(0, 6.5, 40, 5)),
             lambda L, c: pygame.draw.ellipse(L, c, cv.R(14, 3.2, 7, 2.2)), 0.8)
    # (kenny: la capucha ya se dibujó en head())


def draw_hankey(cv, cfg):
    b = cfg["jacket"]
    rr(cv, 11, 40, 7.4, 8, darker(b, .8), r=3)
    rr(cv, 21.6, 40, 7.4, 8, darker(b, .8), r=3)
    ell(cv, 3.6, 28.4, 32, 16.6, b, ow=0.9)
    ell(cv, 7.2, 18.0, 25, 14.4, lighter(b, .08), ow=0.9)
    ell(cv, 11.4, 9.6, 17, 12.6, lighter(b, .16), ow=0.9)
    part(cv, S_poly(cv, [(17.6, 11), (21.8, 3.2), (24.6, 11)]), lighter(b, .22), None, None, 0.9)
    for x, y, w in ((11, 31, 6), (14.5, 21, 5.5), (15.5, 12, 4.6)):                          # brillos del remolino
        curve(cv, bez((x, y), (x + w / 2, y - 1.6), (x + w, y)), 0.55, lighter(b, .45))
    for ex in (17.2, 23.4):                                                                  # ojos
        part(cv, S_ell(cv, ex, 19.4, 6.3, 8.2), (255, 255, 255), None, None, 0.7)
        pygame.draw.ellipse(cv.s, OUT, cv.R(ex + 3.2, 22.6, 2.2, 2.9))
        dot(cv, ex + 4.2, 23.2, .36, (255, 255, 255))
    curve(cv, [(17, 18.2), (22, 17.4)], 0.7)
    curve(cv, [(23.4, 17.4), (29.4, 18.4)], 0.7)

    def mouth(L, c):
        pygame.draw.ellipse(L, c, cv.R(15.6, 25.6, 15, 9.6))
        pygame.draw.rect(L, (0, 0, 0, 0), cv.R(10, 20, 30, 8.6))
    part(cv, mouth, (140, 36, 40), None, None, 0.7)
    rr(cv, 16.6, 28.5, 13, 2.2, (255, 255, 255), r=0.8, shade=0, hi=False, ow=0.4)           # dientes
    ell(cv, 20.6, 31.4, 5, 2.4, (230, 90, 100), ow=0, shade=False, hi=False)                 # lengua
    part(cv, S_poly(cv, [(11.6, 10.6), (31.6, 10.6), (29, 3.6), (25.4, 0.2), (21.6, 1.6), (17.2, 4.6)]), (216, 42, 48),  # gorro de Santa
         lambda L, c: pygame.draw.rect(L, c, cv.R(0, 6, 40, 8)), None, 0.9)
    rr(cv, 10.6, 9.2, 22.6, 4.4, (250, 250, 255), r=2.1)
    for i in range(6):
        dot(cv, 12 + i * 3.8, 13.0, 1.3, (250, 250, 255))
    fluff(cv, 26.2, 1.6, 2.6, (250, 250, 255), 6)


def character(cfg, mode="idle", phase=0.0):
    sc = cfg["sc"]
    cv = Cv(40, 48, K * sc)
    rng = random.Random(11)
    jetpack(cv, cfg)
    if cfg["kind"] == "hankey":
        draw_hankey(cv, cfg)
    else:
        legs(cv, cfg, mode, phase)
        torso(cv, cfg)
        head(cv, cfg, rng)
        hat(cv, cfg)
    return cv.s, dict(pivot=[cv.W / 2, cv.H], points=dict(shoulder=[cv.W / 2, 24 * sc * K]))


def arm(cfg):
    sc = cfg["sc"]
    cv = Cv(24, 11, K * sc)
    j = cfg["jacket"]
    rr(cv, 0.6, 1.6, 15.2, 8, j, r=3.6)
    rr(cv, 13.2, 1.3, 3.6, 8.6, darker(j, .8) if cfg["kind"] != "butters" else (250, 250, 255), r=1.3, shade=0, hi=False)
    part(cv, S_ell(cv, 16.2, 2.0, 7.2, 7.4), cfg["mitten"], lambda L, c: pygame.draw.rect(L, c, cv.R(15, 6.2, 10, 4)),
         lambda L, c: pygame.draw.ellipse(L, c, cv.R(17.6, 2.8, 3, 1.8)), 0.7)
    part(cv, S_ell(cv, 18.4, 0.5, 3.6, 3.6), cfg["mitten"], None, None, 0.6)                  # pulgar
    return cv.s, dict(pivot=[4 * sc * K, 5.5 * sc * K], points=dict(hand=[18.2 * sc * K, 5.5 * sc * K]))


# ================================================================= ARMAS (lanzabolas de nieve)
def hopper(cv, x, y, w, h):
    """Tolva transparente llena de bolas de nieve."""
    part(cv, S_rr(cv, x, y + h * 0.35, w, h * 0.65, h * 0.3), (170, 214, 244), None,
         lambda L, c: pygame.draw.rect(L, c, cv.R(x + w * .12, y + h * .5, w * .2, h * .35)), 0.5)
    for i in range(3):
        ell(cv, x + w * (0.02 + 0.3 * i), y, w * 0.38, h * 0.62, SNOW, ow=0.45)


def weapon(key):
    W, H = {"pistol": (22, 15), "uzi": (26, 17), "ak47": (44, 17), "shotgun": (46, 14), "sniper": (58, 15),
            "bazooka": (54, 20), "flamethrower": (42, 18), "minigun": (48, 22)}[key]
    cv = Cv(W, H, K)
    O, WD = (255, 140, 30), (152, 102, 62)
    if key == "pistol":
        rr(cv, 4, 7.6, 6.2, 7, (244, 244, 252), r=2)
        rr(cv, 0.6, 2.6, 19.6, 6.2, (72, 172, 234), r=2.4)
        rr(cv, 18.2, 3, 3.2, 5.4, O, r=1.2)
        rr(cv, 9.4, 8.6, 1.4, 3, (40, 40, 50), r=0.6, shade=0, hi=False)
        hopper(cv, 6, 0, 7, 3.6)
        piv, mz = (6, 7), (22, 5.4)
    elif key == "uzi":
        rr(cv, 9.4, 9, 5.6, 8, (74, 74, 204), r=2)
        rr(cv, 0.6, 2.4, 24, 8.4, (252, 204, 44), r=2.6)
        rr(cv, 6, 4.4, 2.6, 4.6, (74, 74, 204), r=1, shade=0, hi=False)
        rr(cv, 22.2, 3.2, 3.6, 5, (212, 218, 228), r=1.4)
        hopper(cv, 8, 0, 8, 3.8)
        piv, mz = (8, 6), (26, 5.6)
    elif key == "ak47":
        rr(cv, 0.6, 3.4, 11, 8.2, WD, r=3)
        rr(cv, 17.4, 9.4, 6, 7.6, (232, 152, 50), r=2)
        rr(cv, 22, 3.4, 22, 3.8, (238, 246, 255), r=1.7)
        rr(cv, 8.2, 2.2, 18.6, 8.2, (86, 174, 234), r=2.4)
        rr(cv, 24.6, 2.8, 10, 5.8, WD, r=2)
        rr(cv, 41.6, 3, 2.6, 4.6, O, r=1)
        hopper(cv, 11, 0, 9, 3.8)
        piv, mz = (15, 6.4), (44, 5.4)
    elif key == "shotgun":
        rr(cv, 0.6, 3.2, 18.4, 8.2, WD, r=3.2)
        rr(cv, 16.4, 2.6, 29.6, 4.4, (214, 224, 240), r=1.8)
        rr(cv, 24, 6.6, 11.4, 4.4, WD, r=2)
        rr(cv, 17, 6.8, 7, 3, (170, 180, 200), r=1.2)
        rr(cv, 43.4, 2.6, 2.6, 4.6, O, r=1)
        piv, mz = (13, 6.2), (46, 4.9)
    elif key == "sniper":
        rr(cv, 0.6, 4.6, 11, 7.6, (96, 64, 44), r=2.6)
        rr(cv, 22, 4.4, 36, 3.2, (238, 246, 255), r=1.5)
        rr(cv, 8.4, 3.2, 22.6, 8, (72, 112, 172), r=2.4)
        rr(cv, 25, 0.2, 15, 4.2, (40, 60, 112), r=2)
        part(cv, S_ell(cv, 38.4, 0.5, 2.6, 3.6), (150, 210, 250), None, None, 0.4)
        rr(cv, 55, 4.2, 3, 3.6, O, r=1)
        curve(cv, [(32, 8), (34, 13), (36, 8)], 0.7)
        piv, mz = (16, 7), (58, 6)
    elif key == "bazooka":
        rr(cv, 0.4, 2.6, 6, 15, (142, 40, 40), r=2.4)
        rr(cv, 1.6, 3.6, 51.6, 13, (206, 62, 52), r=5)
        rr(cv, 40, 3.8, 4.2, 12.6, (252, 234, 92), r=1.4, shade=0, hi=False)
        rr(cv, 46.4, 3.4, 6.6, 13.6, (160, 44, 44), r=2.4)
        rr(cv, 22, 15.4, 6.4, 4.6, (62, 66, 78), r=1.8)
        rr(cv, 30, 0.8, 3, 3.4, (62, 66, 78), r=1, shade=0, hi=False)
        piv, mz = (26, 11), (54, 10.2)
    elif key == "flamethrower":
        rr(cv, 0.6, 3.4, 26.4, 11.4, (74, 174, 74), r=5.4)
        rr(cv, 4, 5, 2.4, 8, (52, 130, 52), r=1, shade=0, hi=False)
        rr(cv, 26, 7, 13, 4.2, (184, 190, 200), r=1.8)
        rr(cv, 37.6, 5.4, 4, 7.4, (252, 172, 42), r=1.6)
        rr(cv, 8, 12, 6, 6, (62, 66, 78), r=1.8)
        curve(cv, bez((22, 3.6), (27, -1), (30, 6.8)), 0.8, (60, 64, 76))
        piv, mz = (11, 9), (42, 9.2)
    else:  # minigun
        for yy in (2.8, 8.3, 13.8):
            rr(cv, 17, yy, 31, 3.8, (122, 192, 242), r=1.7)
        for xx in (24.5, 36):
            rr(cv, xx, 1.8, 3, 16.8, (44, 62, 104), r=1.2, shade=0, hi=False)
        rr(cv, 0.6, 5.6, 20.6, 11.4, (242, 246, 255), r=3.4)
        rr(cv, 10, 16, 7.4, 6, (72, 76, 90), r=2)
        hopper(cv, 4, 0.6, 9, 4.4)
        piv, mz = (12, 11), (48, 10.6)
    return cv.s, dict(pivot=[piv[0] * K, piv[1] * K], points=dict(muzzle=[mz[0] * K, mz[1] * K]))


# ================================================================= PROYECTILES
def snowball(cv, cx, cy, r, tint=(0, 0, 0)):
    base_c = tuple(max(0, min(255, c - t)) for c, t in zip(SNOW, tint))
    ell(cv, cx - r, cy - r, 2 * r, 2 * r, base_c, ow=0.5)
    dot(cv, cx - r * 0.35, cy - r * 0.4, r * 0.18, (255, 255, 255))


def projectiles():
    out = {}
    for name, tint in (("bullet", (0, 0, 0)), ("bullet_enemy", (40, 36, 60))):
        cv = Cv(16, 8, K)
        for x, r, a in ((2.2, 0.8, 120), (4.2, 1.2, 160), (6.6, 1.7, 200)):
            t = cv.layer()
            pygame.draw.circle(t, (200, 226, 250, a), cv.P(x, 4), round(r * K))
            cv.s.blit(t, (0, 0))
        snowball(cv, 11.8, 4, 3.4, tint)
        out[name] = (cv.s, {})
    cv = Cv(6, 6, K)
    snowball(cv, 3, 3, 2.3)
    out["pellet"] = (cv.s, {})
    cv = Cv(26, 10, K)                                                                       # cohete-zanahoria
    for dy in (-3.2, 0, 3.2):
        poly(cv, [(4.6, 5), (0.4, 5 + dy), (3.4, 5 + dy * 0.3)], (84, 190, 70), ow=0.5)
    part(cv, S_poly(cv, [(3.4, 0.6), (25.4, 5), (3.4, 9.4)]), (255, 146, 36),
         lambda L, c: L.fill(c, cv.R(0, 5.6, 30, 6)), lambda L, c: pygame.draw.rect(L, c, cv.R(4, 1.6, 17, 1.4)), 0.7)
    for x in (9, 13.5, 17.5):
        curve(cv, [(x, 3.2), (x + 0.2, 6.6)], 0.5, (214, 98, 18))
    out["rocket"] = (cv.s, {})
    cv = Cv(15, 15, K)                                                                       # granada: bola + petardo
    curve(cv, bez((8.4, 3.6), (9.4, 0.8), (12, 1.4)), 0.6, (90, 70, 40))
    snowball(cv, 7.5, 9, 5.6)
    rr(cv, 5.2, 2.6, 4.4, 3, (214, 50, 50), r=1, shade=0.4)
    dot(cv, 12.2, 1.2, 0.9, (255, 224, 90))
    dot(cv, 12.2, 1.2, 0.4, (255, 255, 255))
    out["grenade"] = (cv.s, {})
    cv = Cv(28, 28, K)                                                                       # mira (copo de nieve)
    red = (244, 70, 56)
    pygame.draw.circle(cv.s, OUT, cv.P(14, 14), round(10.6 * K), round(2.6 * K))
    pygame.draw.circle(cv.s, red, cv.P(14, 14), round(10.6 * K), round(1.6 * K))
    for a in range(3):
        r = a * math.pi / 3
        for c, w in ((OUT, 2.4), (red, 1.3)):
            pygame.draw.line(cv.s, c, cv.P(14 - math.cos(r) * 3.4, 14 - math.sin(r) * 3.4),
                             cv.P(14 + math.cos(r) * 3.4, 14 + math.sin(r) * 3.4), round(w * K * .6))
    for a in (0, 90, 180, 270):
        r = math.radians(a)
        pygame.draw.line(cv.s, red, cv.P(14 + math.cos(r) * 12, 14 + math.sin(r) * 12),
                         cv.P(14 + math.cos(r) * 14, 14 + math.sin(r) * 14), round(1.6 * K))
    out["crosshair"] = (cv.s, {})
    return out


# ================================================================= OBJETOS
def items():
    out = {}

    def new():
        return Cv(28, 28, K)

    cv = new()                                                                               # Cheesy Poofs
    for x, y in ((6.5, 24.4), (21, 25), (11, 26.4)):
        ell(cv, x, y - 2.6, 5, 4.6, (255, 206, 64), ow=0.6)
    bag = [(4, 6.6), (24, 6.6), (25.4, 25.4), (2.6, 25.4)]
    part(cv, S_poly(cv, bag), (252, 150, 32), lambda L, c: pygame.draw.rect(L, c, cv.R(0, 20, 30, 10)),
         lambda L, c: pygame.draw.rect(L, c, cv.R(6, 8, 2.4, 14)), 0.8)
    for i in range(7):
        x = 3.6 + i * 3.4
        poly(cv, [(x, 6.6), (x + 1.7, 3.0), (x + 3.4, 6.6)], (232, 112, 20), ow=0.6)
    ell(cv, 7.2, 10.4, 13.6, 12.2, (255, 214, 72), ow=0.8)
    for ex in (9.6, 14.0):
        part(cv, S_ell(cv, ex, 13, 3.6, 4.6), (255, 255, 255), None, None, 0.5)
        dot(cv, ex + 2.2, 15.6, .55, OUT)
    curve(cv, bez((10.4, 19.2), (13.6, 21.4), (17.2, 19.2)), 0.6)
    out["item_medkit"] = (cv.s, {})

    cv = new()                                                                               # cubeta de bolas de nieve
    for x, y, r in ((7.6, 9.6, 4.6), (14, 6.8, 5), (20.2, 9.8, 4.4)):
        snowball(cv, x, y, r)
    curve(cv, bez((4.4, 12), (14, 0.6), (23.6, 12)), 0.8, (96, 100, 116))
    part(cv, S_poly(cv, [(3, 11.4), (25, 11.4), (22.4, 27.4), (5.6, 27.4)]), (62, 144, 226),
         lambda L, c: pygame.draw.rect(L, c, cv.R(14, 0, 20, 30)), lambda L, c: pygame.draw.rect(L, c, cv.R(6, 12, 2.4, 14)), 0.8)
    rr(cv, 2.4, 10.4, 23.2, 3.4, (92, 170, 244), r=1.6)
    rr(cv, 4.6, 17.6, 18.8, 3.2, (252, 216, 62), r=1.4, shade=0.4, hi=False)
    out["item_ammo"] = (cv.s, {})

    cv = new()                                                                               # placa de sheriff
    def star(r_out, r_in, cx=14, cy=14.6):
        return [(cx + (r_out if i % 2 == 0 else r_in) * math.cos(-math.pi / 2 + i * math.pi / 5),
                 cy + (r_out if i % 2 == 0 else r_in) * math.sin(-math.pi / 2 + i * math.pi / 5)) for i in range(10)]
    part(cv, S_poly(cv, star(13.6, 6.4)), (252, 206, 54), lambda L, c: pygame.draw.rect(L, c, cv.R(14, 14, 20, 20)),
         lambda L, c: pygame.draw.polygon(L, c, [cv.P(*p) for p in star(10, 3.6)]), 0.9)
    for i in range(5):                                                                       # bolitas en las puntas
        a = -math.pi / 2 + i * 2 * math.pi / 5
        dot(cv, 14 + 12.4 * math.cos(a), 14.6 + 12.4 * math.sin(a), 1.1, (255, 236, 150))
    ell(cv, 9.4, 10.2, 9.2, 9.2, (60, 120, 214), ow=0.7)
    part(cv, S_poly(cv, star(3.4, 1.4, 14, 14.8)), (252, 230, 110), None, None, 0.2)
    out["item_shield"] = (cv.s, {})

    cv = new()                                                                               # lata de frijoles con gas
    for x, y, r in ((8.6, 5.4, 3.6), (14.6, 3.2, 3.2), (20, 6.2, 3.6), (12, 1.2, 1.8)):
        ell(cv, x - r, y - r, 2 * r, 2 * r, (116, 206, 74), ow=0, shade=False, hi=False)
    rr(cv, 5.6, 9.2, 17.4, 18, (194, 200, 212), r=3)
    rr(cv, 5.6, 14, 17.4, 8.6, (196, 62, 44), r=0.6, shade=0.4, hi=False, ow=0.6)
    ell(cv, 5.8, 8, 17, 4.6, (226, 230, 240), ow=0.7, shade=False)
    for x, y in ((9.6, 18.4), (14, 17.2), (18, 18.6)):
        ell(cv, x - 1.8, y - 1.3, 3.8, 2.8, (120, 72, 32), ow=0.4, shade=False, hi=False)
    out["item_nitro"] = (cv.s, {})

    cv = new()                                                                               # fantasma de Kenny
    t = cv.layer()
    pygame.draw.circle(t, (255, 255, 255, 60), cv.P(14, 14), round(14 * K))
    cv.s.blit(t, (0, 0))

    def gh(L, c):
        pygame.draw.ellipse(L, c, cv.R(3.2, 1.6, 21.6, 20))
        pygame.draw.rect(L, c, cv.R(3.2, 12, 21.6, 14.4))
        for i in range(4):
            pygame.draw.circle(L, (0, 0, 0, 0), cv.P(6.4 + i * 5.2, 26.8), round(2.4 * K))
    part(cv, gh, (240, 245, 255), lambda L, c: pygame.draw.rect(L, c, cv.R(15, 0, 20, 30)),
         lambda L, c: pygame.draw.ellipse(L, c, cv.R(6, 4, 5, 3)), 0.9)
    pygame.draw.circle(cv.s, OUT, cv.P(14, 11), round(7.2 * K), round(3.4 * K))
    pygame.draw.circle(cv.s, (246, 138, 32), cv.P(14, 11), round(7.2 * K), round(2.4 * K))
    for x in (11, 17):
        pygame.draw.ellipse(cv.s, OUT, cv.R(x - 0.9, 10, 1.9, 2.8))
    curve(cv, [(12.4, 16), (15.6, 16)], 0.5)
    out["item_ghost"] = (cv.s, {})

    cv = new()                                                                               # caja de cartón con copo
    part(cv, S_poly(cv, [(1.2, 8), (26.8, 8), (26.8, 25.8), (1.2, 25.8)]), (200, 154, 98),
         lambda L, c: pygame.draw.rect(L, c, cv.R(0, 19, 30, 10)), lambda L, c: pygame.draw.rect(L, c, cv.R(3, 10, 2, 13)), 0.8)
    poly(cv, [(0.4, 8.6), (13, 8.6), (11.4, 3.6), (2.2, 4.4)], (214, 170, 112), ow=0.7)
    poly(cv, [(15, 8.6), (27.6, 8.6), (25.6, 4.4), (16.6, 3.6)], (186, 140, 86), ow=0.7)
    rr(cv, 11.4, 8.2, 5.2, 17.6, (236, 214, 150), r=0.4, shade=0, hi=False, ow=0.4)         # cinta
    ell(cv, 16.6, 13.6, 8.4, 8.4, (255, 255, 255), ow=0.6, shade=False, hi=False)
    for a in range(0, 180, 60):
        r = math.radians(a)
        curve(cv, [(20.8 - math.cos(r) * 3.2, 17.8 - math.sin(r) * 3.2), (20.8 + math.cos(r) * 3.2, 17.8 + math.sin(r) * 3.2)],
              0.55, (70, 150, 232))
    out["item_crate"] = (cv.s, {})
    for k_ in ("medkit", "ammo", "shield", "nitro", "ghost", "crate"):
        out["item_" + k_] = (out["item_" + k_][0], dict(pivot=[14 * K, 28 * K]))

    cv = Cv(28, 40, K)                                                                       # barril de chili
    part(cv, S_rr(cv, 1.4, 2.4, 25.2, 36, 7), (204, 58, 42), lambda L, c: pygame.draw.rect(L, c, cv.R(15, 0, 20, 44)),
         lambda L, c: pygame.draw.rect(L, c, cv.R(4, 5, 2.6, 28)), 0.9)
    for yy in (8.6, 29.4):
        rr(cv, 1.0, yy, 26, 3.4, (70, 74, 90), r=1.2)
        for x in (4, 24):
            dot(cv, x, yy + 1.7, 0.6, (176, 180, 196))
    ell(cv, 6.6, 14.2, 14.8, 14.8, (252, 222, 74), ow=0.8)
    part(cv, S_poly(cv, bez((8.6, 25), (9, 17), (18.8, 16.4)) + bez((18.8, 16.4), (16, 19.6), (12.6, 21.6)) + [(11, 26.4)]),
         (214, 36, 40), None, None, 0.6)
    rr(cv, 16.6, 13.4, 4, 3.2, (60, 164, 60), r=1)
    out["barrel"] = (cv.s, dict(pivot=[14 * K, 40 * K]))
    return out


# ================================================================= BLOQUES (32x32 finales = 128 px)
T = 32 * K


def noise_dots(s, rng, n, colors, rmin, rmax):
    for _ in range(n):
        pygame.draw.circle(s, rng.choice(colors), (rng.randint(0, T), rng.randint(0, T)), rng.randint(rmin, rmax))


def dirt(c1, c2, pebble, seed, frost=True):
    rng = random.Random(seed)
    s = pygame.Surface((T, T), pygame.SRCALPHA)
    for y in range(T):
        k = y / T
        s.fill(tuple(int(c1[i] + (c2[i] - c1[i]) * k) for i in range(3)), (0, y, T, 1))
    for _ in range(9):
        x, y, w, h = rng.randint(0, T - 28), rng.randint(0, T - 20), rng.randint(14, 30), rng.randint(9, 17)
        pygame.draw.ellipse(s, darker(pebble, .8), (x, y + 3, w, h))
        pygame.draw.ellipse(s, pebble, (x, y, w, h))
        pygame.draw.ellipse(s, lighter(pebble, .35), (x + w * .2, y + h * .15, w * .35, h * .25))
    noise_dots(s, rng, 40, [darker(c1, .86), darker(c1, .92)], 1, 3)
    if frost:
        noise_dots(s, rng, 16, [(236, 246, 255)], 1, 2)
    return s


def snow_top(s, depth=44, col=SNOW, shade=(188, 212, 242), seed=1):
    rng = random.Random(seed)
    sh = pygame.Surface((T, T), pygame.SRCALPHA)
    blobs = [(x, depth + rng.randint(-4, 6), rng.randint(14, 20)) for x in range(-8, T + 16, 22)]
    for x, y, r in blobs:
        pygame.draw.circle(sh, shade, (x, y + 7), r)
    pygame.draw.rect(sh, shade, (0, 0, T, depth))
    s.blit(sh, (0, 0))
    top = pygame.Surface((T, T), pygame.SRCALPHA)
    for x, y, r in blobs:
        pygame.draw.circle(top, col, (x, y), r)
    pygame.draw.rect(top, col, (0, 0, T, depth - 4))
    s.blit(top, (0, 0))
    for _ in range(14):
        pygame.draw.circle(s, (255, 255, 255), (rng.randint(4, T - 4), rng.randint(4, max(6, depth - 8))), rng.randint(2, 4))
    pygame.draw.line(s, lighter(shade, .4), (0, 3), (T, 3), 3)


def tiles():
    out = {}
    s = dirt((136, 98, 68), (110, 76, 52), (160, 124, 92), 1)
    out["tile_fill_meadow"] = s
    t = s.copy()
    snow_top(t, 46, seed=2)
    out["tile_top_meadow"] = t

    s = dirt((82, 90, 120), (58, 64, 92), (104, 114, 146), 3, frost=False)
    rng = random.Random(4)
    for _ in range(3):
        x, y = rng.randint(12, T - 30), rng.randint(60, T - 10)
        pygame.draw.polygon(s, (170, 224, 248), [(x, y), (x + 8, y - 30), (x + 18, y)])
        pygame.draw.polygon(s, (226, 246, 255), [(x + 6, y), (x + 9, y - 22), (x + 12, y)])
        pygame.draw.polygon(s, (60, 80, 120), [(x, y), (x + 8, y - 30), (x + 18, y)], 2)
    out["tile_fill_cave"] = s
    t = s.copy()
    snow_top(t, 38, (206, 236, 252), (140, 192, 232), 5)
    for x in (18, 52, 92):                                                                   # carámbanos
        pygame.draw.polygon(t, (190, 232, 252), [(x, 40), (x + 14, 40), (x + 7, 74 + (x % 3) * 8)])
        pygame.draw.polygon(t, (110, 160, 210), [(x, 40), (x + 14, 40), (x + 7, 74 + (x % 3) * 8)], 2)
    out["tile_top_cave"] = t

    s = pygame.Surface((T, T), pygame.SRCALPHA)                                              # fuerte de hielo
    for y in range(T):
        k = y / T
        s.fill((int(232 - 18 * k), int(243 - 14 * k), 255), (0, y, T, 1))
    for (x, y, w, h) in ((0, 0, 64, 64), (64, 0, 64, 64), (-32, 64, 64, 64), (32, 64, 64, 64), (96, 64, 64, 64)):
        pygame.draw.rect(s, (200, 224, 248), (x + 3, y + 3, w - 6, h - 6), border_radius=10)
        pygame.draw.rect(s, (244, 250, 255), (x + 6, y + 6, w - 22, 10), border_radius=5)
        pygame.draw.rect(s, (150, 190, 232), (x, y, w, h), 4, border_radius=10)
        pygame.draw.line(s, (255, 255, 255), (x + 14, y + h - 22), (x + 30, y + h - 40), 4)
    out["tile_fill_fortress"] = s
    t = s.copy()
    snow_top(t, 34, SNOW, (176, 206, 238), 6)
    out["tile_top_fortress"] = t

    s = pygame.Surface((T, T), pygame.SRCALPHA)                                              # casa de madera
    s.fill((236, 212, 146))
    for y in range(0, T, 32):
        pygame.draw.rect(s, (214, 186, 120), (0, y + 24, T, 8))
        pygame.draw.line(s, (252, 236, 180), (0, y + 2), (T, y + 2), 3)
        pygame.draw.line(s, (170, 138, 84), (0, y + 31), (T, y + 31), 3)
        for x in (14, 60, 106):
            pygame.draw.circle(s, (150, 120, 76), (x, y + 14), 3)
    out["tile_fill_rooftops"] = s
    t = s.copy()
    pygame.draw.rect(t, (104, 78, 112), (0, 0, T, 60))
    for r_ in range(0, 60, 20):
        for x in range(-16 + (r_ // 20 % 2) * 16, T + 16, 32):
            pygame.draw.circle(t, (126, 96, 134), (x + 16, r_ + 12), 16)
            pygame.draw.circle(t, (74, 54, 84), (x + 16, r_ + 12), 16, 2)
    snow_top(t, 30, SNOW, (190, 214, 242), 7)
    out["tile_top_rooftops"] = t

    s = pygame.Surface((T, T), pygame.SRCALPHA)                                              # fábrica de Cheesy Poofs
    s.fill((246, 170, 54))
    pygame.draw.rect(s, (252, 198, 96), (6, 6, T - 12, 10), border_radius=4)
    pygame.draw.rect(s, (206, 120, 28), (0, 0, T, T), 6)
    pygame.draw.rect(s, (160, 90, 20), (0, 0, T, T), 2)
    for x, y in ((14, 14), (T - 14, 14), (14, T - 14), (T - 14, T - 14)):
        pygame.draw.circle(s, (150, 84, 20), (x, y), 7)
        pygame.draw.circle(s, (228, 160, 70), (x - 2, y - 2), 3)
    pygame.draw.circle(s, (160, 90, 20), (64, 66), 24)
    pygame.draw.circle(s, (255, 216, 92), (64, 64), 22)
    pygame.draw.circle(s, (255, 244, 170), (56, 56), 7)
    out["tile_fill_factory"] = s
    t = s.copy()
    pygame.draw.rect(t, (92, 96, 112), (0, 0, T, 40))
    for x in range(-40, T + 40, 40):
        pygame.draw.polygon(t, (252, 214, 62), [(x, 40), (x + 20, 0), (x + 40, 0), (x + 20, 40)])
    pygame.draw.rect(t, (50, 52, 66), (0, 0, T, 40), 4)
    pygame.draw.line(t, (190, 196, 214), (0, 4), (T, 4), 3)
    out["tile_top_factory"] = t

    for d, name in ((1, "r"), (-1, "l")):                                                    # cintas
        for fr in range(2):
            s = pygame.Surface((T, T), pygame.SRCALPHA)
            s.fill((58, 60, 74))
            pygame.draw.rect(s, (38, 40, 52), (0, 0, T, 40))
            for kx in range(-1, 5):
                x = (kx * 40 + (fr * 20 if d > 0 else -fr * 20)) % 160 - 24
                pts = [(x, 6), (x + 22 * d, 20), (x, 34)] if d > 0 else [(x + 22, 6), (x, 20), (x + 22, 34)]
                pygame.draw.polygon(s, (252, 168, 40), pts)
                pygame.draw.polygon(s, (255, 214, 120), [(p[0], p[1] - 4) for p in pts], 3)
            for cx in (28, 100):
                pygame.draw.circle(s, (30, 30, 40), (cx, 92), 18)
                pygame.draw.circle(s, (140, 146, 164), (cx, 92), 14)
                pygame.draw.circle(s, (210, 214, 226), (cx - 4, 88), 5)
                pygame.draw.circle(s, (60, 64, 80), (cx, 92), 4)
            pygame.draw.rect(s, OUT, (0, 0, T, T), 3)
            out[f"tile_conv_{name}_{fr}"] = s
    return {k: (v, {}) for k, v in out.items()}


# ================================================================= ENSAMBLADO
def build():
    sprites, anims = {}, {}
    for skin, cfg in CHARS.items():
        sprites[f"{skin}_idle"] = character(cfg, "idle")
        sprites[f"{skin}_air"] = character(cfg, "air")
        frames = []
        for i in range(4):
            n = f"{skin}_run_{i}"
            sprites[n] = character(cfg, "run", i * math.pi / 2)
            frames.append(n)
        sprites[f"{skin}_arm"] = arm(cfg)
        anims[f"{skin}_run"] = dict(frames=frames, fps=12)
        anims[f"{skin}_idle"] = dict(frames=[f"{skin}_idle"], fps=1)
        anims[f"{skin}_air"] = dict(frames=[f"{skin}_air"], fps=1)
    for k in ("pistol", "uzi", "ak47", "shotgun", "sniper", "bazooka", "flamethrower", "minigun"):
        sprites["wpn_" + k] = weapon(k)
    sprites.update(projectiles())
    sprites.update(items())
    sprites.update(tiles())
    return sprites, anims


def generate(png=ATLAS_PNG, js=ATLAS_JSON):
    sprites, anims = build()
    order = sorted(sprites.items(), key=lambda kv: -kv[1][0].get_height())
    W = 2048
    x = y = 4
    row_h = 0
    placed = {}
    for name, (surf, _) in order:
        w, h = surf.get_size()
        if x + w + 4 > W:
            x, y, row_h = 4, y + row_h + 4, 0
        placed[name] = (x, y)
        x += w + 4
        row_h = max(row_h, h)
    sheet = pygame.Surface((W, y + row_h + 4), pygame.SRCALPHA)
    data = {
        "_help": "Atlas HD (x%d). rect=[x,y,w,h] en el PNG; pivot/points en píxeles del PNG; scale=1/%d lo reduce al tamaño de juego." % (K, K),
        "image": "atlas.png",
        "global_scale": 1.0,
        "sprites": {},
        "animations": anims,
    }
    for name, (surf, meta) in sprites.items():
        px, py = placed[name]
        sheet.blit(surf, (px, py))
        e = {"rect": [px, py, surf.get_width(), surf.get_height()], "scale": 1.0 / K}
        for key, v in meta.items():
            if key == "pivot":
                e[key] = [round(v[0], 2), round(v[1], 2)]
            else:
                e[key] = {a: [round(b[0], 2), round(b[1], 2)] for a, b in v.items()}
        data["sprites"][name] = e
    os.makedirs(os.path.dirname(png), exist_ok=True)
    pygame.image.save(sheet, png)
    with open(js, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    print(f"Atlas HD South Park: {png} ({sheet.get_width()}x{sheet.get_height()}, {len(sprites)} sprites)")


if __name__ == "__main__":
    pygame.init()
    png = sys.argv[1] if len(sys.argv) > 2 else ATLAS_PNG
    js = sys.argv[2] if len(sys.argv) > 2 else ATLAS_JSON
    generate(png, js)