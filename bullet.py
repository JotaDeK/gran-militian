"""Balas, perdigones, cohetes, llamas y granadas."""
import math
import random

import pygame
from pygame.math import Vector2


class Bullet:
    def __init__(self, match, pos, vel, owner, d, damage):
        self.match = match
        self.pos = Vector2(pos)
        self.vel = Vector2(vel)
        self.owner = owner
        self.d = d
        self.damage = damage
        self.life = d.life
        self.dead = False
        self.hit = set()
        self.travel = 0.0
        self.angle = math.degrees(math.atan2(-vel.y, vel.x))
        if d.kind == "rocket":
            self.sprite = "rocket"
        elif d.kind == "pellet":
            self.sprite = "pellet"
        else:
            self.sprite = "bullet" if getattr(owner, "is_player", False) else "bullet_enemy"

    def update(self, dt):
        m, d = self.match, self.d
        self.life -= dt
        if d.kind == "rocket":
            sp = min(self.vel.length() + 900 * dt, 1500)
            self.vel.scale_to_length(sp)
            m.fx.rocket_trail(self.pos)
        elif d.kind == "flame":
            m.fx.flame(self.pos, self.vel)
            self.vel.y -= 140 * dt
        p0 = Vector2(self.pos)
        step = self.vel * dt
        dist = step.length()
        if dist <= 0:
            self.dead = True
            return
        p1 = p0 + step
        n = int(dist // 8) + 1
        tile_dist = None
        for i in range(1, n + 1):
            q = p0 + step * (i / n)
            if m.level.solid_at(q.x, q.y):
                tile_dist = dist * (i - 1) / n
                break
        a, b = (p0.x, p0.y), (p1.x, p1.y)
        hits = []
        for t in m.targets():
            if t in self.hit or not m.can_damage(self.owner, t):
                continue
            seg = t.rect.clipline(a, b)
            if seg:
                dd = p0.distance_to(seg[0])
                if tile_dist is None or dd <= tile_dist + 2:
                    hits.append((dd, t, Vector2(seg[0])))
        hits.sort(key=lambda h: h[0])
        for dd, t, pt in hits:
            self._apply_hit(t, pt)
            if not d.pierce:
                self._finish(pt)
                return
        if tile_dist is not None:
            point = p0 + step.normalize() * tile_dist
            self._finish(point, wall=True)
            return
        self.pos = p1
        self.travel += dist
        if self.life <= 0:
            self._finish(self.pos, expire=True)

    def _apply_hit(self, t, pt):
        d = self.d
        dmg = self.damage
        if d.kind == "rocket":
            dmg = d.damage * self.owner.dmg_mul
        elif d.key != "sniper":
            dmg *= 1 - 0.45 * min(1.0, self.travel / max(1.0, d.range_px))
        head = (not t.is_barrel and d.kind in ("bullet",) and pt.y < t.rect.top + 0.27 * t.rect.h)
        if head:
            dmg *= 1.5
        t.take_damage(dmg, self.owner, knock=self.vel.normalize() * d.knock, hitpos=pt, head=head)
        self.hit.add(t)

    def _finish(self, point, wall=False, expire=False):
        self.dead = True
        m, d = self.match, self.d
        if d.kind == "rocket":
            m.explode(point, d.expl_radius, d.expl_damage * self.owner.dmg_mul, self.owner)
        elif getattr(m, "modifiers", {}).get("explosive_weapons", False) and d.kind in ("bullet", "pellet", "flame"):
            m.explode(point, 38, 22 * self.owner.dmg_mul, self.owner)
        elif wall and d.kind != "flame":
            m.fx.spark(point, -self.vel.normalize(), 5)
            m.sfx("hit", point, 0.25)

    def draw(self, surf, off):
        if self.d.kind == "flame":
            return
        img = self.match.atlas.get(self.sprite, angle=int(self.angle // 4 * 4))
        surf.blit(img, img.get_rect(center=(round(self.pos.x - off[0]), round(self.pos.y - off[1]))))


class Grenade:
    def __init__(self, match, pos, vel, owner, fuse=2.2):
        self.match = match
        self.pos = Vector2(pos)
        self.vel = Vector2(vel)
        self.owner = owner
        self.fuse = fuse
        self.angle = 0.0
        self.dead = False

    def _rect(self):
        return pygame.Rect(int(self.pos.x) - 5, int(self.pos.y) - 5, 10, 10)

    def update(self, dt):
        m = self.match
        self.fuse -= dt
        self.vel.y += 1500 * dt
        self.pos.x += self.vel.x * dt
        if m.level.rects_in(self._rect()):
            self.pos.x -= self.vel.x * dt
            self.vel.x *= -0.55
            m.sfx("bounce", self.pos, 0.5)
        self.pos.y += self.vel.y * dt
        if m.level.rects_in(self._rect()):
            self.pos.y -= self.vel.y * dt
            if abs(self.vel.y) > 140:
                m.sfx("bounce", self.pos, 0.5)
            self.vel.y *= -0.42
            self.vel.x *= 0.8
            if abs(self.vel.y) < 70:
                self.vel.y = 0
        self.angle += self.vel.x * dt * 1.6
        if random.random() < 0.5:
            m.fx.emit(self.pos.x, self.pos.y - 6, random.uniform(-10, 10), -random.uniform(20, 60), 0.25, 3, (255, 200, 80), (120, 120, 120))
        if self.fuse <= 0 or self.pos.y > m.level.pixel_h + 300:
            self.dead = True
            m.explode(self.pos, 120, 95, self.owner)

    def draw(self, surf, off):
        img = self.match.atlas.get("grenade", angle=int(self.angle) // 15 * 15)
        x, y = round(self.pos.x - off[0]), round(self.pos.y - off[1])
        surf.blit(img, img.get_rect(center=(x, y)))
        if self.fuse < 0.9 and int(self.fuse * 10) % 2 == 0:
            pygame.draw.circle(surf, (255, 60, 40), (x, y - 8), 4)
