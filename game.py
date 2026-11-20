"""máquina de estados del juego y bucle principal a 60 fps.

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
from network import GameHost, GameClient
from input_handler import InputState
from settings import (C_BLUE, C_DARK, C_GREEN, C_ORANGE, C_PANEL, C_RED, C_SLATE, C_WHITE, C_YELLOW, DIFFICULTIES,
                      FPS, MAP_INFO, MODE_ARENA, MODE_COOP_STORY, MODE_PVP, MODE_STORY, MODE_NAMES, MODES, STORY_DURATIONS, OPTIONS_FILE,
                      PAD_BTN_START, SCREEN_H, SCREEN_W, TITLE, xp_to_next)
from sprites import Atlas
from ui import (MItem, Menu, MenuBackground, bar, draw_hud, draw_text, draw_title, draw_upgrade, fmt_time, panel,
                upgrade_rects)
from weapon import WEAPON_ORDER, WEAPONS

DEFAULT_OPTS = dict(music=0.5, sfx=0.8, shake=True, fullscreen=False,
                    name1="JUGADOR 1", nickname="Jugador")


class RemoteDevice:
    uses_mouse = False

    def __init__(self):
        self.input = {}

    def set_input(self, inp):
        self.input = inp or {}

    def poll(self, dt):
        state = InputState()
        inp = self.input
        state.move = float(inp.get("move", 0.0))
        state.jump = bool(inp.get("jump", False))
        state.jet = bool(inp.get("jet", False))
        state.crouch = bool(inp.get("crouch", False))
        state.aim_angle = float(inp.get("aim_angle", 0.0))
        state.fire = bool(inp.get("fire", False))
        state.grenade = bool(inp.get("grenade", False))
        state.reload = bool(inp.get("reload", False))
        state.swap = bool(inp.get("swap", False))
        state.melee = bool(inp.get("melee", False))
        state.pickup = bool(inp.get("pickup", False))
        return state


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
        from paths import resource_path, user_data_path
        from settings import ATLAS_JSON, ATLAS_PNG
        mapgen.ensure_maps()
        if os.path.exists(ATLAS_PNG) and os.path.exists(ATLAS_JSON):
            atlas_png, atlas_json = ATLAS_PNG, ATLAS_JSON
        else:
            atlas_png = user_data_path("assets/img/atlas.png")
            atlas_json = user_data_path("assets/img/atlas.json")
            if not (os.path.exists(atlas_png) and os.path.exists(atlas_json)):
                generate(atlas_png, atlas_json)
        self.atlas = Atlas(atlas_png, atlas_json)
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
        self.online_host = None
        self.online_client = None
        self.online_nickname = self.opts.get("nickname", "Jugador")
        self.online_address = "127.0.0.1:5555"
        self.online_selected_map = 0
        self.online_mode = MODE_ARENA
        self.online_pvp_minutes = 5
        self.online_modifiers = {
            "infinite_grenades": False,
            "infinite_fuel": False,
            "meteor_rain": False,
            "falling_floor": False,
            "zombies": False,
            "explosive_weapons": False,
            "bazookas": False,
            "health": 100,
        }
        self.go("menu")

    def set_online_mode(self, index):
        self.online_mode = ("arena_online", "pvp", "coop_story")[index]

    def set_online_nickname(self, nickname):
        nickname = str(nickname or "").strip()[:20]
        self.online_nickname = nickname or "Jugador"
        self.opts["nickname"] = self.online_nickname

    def build_online_lobby(self):
        self.state = "online_lobby"
        items = []
        if self.online_host:
            items.append(MItem("Modo", "select",
                               options=["Arena", "PVP por tiempo", "Historia cooperativa"],
                               index={"arena_online": 0, "pvp": 1, "coop_story": 2}[self.online_mode],
                               on_change=self.set_online_mode))
            items.append(MItem("Tiempo PVP", "select", options=["3 min", "5 min", "10 min", "15 min"],
                               index=[3, 5, 10, 15].index(self.online_pvp_minutes),
                               on_change=lambda i: setattr(self, "online_pvp_minutes", [3, 5, 10, 15][i])))
            for key, label in (
                ("infinite_grenades", "Granadas infinitas"),
                ("infinite_fuel", "Vuelo infinito"),
                ("meteor_rain", "Lluvia de meteoritos"),
                ("falling_floor", "Suelo que cae"),
                ("zombies", "Oleadas zombie"),
                ("explosive_weapons", "Armas explosivas"),
                ("bazookas", "Todos con bazuca"),
            ):
                items.append(MItem(label, "toggle", options=["No", "Sí"],
                                   index=int(bool(self.online_modifiers[key])),
                                   on_change=lambda i, k=key: self.online_modifiers.__setitem__(k, bool(i))))
            items.append(MItem("Vida", "select", options=["50%", "75%", "100%", "150%", "200%"],
                               index=[50, 75, 100, 150, 200].index(self.online_modifiers["health"]),
                               on_change=lambda i: self.online_modifiers.__setitem__("health", [50, 75, 100, 150, 200][i])))
            items.append(MItem("Iniciar Partida", action=self.start_online_host_match))
        items.append(MItem("Volver / Cerrar Sala", action=self.leave_online_lobby))
        viewport = (700, 210, 500, 460)
        self.menu = Menu(items, title="LOBBY ARENA", center=(930, 440),
                         width=480, item_h=34, gap=4, audio=self.audio,
                         on_back=self.leave_online_lobby, scrollable=bool(items),
                         viewport=viewport)

    def leave_online_lobby(self):
        self.close_online()
        self.go("menu")

    def start_online_host_match(self):
        if not self.online_host:
            return
        lobby = self.online_host.lobby_list()
        pcfgs = []
        remote_devices = {}
        for player in lobby:
            pid = player["id"]
            if pid == 0:
                pcfgs.append(dict(name=player["nickname"], device=self.inputs.make("kbm"),
                                  weapon="ak47", idx=0))
            else:
                device = RemoteDevice()
                remote_devices[pid] = device
                pcfgs.append(dict(name=player["nickname"], device=device,
                                  weapon="ak47", idx=len(pcfgs)))
        arsenal = list(WEAPON_ORDER)
        self.match = Match(self, self.online_mode, self.online_selected_map, pcfgs, 1, arsenal,
                           duration_minutes=self.online_pvp_minutes if self.online_mode == "pvp" else 5,
                           modifiers=self.online_modifiers,
                           pvp_duration=self.online_pvp_minutes * 60)
        self.match.remote_devices = remote_devices
        self.state = "match"
        self.online_host.start_match(self.online_selected_map, self.online_mode,
                                     self.online_pvp_minutes * 60,
                                     self.online_modifiers)

    def start_online_client_match(self, lobby, map_id):
        pcfgs = []
        local_idx = self.online_client.player_id
        for i, player in enumerate(lobby):
            pid = player["id"]
            if pid == local_idx:
                device = self.inputs.make("kbm")
            else:
                device = RemoteDevice()
            pcfgs.append(dict(name=player["nickname"], device=device, weapon="ak47", idx=i))
        arsenal = list(WEAPON_ORDER)
        self.match = Match(self, self.online_client.mode, map_id, pcfgs, 1, arsenal,
                           duration_minutes=5, online_client=True,
                           modifiers=self.online_client.modifiers,
                           pvp_duration=self.online_client.duration)
        self.match.client_player_id = local_idx
        self.state = "match"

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
            MItem("ONLINE", action=self.build_online),
            MItem("OPCIONES", action=lambda: self.go("options")),
            MItem("SALIR", action=lambda: setattr(self, "running", False)),
        ]
        self.menu = Menu(items, center=(SCREEN_W // 2, 460), width=460, audio=self.audio)

    def build_online(self):
        self.state = "online"
        items = [
            MItem("Nickname", "text", text=self.online_nickname,
                  on_change=self.set_online_nickname, maxlen=20),
            MItem("Crear Sala (Host)", action=self.create_online_host),
            MItem("Dirección del Host", "text", text=self.online_address,
                  on_change=lambda v: setattr(self, "online_address", v), maxlen=80),
            MItem("Unirse a Sala", action=self.join_online),
            MItem("Volver", action=lambda: self.go("menu")),
        ]
        self.menu = Menu(items, title="ONLINE", center=(SCREEN_W // 2, 420), width=560,
                         item_h=46, gap=9, audio=self.audio,
                         on_back=lambda: self.go("menu"))

    def create_online_host(self):
        self.close_online()
        self.online_host = GameHost(5555, 10)
        self.online_host.set_host_nickname(self.online_nickname)
        self.online_client = None
        self.build_online_lobby()

    def join_online(self):
        self.close_online()
        self.online_client = GameClient()
        try:
            self.online_client.connect(self.online_address, self.online_nickname)
            self.build_online_lobby()
        except Exception as e:
            self.online_client = None
            self.flash(f"No se pudo conectar: {e}")

    def close_online(self):
        if self.online_host:
            self.online_host.close()
        if self.online_client:
            self.online_client.close()
        self.online_host = None
        self.online_client = None

    def build_setup(self, sel=0):
        c = self.cfg
        n1 = self.names()[0]
        self.wl1 = list(WEAPON_ORDER)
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
            MItem("Nickname online", "text", text=o["nickname"], on_change=setv("nickname"), maxlen=20),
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
        elif k == "nickname":
            self.online_nickname = str(v or "").strip()[:20] or "Jugador"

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
        arsenal = list(WEAPON_ORDER)
        self.match = Match(self, MODE_STORY, c["map"], pcfgs, c["diff"], arsenal,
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
            lvl, cur, need = self.db.progress(total)
            rows.append(dict(pr, old_level=old_level, new_level=new_level,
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
        handler = getattr(self, f"ev_{self.state}", None)
        if handler is None:
            self.go("menu")
            return
        if self.menu is None and self.state in ("menu", "setup", "options", "online", "online_lobby", "results"):
            self.go("menu")
            return
        handler(e)

    def ev_menu(self, e):
        self.menu.handle(e)

    ev_setup = ev_options = ev_menu
    ev_online = ev_menu
    ev_online_lobby = ev_menu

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
        self.match = Match(self, old.mode, old.map_index, pcfgs, old.diff_idx, old.arsenal,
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
        if st == "online_lobby":
            if self.online_host:
                self.online_host.poll()
            elif self.online_client:
                self.online_client.poll()
                if self.online_client.state == "PLAYING" and self.match is None:
                    self.start_online_client_match(
                        self.online_client.lobby,
                        self.online_client.map_id,
                    )
        if st == "match" and self.match:
            m = self.match
            if m.mode in (MODE_ARENA, MODE_PVP, MODE_COOP_STORY) and self.online_host:
                self.online_host.poll()
                for pid, device in getattr(m, "remote_devices", {}).items():
                    device.set_input(self.online_host.inputs.get(pid, {}))
            elif m.mode in (MODE_ARENA, MODE_PVP, MODE_COOP_STORY) and self.online_client:
                self.online_client.poll()
                if self.online_client.last_snapshot:
                    m.apply_snapshot(self.online_client.last_snapshot)
                    local = m.players[self.online_client.player_id] if self.online_client.player_id < len(m.players) else None
                    if local:
                        inp = local.device.poll(dt)
                        self.online_client.send_input({
                            "move": inp.move, "jump": inp.jump, "jet": inp.jet,
                            "crouch": inp.crouch, "aim_angle": inp.aim_angle,
                            "fire": inp.fire, "grenade": inp.grenade,
                            "reload": inp.reload, "swap": inp.swap,
                            "melee": inp.melee, "pickup": inp.pickup,
                        })
            has_mouse = any(getattr(p.device, "uses_mouse", False) for p in m.players)
            pygame.mouse.set_visible(self.paused or m.phase == "upgrade" or not has_mouse)
            if not self.paused:
                if m.mode in (MODE_ARENA, MODE_PVP, MODE_COOP_STORY) and self.online_client:
                    m.fx.update(dt)
                else:
                    m.update(dt)
                if m.mode in (MODE_ARENA, MODE_PVP, MODE_COOP_STORY) and self.online_host:
                    self.online_host.send_snapshot(m)
                if m.finished:
                    self.finish_match()

    # ------------------------------------------------------------ dibujo
    def draw(self, dt):
        s = self.screen
        st = self.state
        if st in ("menu", "online", "online_lobby", "setup", "options", "results"):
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

    dr_online = dr_menu

    def dr_online_lobby(self, s, dt):
        draw_title(s, self.t, "LOBBY ARENA")
        if self.online_host:
            lobby = self.online_host.lobby_list()
            status = f"Host · Puerto UDP local: 5555 · Jugadores: {len(lobby)}/10"
        elif self.online_client:
            lobby = self.online_client.lobby
            status = f"Cliente · Estado: {self.online_client.state} · Jugadores: {len(lobby)}/10"
        else:
            lobby, status = [], "Desconectado"
        draw_text(s, status, 18, C_YELLOW, (SCREEN_W // 2, 190), "center")
        panel(s, (40, 220, 520, 410), C_PANEL, 220, 12, C_SLATE)
        draw_text(s, "JUGADORES", 22, C_ORANGE, (300, 240), "center")
        draw_text(s, "Mapa: Puesto Avanzado", 20, C_WHITE, (300, 270), "center")
        for i, player in enumerate(lobby[:10]):
            label = f"{player['id']}  {player['nickname']}" + ("  (HOST)" if player["is_host"] else "")
            draw_text(s, label, 20, C_WHITE, (300, 305 + i * 30), "center")
        self.menu.draw(s, dt)

    def dr_setup(self, s, dt):
        self.menu.draw(s, dt)
        c = self.cfg
        draw_text(s, "Supera 10 oleadas antes de que acabe el tiempo elegido.", 19, C_WHITE,
                  (SCREEN_W // 2, 600), "center")
        name = self.names()[0]
        draw_text(s, name, 17, (190, 205, 220),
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
        if m.mode in (MODE_ARENA, MODE_PVP) and pygame.key.get_pressed()[pygame.K_TAB]:
            panel(s, (SCREEN_W // 2 - 210, 110, 420, 40 + len(m.players) * 34),
                  C_PANEL, 225, 10, C_SLATE)
            draw_text(s, "JUGADOR", 20, C_YELLOW, (SCREEN_W // 2 - 190, 125))
            draw_text(s, "K/D", 20, C_YELLOW, (SCREEN_W // 2 + 150, 125), "topright")
            for i, p in enumerate(sorted(m.players, key=lambda x: (-x.kills, x.deaths))):
                y = 160 + i * 34
                draw_text(s, p.name, 18, C_WHITE, (SCREEN_W // 2 - 190, y))
                draw_text(s, f"{p.kills}/{p.deaths}", 18, C_WHITE,
                          (SCREEN_W // 2 + 150, y), "topright")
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
