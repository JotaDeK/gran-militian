"""Partículas: fuego, humo, explosiones, chispas, sangre caricaturesca, llama del jetpack..."""
import math
import random
from functools import lru_cache

import pygame
from pygame.math import Vector2


@lru_cache(maxsize=1024)
def glow(r, col):
    """Círculo con degradado radial para mezclar en modo aditivo (se ve como luz)."""
    s = pygame.Surface((r * 2, r * 2))
    for i in range(r, 0, -1):
        f = (1 - i / r) ** 1.4
        s.fill((0, 0, 0)) if i == r else None
        pygame.draw.circle(s, (int(col[0] * f), int(col[1] * f), int(col[2] * f)), (r, r), i)
    return s


def lerp_col(a, b, t):
    return (int(a[0] + (b[0] - a[0]) * t), int(a[1] + (b[1] - a[1]) * t), int(a[2] + (b[2] - a[2]) * t))


class Particle:
    __slots__ = ("x", "y", "vx", "vy", "life", "max", "size", "c0", "c1", "grav", "drag", "add",
                 "shape", "img", "rot", "vrot", "shrink")


class FloatText:
    __slots__ = ("x", "y", "text", "color", "life", "max", "size")


class ParticleSystem:
    MAX = 1100

    def __init__(self):
        self.items = []
        self.texts = []

    # ------------------------------------------------------------ núcleo
    def emit(self, x, y, vx, vy, life, size, c0, c1=None, grav=0.0, drag=0.0, add=False,
             shape="circle", img=None, rot=0.0, vrot=0.0, shrink=True):
        if len(self.items) >= self.MAX:
            del self.items[:40]
        p = Particle()
        p.x, p.y, p.vx, p.vy = x, y, vx, vy
        p.life = p.max = life
        p.size, p.c0, p.c1 = size, c0, c1 or c0
        p.grav, p.drag, p.add, p.shape = grav, drag, add, shape
        p.img, p.rot, p.vrot, p.shrink = img, rot, vrot, shrink
        self.items.append(p)

    def text(self, pos, text, color=(255, 255, 255), size=22, life=0.9):
        t = FloatText()
        t.x, t.y, t.text, t.color, t.size = pos[0], pos[1], text, color, size
        t.life = t.max = life
        self.texts.append(t)

    def update(self, dt):
        alive = []
        for p in self.items:
            p.life -= dt
            if p.life <= 0:
                continue
            if p.drag:
                k = max(0.0, 1 - p.drag * dt)
                p.vx *= k
                p.vy *= k
            p.vy += p.grav * dt
            p.x += p.vx * dt
            p.y += p.vy * dt
            p.rot += p.vrot * dt
            alive.append(p)
        self.items = alive
        for t in self.texts:
            t.life -= dt
            t.y -= 46 * dt
        self.texts = [t for t in self.texts if t.life > 0]

    def draw(self, surf, off):
        ox, oy = off
        vw, vh = surf.get_size()
        for p in self.items:
            x, y = p.x - ox, p.y - oy
            if x < -80 or y < -80 or x > vw + 80 or y > vh + 80:
                continue
            t = 1 - p.life / p.max
            size = p.size * (1 - t * 0.85) if p.shrink else p.size
            col = lerp_col(p.c0, p.c1, t)
            if p.img is not None:
                img = pygame.transform.rotate(p.img, p.rot)
                img.set_alpha(int(255 * min(1.0, p.life / p.max * 2.0)))
                surf.blit(img, img.get_rect(center=(x, y)))
            elif p.shape == "spark":
                pygame.draw.line(surf, col, (x, y), (x - p.vx * 0.035, y - p.vy * 0.035), max(1, int(size)))
            elif p.add:
                r = max(2, int(size * 2) // 2 * 2)
                q = tuple(min(255, c // 24 * 24 + 12) for c in col)
                g = glow(r, q)
                surf.blit(g, (x - r, y - r), special_flags=pygame.BLEND_RGB_ADD)
            else:
                pygame.draw.circle(surf, col, (int(x), int(y)), max(1, int(size)))

    def draw_texts(self, surf, off):
        from ui import draw_text
        for t in self.texts:
            k = t.life / t.max
            sz = int(t.size * (1.0 + 0.5 * max(0, k - 0.8) * 5))
            draw_text(surf, t.text, sz, t.color, (t.x - off[0], t.y - off[1]), "center")

    # ------------------------------------------------------------ efectos preparados
    def muzzle(self, pos, ang, color=(255, 230, 120)):
        d = Vector2(math.cos(ang), math.sin(ang))
        self.emit(pos[0], pos[1], 0, 0, 0.06, 13, (255, 255, 220), color, add=True)
        for _ in range(4):
            a = ang + random.uniform(-0.4, 0.4)
            sp = random.uniform(150, 420)
            self.emit(pos[0], pos[1], math.cos(a) * sp, math.sin(a) * sp, 0.12, 2, color, (255, 120, 30), shape="spark")
        self.emit(pos[0] + d.x * 4, pos[1] + d.y * 4, d.x * 60, d.y * 60 - 20, 0.35, 5, (150, 150, 150), (60, 60, 60), drag=3)

    def casing(self, pos, ang):
        a = ang + math.pi / 2 * random.choice((-1, 1)) + random.uniform(-0.5, 0.5)
        sp = random.uniform(120, 240)
        self.emit(pos[0], pos[1], math.cos(a) * sp, math.sin(a) * sp - 160, 0.7, 2.2, (255, 215, 90), (160, 120, 40), grav=1200, shrink=False)

    def spark(self, pos, normal=None, n=7, col=(255, 230, 140)):
        base = math.atan2(normal[1], normal[0]) if normal is not None else random.uniform(0, 6.28)
        for _ in range(n):
            a = base + random.uniform(-1.1, 1.1)
            sp = random.uniform(120, 460)
            self.emit(pos[0], pos[1], math.cos(a) * sp, math.sin(a) * sp, random.uniform(0.15, 0.35), 2, col, (255, 90, 20), grav=500, shape="spark")
        self.emit(pos[0], pos[1], 0, 0, 0.09, 9, (255, 240, 200), col, add=True)

    def blood(self, pos, direction, n=8):
        base = math.atan2(direction[1], direction[0])
        for _ in range(n):
            a = base + random.uniform(-0.9, 0.9)
            sp = random.uniform(80, 340)
            c = random.choice(((210, 40, 40), (240, 80, 60), (170, 30, 40)))
            self.emit(pos[0], pos[1], math.cos(a) * sp, math.sin(a) * sp - 60, random.uniform(0.35, 0.7),
                      random.uniform(2, 4), c, (110, 20, 30), grav=900, shrink=False)

    def jet(self, pos, vel, big=1.0):
        for _ in range(2):
            self.emit(pos[0] + random.uniform(-3, 3), pos[1], vel[0] * 0.2 + random.uniform(-50, 50),
                      random.uniform(260, 420) + max(0, vel[1] * 0.1), random.uniform(0.14, 0.26), 6 * big,
                      (255, 230, 120), (255, 60, 10), add=True)
        if random.random() < 0.35:
            self.emit(pos[0], pos[1] + 4, random.uniform(-40, 40), random.uniform(80, 200), 0.5, 5, (170, 170, 170), (50, 50, 55), drag=2)

    def dust(self, pos, n=6, spread=60):
        for _ in range(n):
            self.emit(pos[0] + random.uniform(-10, 10), pos[1] - 2, random.uniform(-spread, spread), random.uniform(-70, -10),
                      random.uniform(0.25, 0.5), random.uniform(3, 6), (210, 200, 180), (150, 140, 125), drag=3)

    def flame(self, pos, vel):
        self.emit(pos.x, pos.y, vel.x * 0.15 + random.uniform(-30, 30), vel.y * 0.15 - 40, random.uniform(0.18, 0.3),
                  random.uniform(9, 14), (255, 200, 80), (210, 40, 10), add=True)
        if random.random() < 0.25:
            self.emit(pos.x, pos.y, random.uniform(-20, 20), -random.uniform(40, 90), 0.5, 6, (90, 90, 90), (30, 30, 30), drag=2)

    def rocket_trail(self, pos):
        self.emit(pos.x, pos.y, random.uniform(-20, 20), random.uniform(-20, 20), 0.35, 7, (255, 200, 90), (255, 70, 20), add=True)
        self.emit(pos.x, pos.y, random.uniform(-15, 15), random.uniform(-15, 15), 0.7, 6, (160, 160, 160), (40, 40, 44), drag=1.5)

    def explosion(self, pos, radius):
        n = int(radius / 3)
        self.emit(pos[0], pos[1], 0, 0, 0.18, radius * 0.8, (255, 255, 230), (255, 160, 40), add=True)
        for _ in range(n):
            a = random.uniform(0, 6.28)
            sp = random.uniform(40, radius * 4.2)
            self.emit(pos[0], pos[1], math.cos(a) * sp, math.sin(a) * sp, random.uniform(0.3, 0.7), random.uniform(radius * 0.12, radius * 0.3),
                      (255, 220, 100), (200, 40, 10), drag=3.2, add=True)
        for _ in range(n // 2):
            a = random.uniform(0, 6.28)
            sp = random.uniform(20, radius * 2.2)
            self.emit(pos[0], pos[1], math.cos(a) * sp, math.sin(a) * sp - 40, random.uniform(0.8, 1.6), random.uniform(radius * 0.15, radius * 0.32),
                      (110, 110, 112), (30, 30, 34), drag=2.2, grav=-60, shrink=False if False else True)
        for _ in range(14):
            a = random.uniform(0, 6.28)
            sp = random.uniform(200, 700)
            self.emit(pos[0], pos[1], math.cos(a) * sp, math.sin(a) * sp - 150, random.uniform(0.4, 0.9), 2.5, (255, 220, 120), (255, 80, 20), grav=900, shape="spark")

    def ring(self, pos, col=(255, 255, 255), n=14, speed=220):
        for i in range(n):
            a = i / n * 6.283
            self.emit(pos[0], pos[1], math.cos(a) * speed, math.sin(a) * speed, 0.4, 4, col, col, drag=4, add=True)

    def pickup(self, pos, col):
        self.ring(pos, col, 12, 160)
        for _ in range(6):
            self.emit(pos[0] + random.uniform(-12, 12), pos[1] + random.uniform(-10, 10), 0, -random.uniform(60, 140), 0.6, 4, col, (255, 255, 255), add=True)

    def corpse(self, img, pos, vel):
        self.emit(pos[0], pos[1], vel[0], vel[1], 1.2, 1, (255, 255, 255), img=img, grav=1500, rot=0, vrot=random.choice((-1, 1)) * random.uniform(200, 520), shrink=False)
