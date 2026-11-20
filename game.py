"""Máquina de estados del juego + bucle principal a 60 FPS.

Estados: menu, setup, match, results, options
(dentro de 'match': cuenta regresiva, juego, pausa, mejoras entre oleadas, fin).
"""
import json
import math
import os
import sys

import pygame

import mapgen
from audio import Audio
from database import Database
from input_handler import InputManager
from match import Match
from settings import (C_BLUE, C_DARK, C_GREEN, C_ORANGE, C_PANEL, C_RED, C_SLATE, C_WHITE, C_YELLOW, DIFFICULTIES,
                      FPS, MAP_INFO, MODE_STORY, MODE_NAMES, MODES, STORY_DURATIONS, OPTIONS_FILE,
                      PAD_BTN_START, SCREEN_H, SCREEN_W, TITLE, xp_to_next)
from sprites import Atlas
from ui import (MItem, Menu, MenuBackground, bar, draw_hud, draw_text, draw_title, draw_upgrade, fmt_time, panel,
                upgrade_rects)
from weapon import WEAPON_ORDER, WEAPONS

DEFAULT_OPTS = dict(music=0.5, sfx=0.8, shake=True, fullscreen=False, name1="JUGADOR 1")


def load_options():
    o = dict(DEFAULT_OPTS)
    try:
        with open(OPTIONS_FILE, encoding="utf-8") as f:
            o.update(json.load(f))
    except Exception:
        pass
    return o


def save_options(o):
    try:
        with open(OPTIONS_FILE, "w", encoding="utf-8") as f:
            json.dump(o, f, indent=1)
    except OSError:
        pass


