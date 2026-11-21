"""Personaje base (jugadores y bots): física, jetpack, armas, granadas, cuerpo a cuerpo, dibujo."""
import math
import random

import pygame
from pygame.math import Vector2

from bullet import Grenade
from settings import (GRAVITY, JET_ACCEL, JET_FUEL, JET_MAX_UP, JET_REGEN_AIR, JET_REGEN_GROUND, JET_USE, JUMP_V,
                      MAX_FALL, MAX_GRENADES, MELEE_DAMAGE, PLAYER_HP, REGEN_DELAY, REGEN_RATE, RUN_SPEED,
                      START_GRENADES)
from sprites import blit_rotated
from weapon import Weapon

_squash = {}


def approach(v, target, step):
    if v < target:
        return min(v + step, target)
    return max(v - step, target)


def rot(v, a):
    c, s = math.cos(a), math.sin(a)
    return Vector2(v.x * c - v.y * s, v.x * s + v.y * c)


def angle_diff(a, b):
    return (a - b + math.pi) % (2 * math.pi) - math.pi


class Character:
    is_player = False
    is_barrel = False
    local = True          # controlado en esta máquina (cámara, sacudidas, mira)
    net_mode = None       # None | "remote" (host: movido por la red) | "predict" (cliente: su soldado) | "puppet"

    def __init__(self, match, pos, skin, team, name="", hp=PLAYER_HP, w=24, h=44):
        self.match = match
        self.skin, self.team, self.name = skin, team, name
        self.w, self.h = w, h
        self.cur_h = h
        self.sc = h / 44.0
        self.pos = Vector2(pos)
        self.vel = Vector2()
        self.push = 0.0
        self.rect = pygame.Rect(0, 0, w, h)
        self.max_hp = self.hp = hp
        self.dead = False
        self.dead_t = 0.0
        self.respawn_t = 0.0
        self.face, self.aim = 1, 0.0
        self.grounded = False
        self.hit_wall = False
        self.coyote = 0.0
        self.jet_delay = 0.0
        self.jet_idle = 0.0
        self.max_fuel = self.fuel = JET_FUEL
        self.jet_locked = False
        self.jetting = False
        self.infinite_fuel = False
        self.infinite_grenades = False
        self.jet_fx_t = 0.0
        self.crouch = False
        self.weapons = [None, None]
        self.cur = 0
        self.grenades, self.max_grenades = START_GRENADES, MAX_GRENADES
        self.shield = self.shield_t = 0.0
        self.nitro_t = self.invis_t = 0.0
        self.flash = 0.0
        self.since_hit = 99.0
        self.protect = 0.0
        self.melee_cd = self.melee_t = self.gren_cd = 0.0
        self.anim_t = self.run_phase = 0.0
        self.run_speed = RUN_SPEED
        self.mag_mul = self.reload_mul = self.dmg_mul = 1.0
        self.knock_resist = 1.0
        self.kills = self.deaths = self.score = self.shots = self.hits = 0
        self.damage_dealt = 0.0
        self.streak = 0
        self.streak_t = 0.0
        self.net_knock = Vector2()
        a = match.atlas
        off = a.offset(f"{skin}_idle", "shoulder")
        self.shoulder_off = off if off is not None else Vector2(0, -24 * self.sc)
        hand = a.offset(f"{skin}_arm", "hand")
        self.arm_len = hand.x if hand is not None else 16 * self.sc
        self.sync_rect()

    # ------------------------------------------------------------ utilidades
    @property
    def weapon(self):
        return self.weapons[self.cur]

    @property
    def center(self):
        return Vector2(self.rect.center)

    def sync_rect(self):
        self.rect.size = (self.w, self.cur_h)
        self.rect.midbottom = (round(self.pos.x), math.ceil(self.pos.y))

    def shoulder(self):
        k = 0.72 if self.crouch else 1.0
        return Vector2(self.pos.x + self.shoulder_off.x * self.face, self.pos.y + self.shoulder_off.y * k)

    def muzzle_pos(self):
        w = self.weapon
        a = self.match.atlas
        flip_y = self.face < 0
        m = a.offset(w.d.sprite, "muzzle", flip_y=flip_y, scale=self.sc, default=Vector2(24 * self.sc, 0))
        grip = self.shoulder() + rot(Vector2(self.arm_len, 0), self.aim)
        return grip + rot(m, self.aim)

    def give_weapon(self, key, slot=None):
        slot = self.cur if slot is None else slot
        self.weapons[slot] = Weapon(key, self)
        return self.weapons[slot]

    def add_velocity(self, v):
        """Impulso (explosión, retroceso, golpe). En el host, los jugadores remotos lo
        acumulan para que su cliente (que simula su propio movimiento) lo aplique."""
        if self.net_mode == "remote":
            self.net_knock += Vector2(v)
        else:
            self.vel += Vector2(v)

    def heal(self, amount):
        self.hp = min(self.max_hp, self.hp + amount)

    def can_stand(self):
        if self.cur_h == self.h:
            return True
        r = pygame.Rect(0, 0, self.w, self.h)
        r.midbottom = (round(self.pos.x), math.ceil(self.pos.y))
        return not self.match.level.rects_in(r)

    # ------------------------------------------------------------ bucle
    def update(self, dt, inp):
        self.anim_t += dt
        self.flash = max(0.0, self.flash - dt)
        self.protect = max(0.0, self.protect - dt)
        self.melee_cd = max(0.0, self.melee_cd - dt)
        self.melee_t = max(0.0, self.melee_t - dt)
        self.gren_cd = max(0.0, self.gren_cd - dt)
        self.streak_t = max(0.0, self.streak_t - dt)
        if self.streak_t <= 0:
            self.streak = 0
        self.since_hit += dt
        if self.dead:
            self.dead_t += dt
            self.respawn_t -= dt
            return
        predict = self.net_mode == "predict"
        if not predict:
            for name in ("shield_t", "nitro_t", "invis_t"):
                v = getattr(self, name)
                if v > 0:
                    setattr(self, name, max(0.0, v - dt))
            if self.shield_t <= 0:
                self.shield = 0
            if self.since_hit > REGEN_DELAY and self.hp < self.max_hp:
                self.hp = min(self.max_hp, self.hp + REGEN_RATE * dt)
        if inp.aim_angle is not None:
            self.aim = inp.aim_angle
        self.face = 1 if math.cos(self.aim) >= 0 else -1
        if self.net_mode == "remote":
            self.apply_net_motion(dt, inp)
        else:
            self.control(dt, inp)
            self.physics(dt)
        if predict:
            # el cliente sólo predice el movimiento; disparos y daño los resuelve el host
            for w in self.weapons:
                if w:
                    w.kick = max(0.0, w.kick - dt * 8)
            return
        self.combat(dt, inp)
        if self.pos.y > self.match.level.pixel_h + 160:
            self.take_damage(9999, None, source="void")

    # ------------------------------------------------------------ red
    def apply_net_motion(self, dt, inp):
        """Host: coloca a un jugador remoto donde su cliente dice que está."""
        motion = getattr(inp, "motion", None)
        if not motion:
            self.vel.update(0, 0)
            return
        x, y, vx, vy, flags, age, ss = motion
        if ss != getattr(self, "spawn_seq", ss):
            return                      # paquete anterior a la última reaparición
        lvl = self.match.level
        x = max(0.0, min(float(lvl.pixel_w), x))
        y = min(float(lvl.pixel_h + 400), y)
        ahead = min(0.1, max(0.0, age))
        target = Vector2(x + vx * ahead, y + vy * ahead)
        if target.distance_to(self.pos) > 160:
            self.pos = target
        else:
            self.pos += (target - self.pos) * min(1.0, dt * 22)
        self.vel.update(vx, vy)
        self.grounded = bool(flags & 2)
        want = bool(flags & 4)
        if want != self.crouch:
            self.crouch = want
            self.cur_h = int(self.h * 0.7) if want else self.h
        self.jetting = bool(flags & 8)
        if self.grounded and abs(vx) > 20:
            self.run_phase += dt * abs(vx) / RUN_SPEED
        if self.jetting:
            self.jet_fx_t -= dt
            if self.jet_fx_t <= 0:
                self.jet_fx_t = 0.03
                back = Vector2(-self.face * 12 * self.sc, -14 * self.sc)
                self.match.fx.jet(self.pos + back, self.vel)
        self.sync_rect()

    # ------------------------------------------------------------ control
    def control(self, dt, inp):
        spd = self.run_speed * (1.35 if self.nitro_t > 0 else 1.0) * (0.55 if self.crouch else 1.0)
        w = self.weapon
        if w and w.d.spinup and w.spin > 0.2:
            spd *= 0.65
        target = inp.move * spd
        if inp.move == 0:
            acc = 3200 if self.grounded else 450
        else:
            acc = 2900 if self.grounded else 1700
        self.vel.x = approach(self.vel.x, target, acc * dt)
        want = inp.crouch and self.grounded
        if want and not self.crouch:
            self.crouch, self.cur_h = True, int(self.h * 0.7)
        elif not want and self.crouch and self.can_stand():
            self.crouch, self.cur_h = False, self.h
        if inp.jet_pressed and (self.grounded or self.coyote > 0) and not self.crouch:
            self.vel.y = -JUMP_V
            self.grounded = False
            self.coyote = 0
            self.jet_delay = 0.14
            self.match.fx.dust(self.pos, 5)
        self.jet_delay = max(0.0, self.jet_delay - dt)
        free = self.infinite_fuel or self.nitro_t > 0
        can = (self.fuel > 0 or free) and not self.jet_locked
        self.jetting = bool(inp.jet and not self.grounded and self.jet_delay <= 0 and can)
        if self.jetting:
            if self.vel.y > -JET_MAX_UP:
                self.vel.y = max(-JET_MAX_UP, self.vel.y - JET_ACCEL * dt)
            if not free:
                self.fuel -= JET_USE * dt
                if self.fuel <= 0:
                    self.fuel, self.jet_locked = 0.0, True
                    self.match.fx.text(self.pos - Vector2(0, 56), "¡SIN COMBUSTIBLE!", (255, 120, 60), 18)
            self.jet_idle = 0.0
            self.jet_fx_t -= dt
            if self.jet_fx_t <= 0:
                self.jet_fx_t = 0.02
                back = Vector2(-self.face * 12 * self.sc, -14 * self.sc)
                self.match.fx.jet(self.pos + back, self.vel, 1.4 if self.nitro_t > 0 else 1.0)
        else:
            self.jet_idle += dt
            if self.grounded:
                self.fuel = min(self.max_fuel, self.fuel + JET_REGEN_GROUND * dt)
            elif self.jet_idle > 0.6:
                self.fuel = min(self.max_fuel, self.fuel + JET_REGEN_AIR * dt)
            if self.jet_locked and self.fuel >= 20:
                self.jet_locked = False
        self.vel.y = min(self.vel.y + GRAVITY * dt, MAX_FALL)

    # ------------------------------------------------------------ física
    def physics(self, dt):
        lvl = self.match.level
        self.hit_wall = False
        was_vy = self.vel.y
        dx = self.vel.x + self.push
        self.pos.x += dx * dt
        self.sync_rect()
        for r in lvl.rects_in(self.rect):
            if self.rect.colliderect(r):
                self.pos.x = r.left - self.w / 2 if dx > 0 else r.right + self.w / 2
                self.vel.x = 0
                self.hit_wall = True
                self.sync_rect()
        self.pos.y += self.vel.y * dt
        self.sync_rect()
        landed = False
        for r in lvl.rects_in(self.rect):
            if self.rect.colliderect(r):
                if self.vel.y > 0:
                    self.pos.y = r.top
                    landed = True
                else:
                    self.pos.y = r.bottom + self.cur_h
                self.vel.y = 0
                self.sync_rect()
        feet = pygame.Rect(self.rect.left + 2, self.rect.bottom, self.w - 4, 2)
        was_grounded = self.grounded
        self.grounded = bool(lvl.rects_in(feet)) and self.vel.y >= 0
        if self.grounded:
            self.coyote = 0.09
            self.push = lvl.conveyor_at(self.pos.x, self.pos.y + 2) * 90.0
            if landed and not was_grounded and was_vy > 420:
                self.match.fx.dust(self.pos, 8, 90)
                self.match.sfx("land", self.pos, 0.5)
                if self.is_player and self.local:
                    self.match.camera.add_trauma(min(0.3, was_vy / 3500))
        else:
            self.coyote = max(0.0, self.coyote - dt)
            self.push = 0.0
        speed = abs(self.vel.x)
        if self.grounded and speed > 20:
            self.run_phase += dt * speed / RUN_SPEED

    # ------------------------------------------------------------ combate
    def combat(self, dt, inp):
        for i, w in enumerate(self.weapons):
            if w:
                w.update(dt, inp.fire if i == self.cur else False, i == self.cur)
        w = self.weapon
        if inp.swap and not inp.pickup:
            self.swap_weapon()
        if inp.reload and w:
            w.start_reload()
        if inp.grenade:
            self.throw_grenade()
        if inp.melee:
            self.melee()
        w = self.weapon
        if w:
            firing = inp.fire if w.d.auto else inp.fire_pressed
            if firing:
                w.try_fire()

    def swap_weapon(self):
        other = 1 - self.cur
        if self.weapons[other] is None:
            return
        if self.weapon:
            self.weapon.cancel_reload()
            self.weapon.spin = 0
        self.cur = other
        self.match.sfx("reload", self.pos, 0.4)

    def throw_grenade(self, vel=None):
        if (self.grenades <= 0 and not getattr(self, "infinite_grenades", False)) or self.gren_cd > 0:
            return
        if not getattr(self, "infinite_grenades", False):
            self.grenades -= 1
        self.gren_cd = 0.6
        if vel is None:
            d = Vector2(math.cos(self.aim), math.sin(self.aim))
            vel = d * 900 + self.vel * 0.5
        self.match.grenades.append(Grenade(self.match, self.shoulder(), vel, self))
        self.match.sfx("grenade", self.pos)

    def melee(self):
        if self.melee_cd > 0:
            return
        self.melee_cd, self.melee_t = 0.55, 0.16
        self.match.sfx("melee", self.pos)
        d = Vector2(math.cos(self.aim), math.sin(self.aim))
        sh = self.shoulder()
        box = pygame.Rect(0, 0, 58, 54)
        box.center = (sh.x + d.x * 36, sh.y + d.y * 24)
        for t in self.match.targets():
            if t is self or not self.match.can_damage(self, t):
                continue
            if box.colliderect(t.rect):
                t.take_damage(MELEE_DAMAGE * self.dmg_mul, self, knock=d * 520 + Vector2(0, -160), hitpos=Vector2(t.rect.center))
        self.add_velocity(d * 140)

    def take_damage(self, amount, owner=None, knock=None, hitpos=None, head=False, source="bullet"):
        if self.dead or (self.protect > 0 and source != "void"):
            return 0
        m = self.match
        if self.shield > 0 and source != "void":
            absorbed = min(self.shield, amount)
            self.shield -= absorbed
            amount -= absorbed
            m.fx.spark(self.center, None, 4, (120, 190, 255))
            m.sfx("shield", self.pos, 0.5)
        if knock is not None:
            self.add_velocity(Vector2(knock) * self.knock_resist)
            if self.grounded and knock[1] < -100:
                self.grounded = False
        if amount <= 0:
            return 0
        self.hp -= amount
        self.flash = 0.09
        self.since_hit = 0.0
        hp = hitpos if hitpos is not None else self.center
        direction = Vector2(knock) if knock is not None and Vector2(knock).length() > 0 else Vector2(0, -1)
        m.fx.blood(hp, direction, 5 if amount < 30 else 10)
        m.on_damage(self, owner, amount, hp, head)
        if self.hp <= 0:
            self.die(owner)
        else:
            m.sfx("hurt" if self.is_player else "hit", self.pos, 0.7)
        return amount

    def die(self, killer):
        self.dead = True
        self.dead_t = 0.0
        self.deaths += 1
        self.hp = 0
        self.vel = Vector2()
        m = self.match
        m.sfx("death", self.pos)
        img = m.atlas.get(f"{self.skin}_idle", flip_x=self.face < 0)
        cvel = (random.uniform(-160, 160), -random.uniform(250, 480))
        m.fx.corpse(img, self.center, cvel)
        m.net_event("co", [self.skin, self.face < 0, round(self.center.x, 1), round(self.center.y, 1),
                           round(cvel[0]), round(cvel[1])])
        m.fx.blood(self.center, Vector2(0, -1), 18)
        m.fx.emit(self.center.x, self.center.y, 0, 0, 0.25, 22, (255, 255, 255), (255, 120, 60), add=True)
        m.on_kill(self, killer)

    # ------------------------------------------------------------ dibujo
    def draw(self, surf, off):
        if self.dead:
            return
        a = self.match.atlas
        flip = self.face < 0
        moving = self.grounded and abs(self.vel.x) > 25
        if not self.grounded:
            name = a.frame(f"{self.skin}_air", 0)
        elif moving:
            name = a.frame(f"{self.skin}_run", self.run_phase)
        else:
            name = a.frame(f"{self.skin}_idle", 0)
        img = a.get(name, flip_x=flip)
        piv = a.pivot(name, flip_x=flip)
        if self.crouch:
            key = (id(a), name, flip, "c")
            if key not in _squash:
                _squash[key] = pygame.transform.scale(img, (img.get_width(), int(img.get_height() * 0.72)))
            img = _squash[key]
            piv = Vector2(piv.x, piv.y * 0.72)
        alpha = 255
        if self.invis_t > 0:
            alpha = 55 if (self.is_player and self.local) else 22
        if self.protect > 0 and int(self.protect * 14) % 2 == 0:
            alpha = min(alpha, 90)
        if self.flash > 0 or alpha < 255:
            img = img.copy()
            if self.flash > 0:
                img.fill((150, 150, 150, 0), special_flags=pygame.BLEND_RGB_ADD)
            if alpha < 255:
                img.set_alpha(alpha)
        px, py = self.pos.x - off[0], self.pos.y - off[1]
        surf.blit(img, (round(px - piv.x), round(py - piv.y)))
        # brazo + arma
        sh = self.shoulder() - Vector2(off)
        flip_y = flip
        ang_deg = -math.degrees(self.aim)
        arm = a.get(f"{self.skin}_arm", flip_y=flip_y)
        armp = a.pivot(f"{self.skin}_arm", flip_y=flip_y)
        w = self.weapon
        swing = 0.0
        if self.melee_t > 0:
            swing = (self.melee_t / 0.16) * (60 if not flip else -60)
        tmp_alpha = alpha
        parts = [(arm, armp, sh, ang_deg + swing)]
        if w:
            wi = a.get(w.d.sprite, flip_y=flip_y, scale=self.sc)
            wp = a.pivot(w.d.sprite, flip_y=flip_y, scale=self.sc)
            grip = sh + rot(Vector2(self.arm_len, 0), self.aim) - rot(Vector2(w.kick * 4, 0), self.aim)
            parts.append((wi, wp, grip, ang_deg))
        for im, pv, pos, ang in parts:
            if tmp_alpha < 255:
                im = im.copy()
                im.set_alpha(tmp_alpha)
            blit_rotated(surf, im, pos, pv, ang)
        if self.melee_t > 0:
            k = 1 - self.melee_t / 0.16
            pts = []
            for i in range(9):
                aa = self.aim + (-0.9 + 1.8 * i / 8) * (1 if not flip else -1) * (0.6 + 0.4 * k)
                pts.append(sh + Vector2(math.cos(aa), math.sin(aa)) * (46 + 10 * k))
            if len(pts) > 1:
                pygame.draw.lines(surf, (255, 255, 255), False, pts, 4)
        if self.shield > 0:
            c = self.center - Vector2(off)
            pygame.draw.circle(surf, (110, 190, 255), (int(c.x), int(c.y)), int(self.h * 0.62), 2)
        self.draw_overlay(surf, off)

    def draw_overlay(self, surf, off):
        pass
