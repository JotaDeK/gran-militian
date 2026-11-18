"""Objetos del mapa: botiquín, munición, escudo, nitro, invisibilidad, cajas de armas y barriles."""
import math
import random

import pygame
from pygame.math import Vector2

from settings import GRAVITY, MAX_GRENADES
from weapon import WEAPONS

ITEM_COLORS = {
    "medkit": (255, 90, 90), "ammo": (255, 220, 90), "shield": (90, 170, 255),
    "nitro": (190, 110, 255), "ghost": (230, 240, 255), "crate": (255, 170, 60),
}


class Item:
    is_barrel = False

    def __init__(self, match, kind, pos, weapon=None, ttl=None):
        self.match = match
        self.kind = kind
        self.weapon = weapon
        self.pos = Vector2(pos)
        self.vel = Vector2()
        self.rect = pygame.Rect(0, 0, 26, 26)
        self.rect.midbottom = (int(pos[0]), int(pos[1]))
        self.t = random.random() * 6
        self.ttl = ttl
        self.dead = False

    def update(self, dt):
        self.t += dt
        if self.ttl is not None:
            self.ttl -= dt
            if self.ttl <= 0:
                self.dead = True
        lvl = self.match.level
        probe = self.rect.move(0, 1)
        if not lvl.rects_in(probe):
            self.vel.y = min(self.vel.y + GRAVITY * dt, 900)
            self.pos.y += self.vel.y * dt
            self.rect.midbottom = (int(self.pos.x), int(self.pos.y))
            if lvl.rects_in(self.rect):
                self.pos.y = self.rect.bottom
                while lvl.rects_in(self.rect):
                    self.rect.y -= 1
                self.pos.y = self.rect.bottom
                self.vel.y = 0
            if self.pos.y > lvl.pixel_h + 200:
                self.dead = True

    def apply(self, p):
        """Devuelve True si se consumió."""
        m = self.match
        k = self.kind
        if k == "medkit":
            if p.hp >= p.max_hp:
                return False
            p.heal(50)
            m.sfx("pickup", p.pos)
        elif k == "ammo":
            for w in p.weapons:
                if w:
                    w.add_ammo(0.6)
                    if w.ammo == 0:
                        w.start_reload()
            p.grenades = min(p.max_grenades, p.grenades + 2)
            m.sfx("pickup", p.pos)
        elif k == "shield":
            p.shield, p.shield_t = 60, 25
            m.sfx("powerup", p.pos)
        elif k == "nitro":
            p.nitro_t = 8.0
            m.sfx("powerup", p.pos)
        elif k == "ghost":
            p.invis_t = 8.0
            m.sfx("powerup", p.pos)
        m.fx.pickup(self.rect.center, ITEM_COLORS[k])
        m.fx.text((p.pos.x, p.pos.y - 60), {"medkit": "+VIDA", "ammo": "+MUNICIÓN", "shield": "ESCUDO", "nitro": "¡NITRO!",
                                              "ghost": "INVISIBLE"}[k], ITEM_COLORS[k], 20)
        return True

    def draw(self, surf, off):
        x = self.rect.centerx - off[0]
        y = self.rect.bottom - off[1] + math.sin(self.t * 3) * 3 - 2
        col = ITEM_COLORS[self.kind]
        pulse = 26 + int(4 * math.sin(self.t * 4))
        from particles import glow
        g = glow(pulse, tuple(c // 3 for c in col))
        surf.blit(g, (x - pulse, y - 14 - pulse), special_flags=pygame.BLEND_RGB_ADD)
        a = self.match.atlas
        img = a.get("item_" + self.kind)
        surf.blit(img, img.get_rect(midbottom=(x, y)))
        if self.kind == "crate" and self.weapon:
            w = a.get(WEAPONS[self.weapon].sprite, scale=0.8)
            surf.blit(w, w.get_rect(midbottom=(x, y - 26)))
        if self.ttl is not None and self.ttl < 4 and int(self.t * 8) % 2:
            pass


class Barrel:
    is_barrel = True
    is_player = False

    def __init__(self, match, pos):
        self.match = match
        self.rect = pygame.Rect(0, 0, 26, 38)
        self.rect.midbottom = (int(pos[0]), int(pos[1]))
        self.hp = 30
        self.dead = False
        self.flash = 0.0
        self.team = -99

    @property
    def pos(self):
        return Vector2(self.rect.midbottom)

    def update(self, dt):
        self.flash = max(0.0, self.flash - dt)
        if self.hp < 18 and random.random() < 0.3:
            self.match.fx.emit(self.rect.centerx + random.uniform(-6, 6), self.rect.top, random.uniform(-15, 15), -random.uniform(30, 80),
                               0.5, 4, (150, 150, 150), (50, 50, 50), drag=1)

    def take_damage(self, amount, owner=None, knock=None, hitpos=None, head=False):
        if self.dead:
            return 0
        self.hp -= amount
        self.flash = 0.1
        self.match.fx.spark(hitpos if hitpos is not None else self.rect.center, None, 4)
        if self.hp <= 0:
            self.dead = True
            self.match.queue_explosion(self.rect.center, 0.08, 150, 90, owner)
        return amount

    def draw(self, surf, off):
        img = self.match.atlas.get("barrel")
        if self.flash > 0:
            img = img.copy()
            img.fill((110, 110, 110, 0), special_flags=pygame.BLEND_RGB_ADD)
        surf.blit(img, img.get_rect(midbottom=(self.rect.centerx - off[0], self.rect.bottom - off[1])))
