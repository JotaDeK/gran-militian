"""Bots con IA sencilla de estados: patrullar, perseguir, atacar y huir cuando tienen poca vida."""
import math
import random
from dataclasses import dataclass

import pygame
from pygame.math import Vector2

from character import Character, angle_diff
from input_handler import InputState
from items import ITEM_COLORS


@dataclass
class Difficulty:
    hp: float = 1.0
    dmg: float = 1.0
    spread: float = 5.0      # grados de error de puntería
    react: float = 0.5       # segundos antes del primer disparo al ver al objetivo
    turn: float = 4.0        # velocidad de giro de la mira (rad/s)
    lead: float = 0.0        # 0..1 anticipación del movimiento del objetivo
    sight: float = 1800.0


DM_DIFFS = [
    Difficulty(1.0, .7, 7.5, .65, 3.0, 0.0, 1100),
    Difficulty(1.0, 1.0, 4.5, .4, 4.5, .5, 1300),
    Difficulty(1.2, 1.25, 2.4, .22, 6.5, 1.0, 1500),
]

ENEMY_TYPES = {
    "soldier": dict(name="Soldado", skin="soldier", hp=55, speed=185, weapons=["ak47", "uzi", "pistol"],
                    size=(24, 44), score=100, xp=10, pref=380, fuel=70),
    "sniper": dict(name="Francotirador", skin="sniper", hp=40, speed=120, weapons=["sniper"],
                   size=(24, 44), score=200, xp=20, pref=720, fuel=40),
    "flyer": dict(name="Volador", skin="flyer", hp=45, speed=230, weapons=["uzi", "ak47"],
                  size=(24, 44), score=200, xp=20, pref=360, fuel=999),
    "heavy": dict(name="Pesado", skin="heavy", hp=210, speed=105, weapons=["shotgun", "minigun"],
                  size=(32, 57), score=350, xp=35, pref=260, fuel=0, resist=0.25),
    "boss": dict(name="Comandante", skin="boss", hp=1500, speed=140, weapons=["bazooka", "minigun"],
                 size=(44, 75), score=3000, xp=300, pref=520, fuel=100, resist=0.08),
}


