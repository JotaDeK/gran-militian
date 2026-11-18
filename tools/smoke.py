"""Prueba de humo sin ventana: simula partidas completas con entradas falsas."""
import os, sys, random, math
os.environ["SDL_VIDEODRIVER"] = "dummy"; os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pygame
from game import Game
from input_handler import InputState
from match import Match
from settings import *


class Bot:
    uses_mouse = False
    def __init__(self): self.t = 0; self.a = 0.0
    def poll(self, dt):
        self.t += dt
        s = InputState()
        s.move = math.sin(self.t * 0.7)
        s.jet = (int(self.t * 2) % 3 == 0); s.jet_pressed = s.jet and int(self.t * 60) % 40 == 0
        self.a = math.sin(self.t) * 0.8 + (0 if s.move >= 0 else math.pi)
        s.aim_angle = self.a
        s.fire = True; s.fire_pressed = int(self.t * 60) % 6 == 0
        s.grenade = int(self.t * 60) % 120 == 0
        s.reload = int(self.t * 60) % 300 == 0
        s.melee = int(self.t * 60) % 200 == 0
        s.swap = int(self.t*60) % 250 == 0
        return s


def run(g, mode, map_idx, players, seconds, diff=1):
    pc = [dict(name=f"T{i}", device=Bot(), weapon=random.choice(["pistol","uzi","ak47","shotgun","sniper","bazooka","flamethrower","minigun"])) for i in range(players)]
    m = Match(g, mode, map_idx, pc, diff, list(WEAPONS_ALL))
    g.match = m; g.state = "match"
    dt = 1 / 60
    for f in range(int(seconds * 60)):
        m.update(dt)
        if m.phase == "upgrade":
            m.pick_upgrade(0)
        if f % 3 == 0:
            m.draw(g.screen)
            from ui import draw_hud
            draw_hud(g.screen, m)
        if m.finished: break
    print(f"OK mode={mode} map={map_idx} players={players} t={m.t:.1f}s wave={m.wave} enemies={len(m.enemies)} over={m.over}")
    return m

from weapon import WEAPON_ORDER as WEAPONS_ALL

if __name__ == "__main__":
    g = Game()
    for mode in (MODE_SURVIVAL, MODE_DM, MODE_PRACTICE):
        for mp in range(5):
            run(g, mode, mp, 1 + (mp % 2), 12)
    m = run(g, MODE_SURVIVAL, 4, 2, 60)
    # forzar jefe
    m = Match(g, MODE_SURVIVAL, 4, [dict(name="B", device=Bot(), weapon="ak47")], 1, list(WEAPONS_ALL))
    m.phase = "play"; m.start_wave(10)
    for f in range(900):
        m.update(1/60)
        m.draw(g.screen)
    print("boss ok", [e.kind for e in m.enemies])
    # menus
    for st in ("menu", "setup", "options", "records"):
        g.go(st); g.draw(1/60)
    g.results = None
    print("SMOKE PASS")