class Game:
    def __init__(self, headless=False):
        pygame.init()
        pygame.joystick.init()
        self.opts = load_options()
        flags = pygame.SCALED | (pygame.FULLSCREEN if self.opts["fullscreen"] else 0)
        self.screen = pygame.display.set_mode((SCREEN_W, SCREEN_H), flags)
        pygame.display.set_caption(TITLE)
        self.clock = pygame.time.Clock()
        self.loading("Preparando sprites y mapas...")
        from tools.make_placeholder_atlas import generate
        from settings import ATLAS_JSON, ATLAS_PNG
        if not (os.path.exists(ATLAS_PNG) and os.path.exists(ATLAS_JSON)):
            generate()
        mapgen.ensure_maps()
        self.atlas = Atlas()
        self.loading("Sintetizando sonidos...")
        self.audio = Audio(self.opts["music"], self.opts["sfx"])
        self.db = Database()
        self.inputs = InputManager()
        self.bg = MenuBackground(self.atlas)
        self.cfg = dict(mode=0, players=1, map=0, diff=1, w1=1, duration=5)
        self.running = True
        self.state = "menu"
        self.match = None
        self.menu = None
        self.paused = False
        self.pause_menu = None
        self.up_sel = 0
        self.t = 0.0
        self.msg = ("", 0.0)
        self.keys_down = set()
        self.results = None
        self.last_setup = None
        self.go("menu")

    # ------------------------------------------------------------ utilidades
    def loading(self, text):
        self.screen.fill((20, 28, 40))
        draw_text(self.screen, "GRAND-MILITIA", 70, C_ORANGE, (SCREEN_W // 2, SCREEN_H // 2 - 40), "center")
        draw_text(self.screen, text, 26, C_WHITE, (SCREEN_W // 2, SCREEN_H // 2 + 30), "center")
        pygame.display.flip()
        pygame.event.pump()

    def flash(self, text):
        self.msg = (text, 2.5)

    def names(self):
        return [self.opts["name1"].strip() or "JUGADOR 1"]

    def level_of(self, name):
        return self.db.get_player(name)["level"]

    def weapons_for(self, name):
        lvl = self.level_of(name)
        keys = [k for k in WEAPON_ORDER if WEAPONS[k].unlock <= lvl]
        for k in keys:
            self.db.unlock(name, "weapon", k)
        return keys

    def maps_unlocked(self):
        return {0}

    def go(self, state):
        self.state = state
        self.paused = False
        pygame.mouse.set_visible(True)
        if state == "menu":
            self.audio.play_music()
            self.build_main()
        elif state == "setup":
            self.build_setup()
        elif state == "options":
            self.build_options()
        elif state == "results":
            self.build_results_menu()

    # ------------------------------------------------------------ menús
    def build_main(self):
        c = self.cfg
        items = [
            MItem("JUGAR", action=lambda: self.go("setup")),
            MItem("OPCIONES", action=lambda: self.go("options")),
            MItem("SALIR", action=lambda: setattr(self, "running", False)),
        ]
        self.menu = Menu(items, center=(SCREEN_W // 2, 460), width=460, audio=self.audio)

    def build_setup(self, sel=0):
        c = self.cfg
        n1 = self.names()[0]
        self.wl1 = self.weapons_for(n1)
        c["w1"] = min(c["w1"], len(self.wl1) - 1)

        items = [
            MItem("Modo", "select", options=MODE_NAMES, index=0),
            MItem("Duración", "select", options=[f"{m} minutos" for m in STORY_DURATIONS],
                  index=STORY_DURATIONS.index(c["duration"]), on_change=lambda i: c.update(duration=STORY_DURATIONS[i])),
            MItem("Mapa", "select", options=[MAP_INFO[0][0]], index=0),
            MItem("Dificultad", "select", options=DIFFICULTIES, index=c["diff"], on_change=lambda i: c.update(diff=i)),
        ]
        items.append(MItem("Arma J1", "select", options=[WEAPONS[k].name for k in self.wl1], index=c["w1"],
                           on_change=lambda i: c.update(w1=i)))
        items.append(MItem("¡COMENZAR!", action=self.start_setup))
        items.append(MItem("Volver", action=lambda: self.go("menu")))
        self.menu = Menu(items, title="NUEVA PARTIDA", center=(SCREEN_W // 2, 420), width=560, item_h=46, gap=9,
                         audio=self.audio, on_back=lambda: self.go("menu"), sel=sel)

    def build_options(self):
        o = self.opts

        def setv(k):
            return lambda v: self._set_opt(k, v)

        items = [
            MItem("Música", "slider", value=o["music"], on_change=setv("music")),
            MItem("Efectos", "slider", value=o["sfx"], on_change=setv("sfx")),
            MItem("Sacudida de cámara", "toggle", options=["No", "Sí"], index=int(o["shake"]), on_change=lambda i: self._set_opt("shake", bool(i))),
            MItem("Pantalla completa", "toggle", options=["No", "Sí"], index=int(o["fullscreen"]), on_change=lambda i: self._set_opt("fullscreen", bool(i))),
            MItem("Nombre J1", "text", text=o["name1"], on_change=setv("name1"), maxlen=12),
            MItem("Volver", action=self.leave_options),
        ]
        self.menu = Menu(items, title="OPCIONES", center=(SCREEN_W // 2, 410), width=560, item_h=46, gap=9,
                         audio=self.audio, on_back=self.leave_options)

    def _set_opt(self, k, v):
        self.opts[k] = v
        if k == "music":
            self.audio.music_vol = v
        elif k == "sfx":
            self.audio.sfx_vol = v
        elif k == "fullscreen":
            pygame.display.toggle_fullscreen()

    def leave_options(self):
        save_options(self.opts)
        self.go("menu")

    def build_results_menu(self):
        items = [MItem("REVANCHA", action=self.start_setup), MItem("MENÚ PRINCIPAL", action=lambda: self.go("menu"))]
        self.menu = Menu(items, center=(SCREEN_W // 2, 640), width=360, item_h=46, gap=10, audio=self.audio)

    # ------------------------------------------------------------ configurar / unirse
    def start_setup(self):
        c = self.cfg
        c["players"] = 1
        c["map"] = 0
        self.begin_match()

    def begin_match(self):
        c = self.cfg
        n = self.names()
        spec = "kbm"
        pcfgs = [dict(name=n[0], device=self.inputs.make(spec),
                      weapon=self.wl1[min(c["w1"], len(self.wl1) - 1)], spec=spec)]
        unlocked = sorted(set(self.wl1), key=WEAPON_ORDER.index)
        self.match = Match(self, MODE_STORY, c["map"], pcfgs, c["diff"], unlocked,
                           duration_minutes=c["duration"])
        self.state = "match"
        self.paused = False
        self.up_sel = 0
        self.last_setup = dict(c)

    # ------------------------------------------------------------ fin de partida / BD
    def finish_match(self):
        m = self.match
        r = m.result
        rows = []
        for pr in r["players"]:
            old_level, new_level, total = self.db.add_xp(pr["name"], pr["xp"])
            new_weapons = []
            if new_level > old_level:
                for k in WEAPON_ORDER:
                    if old_level < WEAPONS[k].unlock <= new_level:
                        new_weapons.append(WEAPONS[k].name)
                self.weapons_for(pr["name"])
            new_map = None
            lvl, cur, need = self.db.progress(total)
            rows.append(dict(pr, old_level=old_level, new_level=new_level, new_weapons=new_weapons, new_map=new_map,
                             lvl=lvl, xp_cur=cur, xp_need=need))
        self.db.record_match(r["mode"], r["map"], r["duration"], r["victory"], r["players"])
        self.results = dict(r, rows=rows)
        self.match = None
        self.audio.set_jet(0)
        self.audio.play_music()
        self.go("results")

    # ------------------------------------------------------------ eventos
    def handle(self, e):
        if e.type == pygame.QUIT:
            self.running = False
            return
        if e.type == pygame.JOYDEVICEADDED:
            self.inputs.add_device(e.device_index)
        if e.type == pygame.KEYDOWN and e.key == pygame.K_F11:
            self._set_opt("fullscreen", not self.opts["fullscreen"])
            return
        getattr(self, f"ev_{self.state}")(e)

    def ev_menu(self, e):
        self.menu.handle(e)

    ev_setup = ev_options = ev_menu

    def ev_results(self, e):
        self.menu.handle(e)

    def ev_match(self, e):
        m = self.match
        if m is None:
            return
        pause_key = (e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE) or \
                    (e.type == pygame.JOYBUTTONDOWN and e.button == PAD_BTN_START)
        if m.phase == "upgrade":
            self.ev_upgrade(e)
            return
        if self.paused:
            if pause_key:
                self.set_pause(False)
            else:
                self.pause_menu.handle(e)
            return
        if pause_key and not m.over and m.phase != "countdown":
            self.set_pause(True)

    def set_pause(self, on):
        self.paused = on
        self.audio.duck = 0.35 if on else 1.0
        self.audio.set_jet(0)
        if on:
            self.pause_menu = Menu([
                MItem("CONTINUAR", action=lambda: self.set_pause(False)),
                MItem("REINICIAR", action=self.restart_match),
                MItem("SALIR AL MENÚ", action=self.quit_match),
            ], title="PAUSA", center=(SCREEN_W // 2, 400), width=380, audio=self.audio, on_back=lambda: self.set_pause(False))

    def restart_match(self):
        self.set_pause(False)
        self.audio.set_jet(0)
        pc = self.match.players[0]
        pcfgs = [dict(name=pc.name, device=self.inputs.make("kbm"), weapon=pc.loadout)]
        old = self.match
        self.match = Match(self, old.mode, old.map_index, pcfgs, old.diff_idx, old.unlocked,
                           duration_minutes=old.duration_minutes)

    def quit_match(self):
        self.set_pause(False)
        self.match = None
        self.audio.set_jet(0)
        self.go("menu")

    def ev_upgrade(self, e):
        m = self.match
        cur = m.upgrade_current()
        if not cur:
            return
        n = len(cur[1])
        rects = upgrade_rects(n)
        if e.type == pygame.MOUSEMOTION:
            for i, r in enumerate(rects):
                if r.collidepoint(e.pos):
                    self.up_sel = i
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            for i, r in enumerate(rects):
                if r.collidepoint(e.pos):
                    m.pick_upgrade(i)
                    self.up_sel = 0
        elif e.type == pygame.KEYDOWN:
            if e.key in (pygame.K_LEFT, pygame.K_a):
                self.up_sel = (self.up_sel - 1) % n
                self.audio.play("ui_move")
            elif e.key in (pygame.K_RIGHT, pygame.K_d):
                self.up_sel = (self.up_sel + 1) % n
                self.audio.play("ui_move")
            elif e.key in (pygame.K_RETURN, pygame.K_SPACE):
                m.pick_upgrade(self.up_sel)
                self.up_sel = 0
            elif e.key in (pygame.K_1, pygame.K_2, pygame.K_3) and e.key - pygame.K_1 < n:
                m.pick_upgrade(e.key - pygame.K_1)
                self.up_sel = 0
        elif e.type == pygame.JOYHATMOTION and e.value[0]:
            self.up_sel = (self.up_sel + e.value[0]) % n
        elif e.type == pygame.JOYBUTTONDOWN and e.button == 0:
            m.pick_upgrade(self.up_sel)
            self.up_sel = 0

    # ------------------------------------------------------------ actualización
    def update(self, dt):
        self.t += dt
        mt, txt = self.msg[1], self.msg[0]
        self.msg = (txt, max(0.0, mt - dt))
        st = self.state
        if st == "match" and self.match:
            m = self.match
            show_cursor = self.paused or m.phase == "upgrade" or any(not p.device.uses_mouse for p in m.players) and False
            has_mouse = any(getattr(p.device, "uses_mouse", False) for p in m.players)
            pygame.mouse.set_visible(self.paused or m.phase == "upgrade" or not has_mouse)
            if not self.paused:
                m.update(dt)
                if m.finished:
                    self.finish_match()

    # ------------------------------------------------------------ dibujo
    def draw(self, dt):
        s = self.screen
        st = self.state
        if st in ("menu", "setup", "options", "results"):
            self.bg.draw(s, dt)
            panel(s, (0, 0, SCREEN_W, SCREEN_H), (6, 10, 18), 30 if st == "menu" else 140, 0)
        getattr(self, f"dr_{st}")(s, dt)
        text, t = self.msg
        if t > 0 and st != "match":
            panel(s, (SCREEN_W // 2 - 380, 640, 760, 44), (150, 40, 30), 230, 10)
            draw_text(s, text, 20, C_WHITE, (SCREEN_W // 2, 662), "center")

    def dr_menu(self, s, dt):
        draw_title(s, self.t)
        self.menu.draw(s, dt)

    def dr_setup(self, s, dt):
        self.menu.draw(s, dt)
        c = self.cfg
        draw_text(s, "Supera 10 oleadas antes de que acabe el tiempo elegido.", 19, C_WHITE,
                  (SCREEN_W // 2, 600), "center")
        name = self.names()[0]
        draw_text(s, f"{name}: nivel {self.level_of(name)}", 17, (190, 205, 220),
                  (SCREEN_W // 2, 40), "center")

    def dr_options(self, s, dt):
        self.menu.draw(s, dt)

    def dr_match(self, s, dt):
        m = self.match
        if m is None:
            s.fill((0, 0, 0))
            return
        m.draw(s)
        draw_hud(s, m)
        if m.phase == "upgrade":
            draw_upgrade(s, m, self.up_sel, self.t)
        if m.over:
            k = min(1.0, m.over_t / 1.2)
            txt = "¡VICTORIA!" if m.victory else "DERROTA"
            draw_text(s, txt, int(110 * k), C_YELLOW if m.victory else C_RED, (SCREEN_W // 2, SCREEN_H // 2 - 40), "center")
        if self.paused:
            panel(s, (0, 0, SCREEN_W, SCREEN_H), (4, 8, 14), 160, 0)
            self.pause_menu.draw(s, dt)
            draw_text(s, "Controles: ver README", 16, (190, 205, 220), (SCREEN_W // 2, SCREEN_H - 24), "center", outline=None)

    def dr_results(self, s, dt):
        r = self.results
        title, col = ("¡VICTORIA!", C_YELLOW) if r["victory"] else ("DERROTA", C_RED)
        draw_text(s, title, 76, col, (SCREEN_W // 2, 80), "center")
        sub = f"Historia · {MAP_INFO[r['map']][0]} · {fmt_time(r['duration'])} · Oleada {r['wave']}"
        draw_text(s, sub, 22, C_WHITE, (SCREEN_W // 2, 140), "center")
        n = len(r["rows"])
        w = 540
        for i, row in enumerate(r["rows"]):
            x = SCREEN_W // 2 - (n * w + (n - 1) * 30) // 2 + i * (w + 30)
            rc = pygame.Rect(x, 180, w, 400)
            panel(s, rc, C_PANEL, 230, 16, (80, 100, 120))
            pc = (110, 190, 255) if row["idx"] == 0 else (255, 130, 110)
            draw_text(s, row["name"], 32, pc, (rc.centerx, rc.y + 34), "center")
            lines = [("Bajas", row["kills"]), ("Muertes", row["deaths"]), ("Puntaje", row["score"]),
                     ("Precisión", f"{row['acc']:.0f}%")]
            for k, (a, b) in enumerate(lines):
                draw_text(s, a, 22, (190, 205, 220), (rc.x + 40, rc.y + 80 + k * 34))
                draw_text(s, str(b), 24, C_WHITE, (rc.right - 40, rc.y + 80 + k * 34), "topright")
            draw_text(s, f"+{row['xp']} XP", 34, C_ORANGE, (rc.centerx, rc.y + 240), "center")
            bar(s, (rc.x + 40, rc.y + 270, w - 80, 16), row["xp_cur"] / row["xp_need"], C_ORANGE)
            draw_text(s, f"Nivel {row['lvl']}   ({row['xp_cur']}/{row['xp_need']})", 18, C_WHITE, (rc.centerx, rc.y + 300), "center")
            yy = rc.y + 330
            if row["new_level"] > row["old_level"]:
                draw_text(s, f"¡SUBISTE AL NIVEL {row['new_level']}!", 24, C_YELLOW, (rc.centerx, yy), "center")
                yy += 28
            for wname in row["new_weapons"]:
                draw_text(s, f"Arma desbloqueada: {wname}", 20, C_GREEN, (rc.centerx, yy), "center")
                yy += 26
            if row["new_map"]:
                draw_text(s, f"Mapa desbloqueado: {row['new_map']}", 20, C_GREEN, (rc.centerx, yy), "center")
        self.menu.draw(s, dt)

    # ------------------------------------------------------------ bucle
    def run(self):
        while self.running:
            dt = min(self.clock.tick(FPS) / 1000.0, 1 / 30)
            for e in pygame.event.get():
                self.handle(e)
            self.audio.update()
            self.update(dt)
            self.draw(dt)
            pygame.display.flip()
        save_options(self.opts)
        self.db.close()
        pygame.quit()
