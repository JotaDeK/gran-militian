"""Armas: definiciones (arsenal del GDD) y la clase Weapon (munición, recarga, cadencia)."""
import math
import random
from dataclasses import dataclass

from pygame.math import Vector2

from bullet import Bullet


@dataclass(frozen=True)
class WeaponDef:
    key: str
    name: str
    damage: float
    rate: float            # disparos por segundo
    mag: int
    reserve: int
    reload: float
    speed: float
    spread: float          # grados
    life: float            # segundos de vida de la bala (alcance = speed * life)
    recoil: float = 0.0
    pellets: int = 1
    kind: str = "bullet"   # bullet | pellet | rocket | flame
    auto: bool = True
    pierce: bool = False
    knock: float = 140.0
    expl_radius: float = 0.0
    expl_damage: float = 0.0
    spinup: float = 0.0
    unlock: int = 1        # nivel de jugador para desbloquearla
    shake: float = 0.08
    color: tuple = (255, 230, 120)

    @property
    def sprite(self):
        return "wpn_" + self.key

    @property
    def range_px(self):
        return self.speed * self.life


WEAPONS = {w.key: w for w in [
    WeaponDef("pistol", "Pistola", 14, 4.5, 12, 72, 1.0, 1100, 1.5, .9, recoil=60, auto=False, unlock=1),
    WeaponDef("uzi", "Uzi", 8, 14, 30, 150, 1.3, 1000, 5.0, .45, recoil=40, unlock=1),
    WeaponDef("ak47", "AK-47", 14, 9, 30, 120, 1.6, 1250, 2.5, .85, recoil=90, unlock=2, shake=.1),
    WeaponDef("shotgun", "Escopeta", 9, 1.3, 6, 36, 1.5, 1000, 9.0, .35, recoil=380, pellets=8, kind="pellet",
              auto=False, knock=90, unlock=3, shake=.28),
    WeaponDef("sniper", "Francotiradora", 85, .9, 5, 20, 2.2, 2600, .2, 1.2, recoil=260, auto=False, pierce=True,
              knock=500, unlock=4, shake=.3),
    WeaponDef("bazooka", "Bazuca", 40, .8, 2, 8, 2.0, 700, 1.0, 3.0, recoil=420, kind="rocket", auto=False,
              expl_radius=135, expl_damage=90, unlock=5, shake=.35),
    WeaponDef("flamethrower", "Lanzallamas", 3.2, 30, 120, 260, 2.2, 520, 9.0, .38, kind="flame", pierce=True,
              knock=20, unlock=6, shake=.03, color=(255, 160, 40)),
    WeaponDef("minigun", "Minigun", 9, 18, 100, 300, 2.5, 1150, 4.5, .7, recoil=55, spinup=.55, unlock=7, shake=.12),
]}
WEAPON_ORDER = list(WEAPONS)


class Weapon:
    def __init__(self, key, owner):
        self.d = WEAPONS[key]
        self.owner = owner
        self.ammo = self.mag_cap()
        self.reserve = self.d.reserve
        self.cooldown = 0.0
        self.reloading = False
        self.reload_t = 0.0
        self.spin = 0.0
        self.kick = 0.0

    def mag_cap(self):
        return max(1, int(self.d.mag * self.owner.mag_mul))

    @property
    def reload_progress(self):
        total = self.d.reload * self.owner.reload_mul
        return 1 - max(0.0, self.reload_t) / total if self.reloading else 0.0

    def update(self, dt, trigger, active):
        self.cooldown = max(0.0, self.cooldown - dt)
        self.kick = max(0.0, self.kick - dt * 8)
        if self.d.spinup:
            if active and trigger and not self.reloading:
                self.spin = min(1.0, self.spin + dt / self.d.spinup)
            else:
                self.spin = max(0.0, self.spin - dt * 1.4)
        if self.reloading:
            self.reload_t -= dt
            if self.reload_t <= 0:
                take = min(self.mag_cap() - self.ammo, self.reserve)
                self.ammo += take
                self.reserve -= take
                self.reloading = False

    def start_reload(self):
        if self.reloading or self.ammo >= self.mag_cap() or self.reserve <= 0:
            return False
        self.reloading = True
        self.reload_t = self.d.reload * self.owner.reload_mul
        self.owner.match.sfx("reload", self.owner.pos)
        return True

    def cancel_reload(self):
        self.reloading = False

    def add_ammo(self, frac):
        self.reserve += int(self.d.reserve * frac)

    def try_fire(self):
        o, d = self.owner, self.d
        if self.reloading or self.cooldown > 0:
            return False
        if self.ammo <= 0:
            if not self.start_reload():
                self.cooldown = 0.3
                o.match.sfx("empty", o.pos, 0.6)
            return False
        if d.spinup and self.spin < 1:
            return False
        self.ammo -= 1
        self.cooldown = 1.0 / d.rate
        self.kick = 1.0
        origin = o.muzzle_pos()
        base = o.aim
        dmg = d.damage * o.dmg_mul
        m = o.match
        for _ in range(d.pellets):
            if d.pellets > 1:
                ang = base + math.radians(random.uniform(-d.spread, d.spread))
            else:
                ang = base + math.radians(max(-3 * d.spread, min(3 * d.spread, random.gauss(0, d.spread))))
            vel = Vector2(math.cos(ang), math.sin(ang)) * d.speed * random.uniform(0.95, 1.05 if d.pellets > 1 else 1.0)
            m.bullets.append(Bullet(m, origin, vel, o, d, dmg))
        dirv = Vector2(math.cos(base), math.sin(base))
        o.vel -= Vector2(dirv.x, dirv.y * 0.5) * d.recoil
        o.shots += 1
        if d.kind != "flame":
            m.fx.muzzle(origin, base, d.color)
            if d.kind in ("bullet", "pellet") and random.random() < 0.7:
                m.fx.casing(o.shoulder(), base)
        m.sfx("shoot_" + d.key, o.pos, 0.55 if d.kind == "flame" else 1.0)
        if o.is_player:
            m.camera.add_trauma(d.shake)
            m.camera.add_kick(-dirv * d.recoil * 0.012)
        if self.ammo <= 0:
            self.start_reload()
        return True
