"""Una partida: entidades, oleadas, reglas de cada modo, explosiones, cámara y dibujo del mundo."""
import math
import random

import pygame
from pygame.math import Vector2

from camera import Camera
from enemy import DM_DIFFS, ENEMY_TYPES, Difficulty, Enemy
from items import Barrel, Item
from level import Level
from particles import ParticleSystem
from player import Player
from settings import (DM_KILLS, DM_TIME, MODE_DM, MODE_PRACTICE, MODE_SURVIVAL, SCREEN_H, SCREEN_W, SURVIVAL_WAVES,
                      UPGRADES)
from weapon import WEAPON_ORDER


class Match:
    def __init__(self, game, mode, map_index, pcfgs, diff_idx=1, unlocked=None):
        self.game = game
        self.atlas, self.audio, self.opts = game.atlas, game.audio, game.opts
        self.mode, self.map_index, self.diff_idx = mode, map_index, diff_idx
        self.level = Level(map_index, self.atlas)
        self.camera = Camera(self.level.pixel_w, self.level.pixel_h)
        self.camera.shake_on = bool(self.opts.get("shake", True))
        self.fx = ParticleSystem()
        self.two_players = len(pcfgs) == 2
        self.coop = self.two_players and mode != MODE_DM
        self.infinite_lives = mode != MODE_SURVIVAL
        self.unlocked = unlocked or ["pistol", "uzi"]
        if mode == MODE_PRACTICE:
            self.unlocked = list(WEAPON_ORDER)
        self.players, self.enemies = [], []
        self.bullets, self.grenades, self.items, self.barrels = [], [], [], []
        self.pending = []
        self.t = 0.0
        self.time_scale = 1.0
        self.slow_t = 0.0
        self.hitstop = 0.0
        self.phase, self.phase_t = "countdown", 3.4
        self.announcements = []
        self.banner = None
        self.over = False
        self.finished = False
        self.over_t = 0.0
        self.result = None
        self.victory = False
        self.winner = None
        self.wave, self.queue, self.spawn_t = 0, [], 0.0
        self.boss = None
        self.dm_time = DM_TIME
        self.item_t = 6.0
        self.hurt_flash = 0.0
        self.duration = 0.0
        self.upgrade_list, self.upgrade_i, self.upgrade_choices = [], 0, []
        for i, c in enumerate(pcfgs):
            self.players.append(Player(self, c, i, self.level.player_spawns[i % len(self.level.player_spawns)]))
        for p in self.level.barrel_spawns:
            self.barrels.append(Barrel(self, p))
        for p in random.sample(self.level.item_spawns, min(len(self.level.item_spawns), 4)):
            self.spawn_random_item(p)
        if mode == MODE_DM and not self.two_players:
            d = DM_DIFFS[diff_idx]
            for k in range(3):
                e = self.spawn_enemy("soldier", d, team=10 + k, weapons=[random.choice(["pistol", "uzi", "ak47", "shotgun"])],
                                     name=f"BOT {k + 1}")
                e.protect = 2.0
        elif mode == MODE_PRACTICE:
            d = Difficulty(1.0, .35, 9, .9, 2.5, 0, 1400)
            for k in range(3):
                self.spawn_enemy("soldier", d, team=10 + k, name="Blanco")
        self.camera.snap([p.center for p in self.players])
        self.audio.play_music(f"map{map_index + 1}")

    # ------------------------------------------------------------ utilidades
    @property
    def characters(self):
        return self.players + self.enemies

    def targets(self):
        return [c for c in self.characters if not c.dead] + [b for b in self.barrels if not b.dead]

    def can_damage(self, owner, target):
        if owner is None or owner is target:
            return True
        return owner.team != target.team

    def hostiles_of(self, c):
        return [o for o in self.characters if not o.dead and o.team != c.team]

    def sfx(self, name, pos=None, vol=1.0):
        if pos is not None:
            d = Vector2(pos).distance_to(self.camera.center)
            vol *= max(0.12, 1 - d / 1500)
        self.audio.play(name, vol)

    def announce(self, text, color=(255, 255, 255), size=44, life=1.8):
        self.announcements.append([text, color, size, life, life])
        del self.announcements[:-3]

    # ------------------------------------------------------------ spawns
    def pick_spawn(self, c):
        lvl = self.level
        pts = list(lvl.player_spawns) + list(lvl.enemy_spawns) if c.is_player else list(lvl.enemy_spawns)
        hostiles = [h.center for h in self.hostiles_of(c)] if c.is_player else [p.center for p in self.players if not p.dead]
        view = pygame.Rect(self.camera.origin, self.camera.view_size()).inflate(-80, -80)
        best, bs = pts[0], -1
        for p in pts:
            md = min((Vector2(p).distance_to(h) for h in hostiles), default=500)
            s = min(md, 900) + random.random() * 120
            if not c.is_player and view.collidepoint(p.x, p.y - 20):
                s -= 400
            if s > bs:
                best, bs = p, s
        return best

    def spawn_enemy(self, kind, diff, team=2, weapons=None, name=None, pos=None):
        if pos is None:
            if kind == "sniper" and self.level.perches:
                pos = random.choice(self.level.perches)
            else:
                pos = self.pick_spawn(type("X", (), {"is_player": False, "hostiles_of": None, "center": Vector2()})())
        e = Enemy(self, pos, kind, diff, team, weapons, name)
        self.enemies.append(e)
        self.sfx("spawn", pos, 0.5)
        return e

    def spawn_random_item(self, pos):
        if random.random() < 0.3:
            Item_ = Item(self, "crate", pos, weapon=random.choice(self.unlocked))
        else:
            kind = random.choices(["medkit", "ammo", "shield", "nitro", "ghost"], [3, 3, 1.5, 1.2, 1])[0]
            Item_ = Item(self, kind, pos)
        self.items.append(Item_)

    def drop_loot(self, e):
        r = random.random()
        pos = Vector2(e.pos)
        if e.kind == "boss":
            for k, kind in enumerate(("medkit", "ammo", "shield")):
                self.items.append(Item(self, kind, pos + Vector2(-40 + 40 * k, -20), ttl=30))
        elif r < 0.16:
            self.items.append(Item(self, random.choice(["medkit", "ammo", "ammo", "shield", "nitro", "ghost"]), pos, ttl=18))
        elif r < 0.22 and self.unlocked:
            self.items.append(Item(self, "crate", pos, weapon=random.choice(self.unlocked), ttl=18))

    def boss_reinforce(self, boss):
        d = Difficulty(1.0, boss.diff.dmg, boss.diff.spread, boss.diff.react, boss.diff.turn, boss.diff.lead, 2400)
        for _ in range(3):
            self.spawn_enemy("soldier", d)
        self.announce("¡REFUERZOS!", (255, 120, 80), 40)

    # ------------------------------------------------------------ eventos de combate
    def on_damage(self, victim, owner, amount, pos, head):
        if owner is not None and owner is not victim and getattr(owner, "is_player", False):
            owner.hits += 1
            owner.damage_dealt += amount
            owner.hitmarker = 0.14
            if head:
                self.fx.text(pos - Vector2(0, 14), "¡CABEZAZO!", (255, 190, 60), 24, 1.0)
        if amount >= 1:
            col = (255, 120, 90) if getattr(victim, "is_player", False) else (255, 235, 140)
            self.fx.text(pos - Vector2(random.uniform(-8, 8), 8), str(int(amount)), col, 18 if amount < 40 else 24, 0.7)
        if victim.is_player:
            victim.hurt_t = 0.4
            self.camera.add_trauma(min(0.5, 0.15 + amount / 120))

    def on_kill(self, victim, killer):
        pts = victim.t["score"] if hasattr(victim, "t") else 100
        if killer is not None and killer is not victim:
            killer.kills += 1
            killer.score += pts
            killer.streak += 1
            killer.streak_t = 4.0
            if killer.is_player:
                killer.hitmarker_kill = True
                killer.hitmarker = 0.25
                names = {2: "¡DOBLE BAJA!", 3: "¡TRIPLE BAJA!", 4: "¡RACHA x4!", 5: "¡IMPARABLE x5!"}
                if killer.streak >= 2:
                    self.announce(names.get(min(killer.streak, 5), f"¡RACHA x{killer.streak}!"), (255, 210, 70), 46)
                self.hitstop = max(self.hitstop, 0.05)
        if getattr(victim, "kind", "") == "boss":
            self.slow_t = 1.6
            self.camera.add_trauma(1.0)
            for k in range(5):
                self.pending.append([0.12 * k, victim.center + Vector2(random.uniform(-40, 40), random.uniform(-60, 40)), 90, 0, None])
        if isinstance(victim, Enemy):
            self.drop_loot(victim)
        if victim.is_player:
            self.announce(f"{victim.name} cayó", (255, 120, 110), 30, 1.4)
        if self.mode == MODE_DM:
            self.check_dm()

    def can_respawn(self, p):
        return p.lives is None or p.lives > 0

    # ------------------------------------------------------------ explosiones
    def queue_explosion(self, pos, delay, radius, damage, owner):
        self.pending.append([delay, Vector2(pos), radius, damage, owner])

    def explode(self, pos, radius, damage, owner):
        pos = Vector2(pos)
        self.fx.explosion(pos, radius)
        self.sfx("explosion", pos)
        dcam = pos.distance_to(self.camera.center)
        self.camera.add_trauma(max(0.0, 0.8 * (1 - dcam / 1100)))
        self.hitstop = max(self.hitstop, 0.05)
        for c in [c for c in self.characters if not c.dead]:
            r = c.rect
            nearest = Vector2(max(r.left, min(pos.x, r.right)), max(r.top, min(pos.y, r.bottom)))
            d = pos.distance_to(nearest)
            if d >= radius:
                continue
            f = 1 - d / radius
            kd = Vector2(c.rect.center) - pos
            kd = kd.normalize() if kd.length() > 1 else Vector2(0, -1)
            knock = kd * (950 * f) + Vector2(0, -280 * f)
            if c is owner:
                c.take_damage(damage * f * 0.5, owner, knock=knock, hitpos=nearest, source="explosion")
            elif self.can_damage(owner, c):
                c.take_damage(damage * f, owner, knock=knock, hitpos=nearest, source="explosion")
        for b in self.barrels:
            if b.dead:
                continue
            d = pos.distance_to(Vector2(b.rect.center))
            if d < radius + 20:
                b.take_damage(damage * (1 - d / (radius + 20)) * 1.4 + 5, owner, hitpos=Vector2(b.rect.center))

    # ------------------------------------------------------------ oleadas (Supervivencia)
    def survival_diff(self):
        w, mi = self.wave, self.map_index
        return Difficulty((1 + .10 * (w - 1)) * (1 + .12 * mi) * (1.3 if self.coop else 1.0),
                          .7 + .04 * w + .08 * mi, max(1.5, 7 - .4 * (w - 1) - .7 * mi), max(.18, .7 - .05 * w),
                          3 + .3 * w, min(1.0, .1 * w), 2600)

    def compose(self, w):
        if w >= SURVIVAL_WAVES:
            return ["boss"] + ["soldier"] * 2
        comp = ["soldier"] * (2 + w + self.map_index // 2)
        if w >= 3:
            comp += ["sniper"] * (1 + (w - 3) // 3)
        if w >= 4:
            comp += ["flyer"] * (1 + (w - 4) // 2)
        if w >= 6:
            comp += ["heavy"] * (1 + (w - 6) // 2)
        random.shuffle(comp)
        return comp

    def start_wave(self, w):
        self.wave = w
        self.queue = self.compose(w)
        self.spawn_t = 1.6
        self.phase = "play"
        boss = w >= SURVIVAL_WAVES
        self.banner = ["¡JEFE FINAL!" if boss else f"OLEADA {w}", "Derrota al Comandante" if boss else f"{len(self.queue)} enemigos", 2.4, 2.4]
        self.sfx("wave")
        if boss:
            self.audio.play_music("boss")
        elif w == 1 or self.audio._want == "boss":
            self.audio.play_music(f"map{self.map_index + 1}")

    def update_waves(self, dt):
        alive = [e for e in self.enemies if not e.dead]
        cap = min(10, 5 + self.wave // 2 + self.map_index // 2 + (2 if self.coop else 0))
        self.spawn_t -= dt
        if self.queue and len(alive) < cap and self.spawn_t <= 0:
            kind = self.queue.pop(0)
            e = self.spawn_enemy(kind, self.survival_diff())
            if kind == "boss":
                self.boss = e
            self.spawn_t = 0.9
        if not self.queue and not alive and self.phase == "play":
            self.wave_cleared()

    def wave_cleared(self):
        for p in self.players:
            p.score += self.wave * 100
        if self.wave >= SURVIVAL_WAVES:
            self.finish(True)
            return
        self.sfx("win", vol=0.6)
        self.phase = "upgrade"
        alive_any = any(not p.eliminated for p in self.players)
        for p in self.players:
            if p.eliminated and alive_any:        # un compañero vivo revive al caído con 1 vida
                p.eliminated, p.lives = False, 1
        self.upgrade_list = [p for p in self.players if not p.eliminated]
        self.upgrade_i = 0
        self.upgrade_choices = [random.sample(list(UPGRADES), 3) for _ in self.upgrade_list]
        for p in self.players:
            p.protect = 99
            if not p.dead:
                p.heal(p.max_hp * 0.5)
            for w in p.weapons:
                if w:
                    w.add_ammo(0.4)

    def upgrade_current(self):
        if self.phase != "upgrade" or self.upgrade_i >= len(self.upgrade_list):
            return None
        return self.upgrade_list[self.upgrade_i], self.upgrade_choices[self.upgrade_i]

    def pick_upgrade(self, idx):
        cur = self.upgrade_current()
        if not cur:
            return
        p, choices = cur
        key = choices[idx]
        if key == "hp":
            p.max_hp += 25
            p.hp = p.max_hp
        elif key == "fuel":
            p.max_fuel += 30
            p.fuel = p.max_fuel
        elif key == "mag":
            p.mag_mul += 0.25
        elif key == "reload":
            p.reload_mul *= 0.8
        elif key == "gren":
            p.max_grenades += 1
            p.grenades = p.max_grenades
        elif key == "dmg":
            p.dmg_mul += 0.15
        p.upgrades.append(key)
        self.sfx("powerup")
        self.upgrade_i += 1
        if self.upgrade_i >= len(self.upgrade_list):
            for q in self.players:
                q.protect = 2.0
                if q.dead and not q.eliminated:
                    q.respawn_t = 0
            self.start_wave(self.wave + 1)

    # ------------------------------------------------------------ combate a muerte
    def check_dm(self):
        if self.over:
            return
        if self.two_players:
            for p in self.players:
                if p.kills >= DM_KILLS:
                    self.finish(None, winner=p)
                    return
        else:
            p = self.players[0]
            if p.kills >= DM_KILLS:
                self.finish(True)
                return
            for e in self.enemies:
                if e.kills >= DM_KILLS:
                    self.finish(False)
                    return

    def dm_time_up(self):
        if self.two_players:
            a, b = self.players
            w = a if a.kills > b.kills else b if b.kills > a.kills else None
            self.finish(None, winner=w)
        else:
            p = self.players[0]
            best = max((e.kills for e in self.enemies), default=0)
            self.finish(p.kills > best)

    # ------------------------------------------------------------ fin de partida
    def finish(self, victory, winner=None):
        if self.over:
            return
        self.over, self.victory, self.winner = True, bool(victory), winner
        self.over_t = 0.0
        self.slow_t = max(self.slow_t, 1.2)
        self.duration = self.t
        if self.mode == MODE_DM and self.two_players:
            self.victory = winner is not None
        self.sfx("win" if self.victory else "lose")
        self.audio.stop_music()
        rows = []
        for p in self.players:
            if self.mode == MODE_SURVIVAL:
                res = "victoria" if victory else "derrota"
            elif self.mode == MODE_DM and self.two_players:
                res = "victoria" if winner is p else "derrota" if winner is not None else "empate"
            else:
                res = ("victoria" if victory else "derrota") if self.mode == MODE_DM else "práctica"
            xp = 20 + p.kills * (10 if self.mode == MODE_SURVIVAL else 8 if self.mode == MODE_DM else 2)
            if self.mode == MODE_SURVIVAL:
                xp += self.wave * 12 + (250 if victory else 0)
            elif self.mode == MODE_DM and res == "victoria":
                xp += 120
            if self.mode == MODE_PRACTICE:
                xp = 10 + p.kills * 2
            acc = (p.hits / p.shots * 100) if p.shots else 0
            rows.append(dict(name=p.name, kills=p.kills, deaths=p.deaths, score=int(p.score + p.kills * 10), shots=p.shots,
                             hits=p.hits, acc=acc, result=res, xp=int(xp), idx=p.idx))
        self.result = dict(mode=self.mode, map=self.map_index, victory=self.victory, winner=winner.name if winner else None,
                           duration=self.duration, wave=self.wave, players=rows)

    # ------------------------------------------------------------ bucle
    def update(self, dt_real):
        self.hurt_flash = max(self.hurt_flash - dt_real, 0)
        if self.phase == "countdown":
            prev = int(self.phase_t)
            self.phase_t -= dt_real
            if int(self.phase_t) != prev and self.phase_t > 0:
                self.sfx("beep", vol=0.7)
            if self.phase_t <= 0:
                self.sfx("go")
                if self.mode == MODE_SURVIVAL:
                    self.start_wave(1)
                else:
                    self.phase = "play"
                    self.banner = [("COMBATE A MUERTE" if self.mode == MODE_DM else "PRÁCTICA"),
                                   ("Primero a 20 bajas" if self.mode == MODE_DM else "Entrena sin presión"), 2.4, 2.4]
            self.camera.update(dt_real, [p.center for p in self.players])
            self.fx.update(dt_real)
            return
        dt = dt_real
        if self.slow_t > 0:
            self.slow_t -= dt_real
            dt *= 0.3
        if self.hitstop > 0:
            self.hitstop -= dt_real
            dt *= 0.06
        if self.phase == "upgrade":
            self.fx.update(dt)
            self.camera.update(dt, [p.center for p in self.players if not p.dead] or [self.camera.center])
            return
        self.t += dt
        for p in self.players:
            p.update(dt)
        for e in self.enemies:
            e.update(dt)
        for b in self.bullets:
            b.update(dt)
        for g in self.grenades:
            g.update(dt)
        for it in self.items:
            it.update(dt)
        for b in self.barrels:
            b.update(dt)
        self.bullets = [b for b in self.bullets if not b.dead]
        self.grenades = [g for g in self.grenades if not g.dead]
        self.items = [i for i in self.items if not i.dead]
        self.barrels = [b for b in self.barrels if not b.dead]
        for pe in self.pending[:]:
            pe[0] -= dt
            if pe[0] <= 0:
                self.pending.remove(pe)
                self.explode(pe[1], pe[2], pe[3], pe[4])
        if not self.over:
            self.mode_logic(dt)
        self.update_extras(dt)
        pts = [p.center for p in self.players if not p.dead]
        if not pts:
            pts = [Vector2(p.pos) - Vector2(0, 30) for p in self.players]
        bias = None
        if len(self.players) == 1 and not self.players[0].dead:
            p = self.players[0]
            bias = (p.cross - p.center) * 0.22
            if bias.length() > 140:
                bias.scale_to_length(140)
        self.camera.update(dt, pts, bias)
        self.fx.update(dt)
        jets = sum(1 for c in self.characters if c.jetting and not c.dead and (c.is_player or
                   c.center.distance_to(self.camera.center) < 900))
        self.audio.set_jet(min(1.0, jets * 0.5))
        if self.over:
            self.over_t += dt_real
            if self.over_t > 2.2:
                self.finished = True

    def update_extras(self, dt):
        # bots: limpiar cadáveres (supervivencia) o reaparecer (combate a muerte / práctica)
        for e in self.enemies[:]:
            if not e.dead:
                continue
            if self.mode == MODE_SURVIVAL:
                if e.dead_t > 0.2:
                    self.enemies.remove(e)
            elif e.dead_t > 3.0:
                self.respawn_bot(e)
        # objetos
        self.item_t -= dt
        if self.item_t <= 0 and not self.over:
            self.item_t = 13
            if len(self.items) < 7:
                occupied = [i.pos for i in self.items]
                free = [p for p in self.level.item_spawns if all(Vector2(p).distance_to(o) > 40 for o in occupied)]
                if free:
                    self.spawn_random_item(random.choice(free))
        # banners
        for a in self.announcements:
            a[3] -= dt
        self.announcements = [a for a in self.announcements if a[3] > 0]
        if self.banner:
            self.banner[3] -= dt
            if self.banner[3] <= 0:
                self.banner = None
        for p in self.players:
            if hasattr(p, "hurt_t"):
                p.hurt_t = max(0.0, p.hurt_t - dt)

    def respawn_bot(self, e):
        e.dead = False
        e.hp = e.max_hp
        e.pos = Vector2(self.pick_spawn(e))
        e.vel = Vector2()
        e.protect = 2.0
        e.fled = False
        e.state = "patrol"
        e.fuel = e.max_fuel
        for w in e.weapons:
            if w:
                w.ammo, w.reserve = w.mag_cap(), 9999
        e.sync_rect()
        e.fx_spawn()

    def mode_logic(self, dt):
        if self.mode == MODE_SURVIVAL:
            self.update_waves(dt)
            if all(p.eliminated and p.dead for p in self.players):
                self.finish(False)
        elif self.mode == MODE_DM:
            self.dm_time -= dt
            if self.dm_time <= 0:
                self.dm_time = 0
                self.dm_time_up()
        # reaparición de bots en modos sin oleadas ya se maneja en update_extras

    # ------------------------------------------------------------ dibujo
    def draw(self, screen):
        cam = self.camera
        vw, vh = cam.view_size()
        surf = screen if (vw, vh) == (SCREEN_W, SCREEN_H) else pygame.Surface((vw, vh))
        off = cam.origin
        self.level.bg.draw(surf, off, self.t)
        self.level.draw(surf, off, self.t)
        for it in self.items:
            it.draw(surf, off)
        for b in self.barrels:
            b.draw(surf, off)
        for e in self.enemies:
            e.draw(surf, off)
        for p in self.players:
            p.draw(surf, off)
        for g in self.grenades:
            g.draw(surf, off)
        for b in self.bullets:
            b.draw(surf, off)
        self.fx.draw(surf, off)
        for p in self.players:
            if p.dead or self.phase == "upgrade":
                continue
            cx, cy = p.cross.x - off[0], p.cross.y - off[1]
            ch = self.atlas.get("crosshair")
            surf.blit(ch, ch.get_rect(center=(cx, cy)))
            if p.hitmarker > 0:
                col = (255, 60, 50) if p.hitmarker_kill else (255, 255, 255)
                r = 12 + int(p.hitmarker * 30)
                for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                    pygame.draw.line(surf, col, (cx + dx * 6, cy + dy * 6), (cx + dx * r, cy + dy * r), 2)
            else:
                p.hitmarker_kill = False
        self.fx.draw_texts(surf, off)
        if surf is not screen:
            pygame.transform.scale(surf, screen.get_size(), screen)
