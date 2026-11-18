"""Máquina de estados del juego + bucle principal a 60 FPS.

Estados: menu, setup, join, match, results, records, options, keytest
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
                      FPS, MAP_INFO, MODE_DM, MODE_NAMES, MODE_PRACTICE, MODE_SURVIVAL, MODES, OPTIONS_FILE,
                      PAD_BTN_START, SCREEN_H, SCREEN_W, TITLE, xp_to_next)
from sprites import Atlas
from ui import (MItem, Menu, MenuBackground, bar, draw_hud, draw_text, draw_title, draw_upgrade, fmt_time, panel,
                upgrade_rects)
from weapon import WEAPON_ORDER, WEAPONS

DEFAULT_OPTS = dict(music=0.5, sfx=0.8, shake=True, fullscreen=False, name1="JUGADOR 1", name2="JUGADOR 2")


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
        self.cfg = dict(mode=0, players=1, map=0, diff=1, w1=1, w2=1)
        self.running = True
        self.state = "menu"
        self.match = None
        self.menu = None
        self.paused = False
        self.pause_menu = None
        self.up_sel = 0
        self.t = 0.0
        self.msg = ("", 0.0)
        self.join = None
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
        return [self.opts["name1"].strip() or "JUGADOR 1", self.opts["name2"].strip() or "JUGADOR 2"]

    def level_of(self, name):
        return self.db.get_player(name)["level"]

    def weapons_for(self, name):
        lvl = self.level_of(name)
        keys = [k for k in WEAPON_ORDER if WEAPONS[k].unlock <= lvl]
        for k in keys:
            self.db.unlock(name, "weapon", k)
        return keys

    def maps_unlocked(self):
        out = set()
        for n in self.names()[:self.cfg["players"]]:
            out |= {int(x) for x in self.db.unlocked(n, "map")}
        return out | {0}

    def go(self, state):
        self.state = state
        self.paused = False
        pygame.mouse.set_visible(True)
        if state == "menu":
            self.audio.play_music("menu")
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
            MItem("JUGADORES", "select", options=["1", "2"], index=c["players"] - 1,
                  on_change=lambda i: c.update(players=i + 1)),
            MItem("RÉCORDS (BD)", action=lambda: self.go("records")),
            MItem("OPCIONES", action=lambda: self.go("options")),
            MItem("SALIR", action=lambda: setattr(self, "running", False)),
        ]
        self.menu = Menu(items, center=(SCREEN_W // 2, 460), width=460, audio=self.audio)

    def build_setup(self, sel=0):
        c = self.cfg
        n1, n2 = self.names()
        self.wl1, self.wl2 = self.weapons_for(n1), self.weapons_for(n2)
        c["w1"] = min(c["w1"], len(self.wl1) - 1)
        c["w2"] = min(c["w2"], len(self.wl2) - 1)
        unl = self.maps_unlocked()
        mapopts = [(m[0] if i in unl else f"{m[0]} (bloqueado)") for i, m in enumerate(MAP_INFO)]

        def rebuild(key):
            def f(i):
                c[key] = i
                self.build_setup(self.menu.sel)
            return f

        items = [
            MItem("Modo", "select", options=MODE_NAMES, index=c["mode"], on_change=rebuild("mode")),
            MItem("Jugadores", "select", options=["1", "2"], index=c["players"] - 1,
                  on_change=lambda i: (c.update(players=i + 1), self.build_setup(self.menu.sel))),
            MItem("Mapa", "select", options=mapopts, index=c["map"], on_change=lambda i: c.update(map=i)),
        ]
        if MODES[c["mode"]] == MODE_DM and c["players"] == 1:
            items.append(MItem("Dificultad bots", "select", options=DIFFICULTIES, index=c["diff"], on_change=lambda i: c.update(diff=i)))
        items.append(MItem("Arma J1", "select", options=[WEAPONS[k].name for k in self.wl1], index=c["w1"],
                           on_change=lambda i: c.update(w1=i)))
        if c["players"] == 2:
            items.append(MItem("Arma J2", "select", options=[WEAPONS[k].name for k in self.wl2], index=c["w2"],
                               on_change=lambda i: c.update(w2=i)))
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
            MItem("Nombre J2", "text", text=o["name2"], on_change=setv("name2"), maxlen=12),
            MItem("Prueba de teclado", action=lambda: self.go_keytest()),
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

    def go_keytest(self):
        self.state = "keytest"
        self.keys_down = set()

    def build_results_menu(self):
        items = [MItem("REVANCHA", action=self.start_setup), MItem("MENÚ PRINCIPAL", action=lambda: self.go("menu"))]
        self.menu = Menu(items, center=(SCREEN_W // 2, 640), width=360, item_h=46, gap=10, audio=self.audio)

    # ------------------------------------------------------------ configurar / unirse
    def start_setup(self):
        c = self.cfg
        if c["map"] not in self.maps_unlocked():
            self.flash("Mapa bloqueado: vence al jefe del mapa anterior (Supervivencia)")
            self.audio.play("empty")
            if self.state != "setup":
                self.go("setup")
            return
        self.state = "join"
        self.join = dict(slots=[None] * c["players"], t=0.0, go_t=None)
        pygame.mouse.set_visible(True)

    def claim(self, dev):
        j = self.join
        if j["go_t"] is not None or dev in j["slots"]:
            return
        taken = [s for s in j["slots"] if s]
        if dev in ("kbm", "kbl") and any(s in ("kbm", "kbl") for s in taken):
            return
        if dev in ("kbm", "kbl") and False:
            return
        for i, s in enumerate(j["slots"]):
            if s is None:
                j["slots"][i] = dev
                self.audio.play("powerup", 0.6)
                break
        if all(j["slots"]):
            j["go_t"] = 0.6

    def auto_join(self):
        j = self.join
        pads = list(self.inputs.joys)
        for i in range(len(j["slots"])):
            if j["slots"][i] is None:
                if i == 0 and "kbm" not in j["slots"]:
                    self.claim("kbm")
                elif pads and ("pad", pads[0]) not in j["slots"]:
                    self.claim(("pad", pads[0]))
                else:
                    self.claim("kbr")

    def begin_match(self):
        c = self.cfg
        n = self.names()
        wl = [self.wl1, self.wl2]
        cw = [c["w1"], c["w2"]]
        pcfgs = []
        for i, spec in enumerate(self.join["slots"]):
            pcfgs.append(dict(name=n[i], device=self.inputs.make(spec), weapon=wl[i][min(cw[i], len(wl[i]) - 1)], spec=spec))
        unlocked = sorted(set().union(*[set(wl[i]) for i in range(len(pcfgs))]), key=WEAPON_ORDER.index)
        self.match = Match(self, MODES[c["mode"]], c["map"], pcfgs, c["diff"], unlocked)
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
            if r["mode"] == MODE_SURVIVAL and r["victory"] and r["map"] + 1 < len(MAP_INFO):
                if str(r["map"] + 1) not in self.db.unlocked(pr["name"], "map"):
                    self.db.unlock(pr["name"], "map", r["map"] + 1)
                    new_map = MAP_INFO[r["map"] + 1][0]
            lvl, cur, need = self.db.progress(total)
            rows.append(dict(pr, old_level=old_level, new_level=new_level, new_weapons=new_weapons, new_map=new_map,
                             lvl=lvl, xp_cur=cur, xp_need=need))
        self.db.record_match(r["mode"], r["map"], r["duration"], r["victory"], r["players"])
        self.results = dict(r, rows=rows)
        self.match = None
        self.audio.set_jet(0)
        self.audio.play_music("menu")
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

    def ev_records(self, e):
        if (e.type == pygame.KEYDOWN and e.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_SPACE)) or \
                e.type == pygame.MOUSEBUTTONDOWN or (e.type == pygame.JOYBUTTONDOWN):
            self.go("menu")

    def ev_keytest(self, e):
        if e.type == pygame.KEYDOWN:
            if e.key == pygame.K_ESCAPE:
                self.go("options")
                return
            self.keys_down.add(pygame.key.name(e.key).upper())
        elif e.type == pygame.KEYUP:
            self.keys_down.discard(pygame.key.name(e.key).upper())

    def ev_join(self, e):
        j = self.join
        if e.type == pygame.MOUSEBUTTONDOWN:
            self.claim("kbm")
        elif e.type == pygame.KEYDOWN:
            if e.key == pygame.K_ESCAPE:
                self.go("setup")
            elif e.key == pygame.K_RETURN:
                self.auto_join()
            elif e.key == pygame.K_f:
                self.claim("kbl")
            elif e.key == pygame.K_n:
                self.claim("kbr")
        elif e.type == pygame.JOYBUTTONDOWN:
            self.claim(("pad", e.instance_id))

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
        pcfgs = []
        for i, spec in enumerate(self.join["slots"]):
            pc = self.match.players[i]
            pcfgs.append(dict(name=pc.name, device=self.inputs.make(spec), weapon=pc.loadout))
        old = self.match
        self.match = Match(self, old.mode, old.map_index, pcfgs, old.diff_idx, old.unlocked)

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
        if st == "join":
            j = self.join
            j["t"] += dt
            if j["go_t"] is not None:
                j["go_t"] -= dt
                if j["go_t"] <= 0:
                    self.begin_match()
        elif st == "match" and self.match:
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
        if st in ("menu", "setup", "options", "records", "keytest", "join", "results"):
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
        mode = MODES[c["mode"]]
        info = {MODE_SURVIVAL: "Sobrevive 10 oleadas y vence al jefe. 3 vidas. Elige mejoras entre oleadas.",
                MODE_DM: "Primero a 20 bajas o más bajas en 5 minutos." + (" 2 jugadores: duelo 1 contra 1." if c["players"] == 2 else ""),
                MODE_PRACTICE: "Sin derrota. Todas las armas. Entrena tu puntería."}[mode]
        draw_text(s, info, 19, C_WHITE, (SCREEN_W // 2, 600), "center")
        if c["players"] == 2 and mode != MODE_DM:
            draw_text(s, "Cooperativo: sin daño entre ustedes, enemigos más resistentes", 17, C_YELLOW, (SCREEN_W // 2, 626), "center")
        n = self.names()
        lv = [self.level_of(n[i]) for i in range(c["players"])]
        draw_text(s, "  ·  ".join(f"{n[i]}: nivel {lv[i]}" for i in range(c["players"])), 17, (190, 205, 220), (SCREEN_W // 2, 40), "center")

    def dr_options(self, s, dt):
        self.menu.draw(s, dt)

    def dr_join(self, s, dt):
        j = self.join
        draw_text(s, "¿QUIÉN JUEGA?", 60, C_ORANGE, (SCREEN_W // 2, 110), "center", outline=(40, 20, 4))
        draw_text(s, "Cada jugador pulsa un botón de su dispositivo para unirse   ·   Enter = automático   ·   Esc = volver",
                  18, C_WHITE, (SCREEN_W // 2, 165), "center")
        n = self.names()
        count = len(j["slots"])
        for i in range(count):
            w = 470
            x = SCREEN_W // 2 - (count * w + (count - 1) * 30) // 2 + i * (w + 30)
            r = pygame.Rect(x, 230, w, 300)
            ready = j["slots"][i] is not None
            panel(s, r, C_PANEL, 225, 16, C_GREEN if ready else (80, 100, 120))
            col = (110, 190, 255) if i == 0 else (255, 130, 110)
            draw_text(s, f"JUGADOR {i + 1}", 34, col, (r.centerx, r.y + 40), "center")
            draw_text(s, n[i], 24, C_WHITE, (r.centerx, r.y + 80), "center")
            if ready:
                draw_text(s, "¡LISTO!", 50, C_GREEN, (r.centerx, r.y + 150), "center")
                draw_text(s, InputManager.label(j["slots"][i]), 22, C_WHITE, (r.centerx, r.y + 200), "center")
            else:
                pulse = 0.6 + 0.4 * math.sin(j["t"] * 5)
                draw_text(s, "Pulsa...", 40, tuple(int(c * pulse) for c in C_YELLOW), (r.centerx, r.y + 130), "center")
                lines = ["Clic izquierdo → Teclado + Mouse", "F → Teclado izquierdo (WASD)", "N → Teclado derecho (IJKL)", "Botón A → Mando"]
                for k, ln in enumerate(lines):
                    draw_text(s, ln, 17, (200, 215, 230), (r.centerx, r.y + 185 + k * 24), "center", outline=None)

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
            if m.mode == MODE_DM and m.two_players:
                txt = f"¡GANA {m.winner.name.upper()}!" if m.winner else "EMPATE"
            if m.mode == MODE_PRACTICE:
                txt = "FIN"
            draw_text(s, txt, int(110 * k), C_YELLOW if m.victory else C_RED, (SCREEN_W // 2, SCREEN_H // 2 - 40), "center")
        if self.paused:
            panel(s, (0, 0, SCREEN_W, SCREEN_H), (4, 8, 14), 160, 0)
            self.pause_menu.draw(s, dt)
            draw_text(s, "Controles: ver README", 16, (190, 205, 220), (SCREEN_W // 2, SCREEN_H - 24), "center", outline=None)

    def dr_results(self, s, dt):
        r = self.results
        mode = r["mode"]
        if mode == MODE_PRACTICE:
            title, col = "PRÁCTICA FINALIZADA", C_BLUE
        elif mode == MODE_DM and len(r["rows"]) == 2:
            title, col = (f"¡GANA {r['winner'].upper()}!", C_YELLOW) if r["winner"] else ("EMPATE", C_WHITE)
        else:
            title, col = ("¡VICTORIA!", C_YELLOW) if r["victory"] else ("DERROTA", C_RED)
        draw_text(s, title, 76, col, (SCREEN_W // 2, 80), "center")
        sub = f"{MODE_NAMES[MODES.index(mode)]} · {MAP_INFO[r['map']][0]} · {fmt_time(r['duration'])}"
        if mode == MODE_SURVIVAL:
            sub += f" · Oleada {r['wave']}"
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

    def dr_records(self, s, dt):
        draw_text(s, "RÉCORDS", 64, C_ORANGE, (SCREEN_W // 2, 80), "center", outline=(40, 20, 4))
        rc = pygame.Rect(SCREEN_W // 2 - 520, 140, 1040, 480)
        panel(s, rc, C_PANEL, 225, 16, (80, 100, 120))
        cols = [("#", 30), ("Jugador", 90), ("Puntaje", 330), ("Bajas", 450), ("Muertes", 550), ("Modo", 660), ("Mapa", 820), ("Fecha", 940)]
        for name, dx in cols:
            draw_text(s, name, 19, C_YELLOW, (rc.x + dx, rc.y + 16))
        rows = self.db.top_scores(10)
        if not rows:
            draw_text(s, "Aún no hay partidas guardadas. ¡Juega una!", 24, C_WHITE, rc.center, "center")
        for i, r in enumerate(rows):
            y = rc.y + 56 + i * 41
            if i % 2 == 0:
                pygame.draw.rect(s, (30, 42, 58), (rc.x + 10, y - 4, rc.w - 20, 38), border_radius=6)
            vals = [str(i + 1), r["name"], str(r["score"]), str(r["kills"]), str(r["deaths"]),
                    MODE_NAMES[MODES.index(r["mode"])], MAP_INFO[r["map"]][0], r["date"][:10]]
            for (_, dx), v in zip(cols, vals):
                draw_text(s, v, 19, C_WHITE if i else C_YELLOW, (rc.x + dx, y), outline=None)
        draw_text(s, "Pulsa cualquier tecla o clic para volver", 18, (190, 205, 220), (SCREEN_W // 2, 650), "center")

    def dr_keytest(self, s, dt):
        draw_text(s, "PRUEBA DE TECLADO", 56, C_ORANGE, (SCREEN_W // 2, 100), "center", outline=(40, 20, 4))
        draw_text(s, "Mantén pulsadas varias teclas a la vez (ej. W + D + F). Si una no aparece, tu teclado no la registra.",
                  19, C_WHITE, (SCREEN_W // 2, 160), "center")
        rc = pygame.Rect(SCREEN_W // 2 - 400, 210, 800, 300)
        panel(s, rc, C_PANEL, 225, 16, (80, 100, 120))
        draw_text(s, f"Teclas activas: {len(self.keys_down)}", 26, C_YELLOW, (rc.centerx, rc.y + 30), "center")
        x, y = rc.x + 30, rc.y + 80
        for k in sorted(self.keys_down):
            r = draw_text(s, k, 24, C_DARK, (x, y), outline=None)
            pygame.draw.rect(s, C_ORANGE, r.inflate(16, 10), border_radius=8)
            draw_text(s, k, 24, C_DARK, (x, y), outline=None)
            x += r.w + 28
            if x > rc.right - 120:
                x, y = rc.x + 30, y + 52
        draw_text(s, "Esc = volver", 18, (190, 205, 220), (SCREEN_W // 2, 560), "center", outline=None)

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
