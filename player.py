"""Jugador: lee su dispositivo de entrada, recoge objetos, vidas y reaparición."""
import math

import pygame
from pygame.math import Vector2

from character import Character
from items import Item
from settings import LIVES, PLAYER_HP, RESPAWN_TIME
from ui import draw_text
from weapon import WEAPONS


class Player(Character):
    is_player = True

    def __init__(self, match, cfg, idx, spawn):
        skin = "p1" if idx == 0 else "p2"
        team = 0 if (match.coop or idx == 0) else 1
        super().__init__(match, spawn, skin, team, cfg["name"], PLAYER_HP)
        self.idx = idx
        self.device = cfg["device"]
        self.loadout = cfg.get("weapon", "ak47")
        self.lives = None if match.infinite_lives else LIVES
        self.eliminated = False
        self.cross = Vector2(spawn)
        self.hitmarker = 0.0
        self.hitmarker_kill = False
        self.near_crate = None
        self.upgrades = []
        self.give_loadout()
        self.protect = 2.0

    def give_loadout(self):
        self.weapons = [None, None]
        self.give_weapon("pistol", 0)
        if self.loadout != "pistol":
            self.give_weapon(self.loadout, 1)
            self.cur = 1
        else:
            self.cur = 0
        self.grenades = min(self.max_grenades, 3)

    def take_weapon(self, key):
        """Recoge un arma del suelo: si ya la tienes, suma munición; si no, reemplaza la actual."""
        for w in self.weapons:
            if w and w.d.key == key:
                w.add_ammo(0.8)
                w.reserve += w.d.mag
                return
        old = self.weapon
        if old is not None and old.d.key != "pistol":
            self.match.items.append(Item(self.match, "crate", self.pos + Vector2(self.face * 30, -10), weapon=old.d.key, ttl=20))
        self.give_weapon(key, self.cur)

    def update(self, dt, inp=None):
        m = self.match
        self.hitmarker = max(0.0, self.hitmarker - dt)
        if self.dead:
            super().update(dt, _NULL)
            if self.respawn_t <= 0 and not self.eliminated and m.can_respawn(self):
                self.respawn()
            return
        inp = self.device.poll(dt)
        sh = self.shoulder()
        if inp.aim_screen is not None:
            self.cross = m.camera.to_world(*inp.aim_screen)
            v = self.cross - sh
            if v.length() > 4:
                inp.aim_angle = math.atan2(v.y, v.x)
        else:
            a = inp.aim_angle if inp.aim_angle is not None else self.aim
            self.cross = sh + Vector2(math.cos(a), math.sin(a)) * 170
        # objetos
        self.near_crate = None
        for it in list(m.items):
            if it.dead or not self.rect.inflate(18, 14).colliderect(it.rect):
                continue
            if it.kind == "crate":
                self.near_crate = it
                if inp.pickup:
                    self.take_weapon(it.weapon)
                    m.fx.pickup(it.rect.center, (255, 170, 60))
                    m.sfx("pickup", self.pos)
                    it.dead = True
                    inp.pickup = False
                    inp.swap = False
            elif it.apply(self):
                it.dead = True
        if inp.pickup:      # tecla única: si no había arma cerca, cambia de arma
            inp.pickup = False
        super().update(dt, inp)

    def die(self, killer):
        super().die(killer)
        self.respawn_t = RESPAWN_TIME
        if self.lives is not None:
            self.lives -= 1
            if self.lives <= 0:
                self.eliminated = True
        self.match.camera.add_trauma(0.5)

    def respawn(self):
        m = self.match
        self.dead = False
        self.hp = self.max_hp
        self.fuel = self.max_fuel
        self.pos = Vector2(m.pick_spawn(self))
        self.vel = Vector2()
        self.shield = self.shield_t = self.nitro_t = self.invis_t = 0.0
        self.protect = 2.5
        self.since_hit = 99
        self.give_loadout()
        self.sync_rect()
        m.fx.ring(self.pos - Vector2(0, 20), (120, 220, 255), 18, 260)
        m.sfx("spawn", self.pos)

    def draw_overlay(self, surf, off):
        if self.match.two_players:
            draw_text(surf, f"J{self.idx + 1}", 15, (120, 190, 255) if self.idx == 0 else (255, 130, 110),
                      (self.pos.x - off[0], self.pos.y - off[1] - self.cur_h - 14), "center")
        w = self.weapon
        if w and w.reloading:
            x, y = self.pos.x - off[0] - 18, self.pos.y - off[1] - self.cur_h - 8
            pygame.draw.rect(surf, (20, 24, 32), (x, y, 36, 5))
            pygame.draw.rect(surf, (250, 200, 60), (x, y, 36 * w.reload_progress, 5))
        if self.near_crate:
            draw_text(surf, "E / Y", 16, (255, 220, 120), (self.near_crate.rect.centerx - off[0], self.near_crate.rect.top - off[1] - 44), "center")


class _Null:
    move = 0.0
    jet = jet_pressed = crouch = fire = fire_pressed = grenade = reload = swap = pickup = melee = False
    aim_angle = None
    aim_screen = None


_NULL = _Null()