class Enemy(Character):
    def __init__(self, match, pos, kind, diff, team=2, weapons=None, name=None):
        t = ENEMY_TYPES[kind]
        w, h = t["size"]
        super().__init__(match, pos, t["skin"], team, name or t["name"], int(t["hp"] * diff.hp), w, h)
        self.kind, self.t, self.diff = kind, t, diff
        self.run_speed = t["speed"]
        self.knock_resist = t.get("resist", 1.0)
        self.dmg_mul = diff.dmg
        self.max_fuel = self.fuel = t["fuel"]
        self.infinite_fuel = kind == "flyer"
        keys = t["weapons"] if kind in ("boss", "heavy") else (weapons or [random.choice(t["weapons"])])
        for i, k in enumerate(keys[:2]):
            wp = self.give_weapon(k, i)
            wp.reserve = 9999
        self.cur = 0
        self.inp = InputState()
        self.target = None
        self.state = "patrol"
        self.state_t = 0.0
        self.retarget_t = random.random() * 0.3
        self.dir = random.choice((-1, 1))
        self.noise = 0.0
        self.noise_t = 0.0
        self.react = 0.0
        self.had_los = False
        self.burst_t = random.uniform(.4, 1.0)
        self.pause_t = 0.0
        self.charge = 0.0
        self.fled = False
        self.gren_t = random.uniform(3, 8)
        self.stuck_t = 0.0
        self.last_x = pos[0]
        self.unstick = 0.0
        self.pause_walk = 0.0
        self.summoned = False
        self.sway = random.random() * 6
        self.protect = 0.6
        self.fx_spawn()

    def fx_spawn(self):
        self.match.fx.ring(self.pos - Vector2(0, 20), (255, 120, 90), 14, 200)

    # ------------------------------------------------------------ objetivo
    def pick_target(self):
        best, bd = None, 1e9
        sight = self.diff.sight
        for c in self.match.hostiles_of(self):
            d = self.center.distance_to(c.center)
            lim = 170 if c.invis_t > 0 else sight
            if d < lim and d < bd:
                best, bd = c, d
        self.target = best

    def update(self, dt, inp=None):
        if not self.dead:
            self.think(dt)
            inp = self.inp
        else:
            inp = self.inp
        super().update(dt, inp)

    # ------------------------------------------------------------ IA
    def patrol(self, i, dt):
        lvl = self.match.level
        ahead = Vector2(self.pos.x + self.dir * 22, self.pos.y + 6)
        if self.hit_wall or not lvl.solid_at(ahead.x, ahead.y) or random.random() < 0.003:
            self.dir *= -1
        i.move = self.dir * 0.5

    def hop(self, i):
        i.jet = True
        if self.grounded:
            i.jet_pressed = True

    def aim_at(self, dt, tpos, tvel):
        sh = self.shoulder()
        v = Vector2(tpos) - sh
        w = self.weapon
        if self.diff.lead > 0 and w and w.d.kind != "flame":
            tt = v.length() / max(1.0, w.d.speed)
            v += Vector2(tvel) * tt * self.diff.lead
        self.noise_t -= dt
        if self.noise_t <= 0:
            self.noise_t = 0.4
            self.noise = random.gauss(0, math.radians(self.diff.spread))
        desired = math.atan2(v.y, v.x) + self.noise
        d = angle_diff(desired, self.aim)
        lim = self.diff.turn * dt
        self.aim += max(-lim, min(lim, d))
        return abs(angle_diff(desired, self.aim))

    def think(self, dt):
        i = self.inp
        i.move, i.jet, i.fire = 0.0, False, False
        i.jet_pressed = i.fire_pressed = i.grenade = i.reload = i.swap = i.pickup = i.melee = False
        i.aim_angle = None
        self.state_t += dt
        self.retarget_t -= dt
        self.react = max(0.0, self.react - dt)
        self.gren_t -= dt
        if self.retarget_t <= 0:
            self.retarget_t = 0.25 + random.random() * 0.2
            self.pick_target()
        t = self.target
        if t is None or t.dead:
            self.state = "patrol"
            self.patrol(i, dt)
            self.aim = approach_angle(self.aim, 0.0 if self.face > 0 else math.pi, dt * 3)
            self.charge = 0
            return
        sh = self.shoulder()
        tc = Vector2(t.rect.centerx, t.rect.centery - 6)
        to = tc - sh
        dist = to.length()
        los = self.match.level.line_clear(sh, tc)
        if los and not self.had_los:
            self.react = self.diff.react
        self.had_los = los
        pref = self.t["pref"]
        w = self.weapon
        # --- transiciones
        hp_frac = self.hp / self.max_hp
        if self.state == "flee":
            if self.state_t > 3.2:
                self.state, self.state_t = "chase", 0
        elif hp_frac < 0.25 and self.kind not in ("boss", "heavy") and not self.fled:
            self.fled = True
            self.state, self.state_t = "flee", 0
        elif los and dist < max(pref * 1.7, 520):
            self.state = "attack"
        else:
            self.state = "chase"
        # --- stuck
        self.stuck_t += dt
        if self.stuck_t > 1.2:
            if self.state in ("chase", "flee") and abs(self.pos.x - self.last_x) < 14:
                self.unstick = 0.7
            self.stuck_t, self.last_x = 0.0, self.pos.x
        self.unstick = max(0.0, self.unstick - dt)
        dx = to.x
        sgn = 1 if dx > 0 else -1
        kind = self.kind
        # --- movimiento por estado
        if self.state == "flee":
            i.move = -sgn
            if self.fuel > 20:
                self.hop(i)
        elif self.state == "chase":
            i.move = sgn
            need_up = t.rect.bottom < self.rect.bottom - 70
            if (need_up or self.hit_wall) and self.fuel > 15 and kind != "heavy":
                self.hop(i)
            elif self.hit_wall and self.grounded:
                i.jet_pressed = True
                i.jet = True
            if not self.match.level.solid_at(self.pos.x + sgn * 26, self.pos.y + 6) and self.grounded and \
                    t.rect.bottom <= self.rect.bottom + 40 and self.fuel > 10:
                self.hop(i)
        else:  # attack
            if kind == "sniper":
                i.move = -sgn * 0.6 if dist < 300 else 0
            elif kind == "flyer":
                i.move = sgn * (1 if dist > pref + 60 else -0.7 if dist < pref - 100 else math.sin(self.state_t * 1.6 + self.sway))
            else:
                if dist > pref + 60:
                    i.move = sgn
                elif dist < pref * 0.55:
                    i.move = -sgn * 0.8
                else:
                    i.move = 0.6 * math.sin(self.state_t * 1.2 + self.sway) if kind != "heavy" else 0
            if kind == "boss":
                if self.grounded and random.random() < 0.012:
                    self.hop(i)
                i.jet = i.jet or (self.vel.y < 0 and self.fuel > 30 and self.state_t % 3 < 0.7)
            elif kind != "flyer" and kind != "heavy" and self.hit_wall:
                self.hop(i)
            if kind != "flyer" and t.rect.bottom < self.rect.bottom - 90 and self.fuel > 30 and kind != "sniper":
                self.hop(i)
        if kind == "flyer":
            desired_y = t.rect.centery - 150 + math.sin(self.state_t * 1.3 + self.sway) * 50
            if self.rect.centery > desired_y + 8 - self.vel.y * 0.12:
                i.jet = True
        if self.unstick > 0:
            self.hop(i)
            i.move = sgn if self.unstick > 0.35 else -sgn
        # --- armas del jefe / pesado: elegir por distancia
        if kind in ("heavy", "boss") and self.weapons[1] and self.state_t % 1.0 < dt * 1.5:
            want = 0 if dist > (330 if kind == "boss" else 280) else 1
            if kind == "heavy":
                want = 1 if dist > 280 else 0
            if want != self.cur and self.weapons[want]:
                self.weapon.cancel_reload()
                self.cur = want
        w = self.weapon
        # --- puntería y disparo
        if self.state == "flee":
            self.aim = approach_angle(self.aim, math.atan2(to.y, to.x), dt * 3)
            return
        err = self.aim_at(dt, tc, t.vel)
        if self.state != "attack" or not los or w is None:
            self.charge = 0
            return
        if w.d.range_px * 1.1 < dist:
            return
        if kind == "sniper":
            self.charge += dt
            if self.charge >= 1.1 and err < 0.06 and self.react <= 0:
                i.fire = i.fire_pressed = True
                self.charge = 0
            return
        if self.react > 0 or err > 0.14:
            return
        if self.pause_t > 0:
            self.pause_t -= dt
        else:
            i.fire = i.fire_pressed = True
            self.burst_t -= dt
            if self.burst_t <= 0:
                self.burst_t = random.uniform(.5, 1.4) * (1.5 if kind == "heavy" else 1)
                self.pause_t = random.uniform(.3, .9) / (0.7 + self.diff.dmg * 0.3)
        if kind == "boss" and w.d.key == "bazooka":
            self.pause_t = max(self.pause_t, 0.0)
        if self.gren_t <= 0 and 280 < dist < 520 and kind in ("soldier", "boss") and self.grenades > 0:
            self.gren_t = random.uniform(5, 10)
            self.aim -= 0.5 * self.face
            i.grenade = True
        elif self.gren_t <= 0:
            self.gren_t = 2.0
        # recarga cuando está sin balas
        if w.ammo == 0 and not w.reloading:
            i.reload = True
        if kind == "boss" and not self.summoned and self.hp < self.max_hp * 0.5:
            self.summoned = True
            self.match.boss_reinforce(self)

    def draw_overlay(self, surf, off):
        x, y = self.pos.x - off[0], self.pos.y - off[1] - self.cur_h - 10
        if self.kind != "boss" and (self.hp < self.max_hp or self.match.mode != "survival"):
            w = 34
            pygame.draw.rect(surf, (20, 24, 32), (x - w / 2 - 1, y - 1, w + 2, 6))
            pygame.draw.rect(surf, (230, 70, 60) if self.hp / self.max_hp < 0.4 else (240, 190, 50),
                             (x - w / 2, y, w * max(0, self.hp) / self.max_hp, 4))
        if self.kind == "sniper" and self.charge > 0.15 and self.target and not self.dead:
            a = self.aim
            p0 = self.muzzle_pos()
            p1 = p0 + Vector2(math.cos(a), math.sin(a)) * 1600
            for k in range(1, 160):
                q = p0.lerp(p1, k / 160)
                if self.match.level.solid_at(q.x, q.y):
                    p1 = q
                    break
            col = (255, int(200 - 160 * min(1, self.charge)), 60)
            pygame.draw.line(surf, col, p0 - Vector2(off), p1 - Vector2(off), 1 + int(self.charge * 2))


def approach_angle(a, target, step):
    d = angle_diff(target, a)
    return a + max(-step, min(step, d))
