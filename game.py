"""máquina de estados del juego y bucle principal a 60 fps.

Estados: menu, setup, match, results, options
(dentro de 'match': cuenta regresiva, juego, pausa, mejoras entre oleadas, fin).
"""
import json
import math
import os
import socket
import sys
import time

import pygame

import mapgen
from audio import Audio
from database import Database
from input_handler import InputManager
from match import Match
from network import GameClient, GameHost, clean_nickname
from netsync import ClientSync, HostSync, RemoteDevice as NetRemoteDevice, apply_remote_inputs
from input_handler import InputState
from settings import (C_BLUE, C_DARK, C_GREEN, C_ORANGE, C_PANEL, C_RED, C_SLATE, C_WHITE, C_YELLOW, DIFFICULTIES,
                      FPS, MAP_INFO, MODE_ARENA, MODE_COOP_STORY, MODE_PVP, MODE_STORY, MODE_NAMES, STORY_DURATIONS, OPTIONS_FILE,
                      SCREEN_H, SCREEN_W, TITLE, xp_to_next)
from sprites import Atlas
from ui import (MItem, Menu, MenuBackground, bar, draw_hud, draw_text, draw_title, draw_upgrade, fmt_time, panel,
                upgrade_rects)
from weapon import WEAPON_ORDER, WEAPONS

DEFAULT_OPTS = dict(music=0.5, sfx=0.8, shake=True, fullscreen=False,
                    name1="JUGADOR 1", nickname="Jugador", host_port=5555, last_address="127.0.0.1:5555")

ONLINE_MODES = ("arena_online", "pvp", "coop_story")
ONLINE_MODE_LABELS = {"arena_online": "Arena", "pvp": "PVP por tiempo", "coop_story": "Historia cooperativa"}
MODIFIER_LABELS = (
    ("infinite_grenades", "Granadas infinitas"),
    ("infinite_fuel", "Vuelo infinito"),
    ("meteor_rain", "Lluvia de meteoritos"),
    ("falling_floor", "Suelo que cae"),
    ("zombies", "Oleadas zombie"),
    ("explosive_weapons", "Armas explosivas"),
    ("bazookas", "Todos con bazuca"),
)


# compatibilidad: el dispositivo remoto vive ahora en netsync
RemoteDevice = NetRemoteDevice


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
        self.online_nickname = clean_nickname(self.opts.get("nickname", "Jugador"))
        self.online_address = str(self.opts.get("last_address") or "127.0.0.1:5555")
        try:
            self.online_port = int(self.opts.get("host_port", 5555))
        except (TypeError, ValueError):
            self.online_port = 5555
        self.client_match_id = None
        self.online_results = False
        self.online_selected_map = 0
        self.online_mode = MODE_ARENA
        self.online_pvp_minutes = 5
        self.online_story_minutes = 5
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

    # ------------------------------------------------------------ online: lobby
    @property
    def input_blocked(self):
        return bool(self.paused and self.match is not None and self.match.online)

    def set_online_mode(self, index):
        self.online_mode = ONLINE_MODES[index]
        self.push_lobby_settings()

    def lobby_settings(self):
        return {"mode": self.online_mode, "pvp_minutes": self.online_pvp_minutes,
                "story_minutes": self.online_story_minutes,
                "modifiers": dict(self.online_modifiers)}

    def push_lobby_settings(self):
        if self.online_host:
            self.online_host.set_settings(self.lobby_settings())

    def set_online_nickname(self, nickname):
        self.online_nickname = clean_nickname(nickname)
        self.opts["nickname"] = self.online_nickname
        if self.online_host:
            self.online_host.set_host_nickname(self.online_nickname)
        elif self.online_client:
            self.online_client.set_nickname(self.online_nickname)

    def _set_modifier(self, key, value):
        self.online_modifiers[key] = value
        self.push_lobby_settings()

    def _set_pvp_minutes(self, i):
        self.online_pvp_minutes = [3, 5, 10, 15][i]
        self.push_lobby_settings()

    def _set_story_minutes(self, i):
        self.online_story_minutes = [3, 5, 7][i]
        self.push_lobby_settings()

    def build_online_lobby(self):
        self.state = "online_lobby"
        self.online_results = False
        self.paused = False
        pygame.mouse.set_visible(True)
        items = [MItem("Mi nickname", "text", text=self.online_nickname,
                       on_change=self.set_online_nickname, maxlen=20)]
        if self.online_host:
            items.append(MItem("Modo", "select", options=[ONLINE_MODE_LABELS[m] for m in ONLINE_MODES],
                               index=ONLINE_MODES.index(self.online_mode), on_change=self.set_online_mode))
            items.append(MItem("Tiempo PVP", "select", options=["3 min", "5 min", "10 min", "15 min"],
                               index=[3, 5, 10, 15].index(self.online_pvp_minutes),
                               on_change=self._set_pvp_minutes))
            items.append(MItem("Tiempo Historia", "select", options=["3 min", "5 min", "7 min"],
                               index=[3, 5, 7].index(self.online_story_minutes),
                               on_change=self._set_story_minutes))
            for key, label in MODIFIER_LABELS:
                items.append(MItem(label, "toggle", options=["No", "Sí"],
                                   index=int(bool(self.online_modifiers[key])),
                                   on_change=lambda i, k=key: self._set_modifier(k, bool(i))))
            items.append(MItem("Vida", "select", options=["50%", "75%", "100%", "150%", "200%"],
                               index=[50, 75, 100, 150, 200].index(self.online_modifiers["health"]),
                               on_change=lambda i: self._set_modifier("health", [50, 75, 100, 150, 200][i])))
            items.append(MItem("Iniciar Partida", action=self.start_online_host_match))
            items.append(MItem("Cerrar Sala", action=self.leave_online_lobby))
        else:
            items.append(MItem("Salir de la Sala", action=self.leave_online_lobby))
        viewport = (700, 240, 500, 440)
        total = len(items) * 38 - 4
        center_y = 240 + total // 2 if self.online_host else 300
        self.menu = Menu(items, title=None, center=(930, center_y),
                         width=480, item_h=34, gap=4, audio=self.audio,
                         on_back=self.leave_online_lobby, scrollable=bool(self.online_host),
                         viewport=viewport if self.online_host else None)
        self.push_lobby_settings()

    def leave_online_lobby(self):
        save_options(self.opts)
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
                                  weapon="ak47", net_id=0, local=True))
            else:
                device = NetRemoteDevice()
                remote_devices[pid] = device
                pcfgs.append(dict(name=player["nickname"], device=device, weapon="ak47",
                                  net_id=pid, local=False))
        self.match = Match(self, self.online_mode, self.online_selected_map, pcfgs, 1, list(WEAPON_ORDER),
                           duration_minutes=self.online_story_minutes, modifiers=dict(self.online_modifiers),
                           pvp_duration=self.online_pvp_minutes * 60, net_role="host", local_net_id=0)
        self.match.remote_devices = remote_devices
        self.match.net_sync = HostSync(self.match)
        self.state = "match"
        self.paused = False
        self.up_sel = 0
        match_duration = self.online_story_minutes * 60 if self.online_mode == MODE_COOP_STORY \
            else self.online_pvp_minutes * 60
        self.online_host.start_match(self.online_selected_map, self.online_mode,
                                     match_duration, self.online_modifiers)

    def start_online_client_match(self):
        client = self.online_client
        if client is None or client.player_id is None:
            return
        pcfgs = []
        local_id = client.player_id
        lobby = client.lobby or []
        if not any(p.get("id") == local_id for p in lobby):
            lobby = list(lobby) + [{"id": local_id, "nickname": self.online_nickname, "is_host": False}]
        for player in lobby:
            pid = player["id"]
            local = pid == local_id
            device = self.inputs.make("kbm") if local else NetRemoteDevice()
            pcfgs.append(dict(name=player["nickname"], device=device, weapon="ak47", net_id=pid, local=local))
        self.match = Match(self, client.mode, client.map_id, pcfgs, 1, list(WEAPON_ORDER),
                           duration_minutes=(client.duration // 60 if client.mode == MODE_COOP_STORY else 5),
                           modifiers=dict(client.modifiers),
                           pvp_duration=client.duration, net_role="client", local_net_id=local_id)
        self.match.net_sync = ClientSync(self.match, client)
        self.client_match_id = client.match_id
        self.state = "match"
        self.paused = False
        self.up_sel = 0
        self.audio.set_jet(0)

    def online_status(self):
        """Texto de estado de la conexión para el lobby y el HUD."""
        if self.online_host:
            n = len(self.online_host.players)
            return f"HOST · Puerto UDP {self.online_host.port} · {n}/10 jugadores"
        if self.online_client:
            c = self.online_client
            names = {"CONNECTING": "Conectando…", "LOBBY": "En la sala", "PLAYING": "En partida"}
            ping = f" · Ping {int(c.rtt * 1000)} ms" if c.rtt else ""
            return f"Cliente · {names.get(c.state, c.state)}{ping} · {len(c.lobby)}/10 jugadores"
        return "Desconectado"

    def update_online(self, dt):
        """Mantiene viva la red en cualquier pantalla (lobby, partida, resultados)."""
        host, client = self.online_host, self.online_client
        if host:
            host.poll()
            joined, left = host.pop_events()
            m = self.match
            if m is not None and m.net_role == "host" and self.state == "match":
                for pid in left:
                    m.remove_network_player(pid)
                for pid in joined:
                    info = host.players.get(pid)
                    if info:
                        m.add_network_player(pid, info["nickname"])
                for p in m.players:
                    info = host.players.get(p.net_id)
                    if info:
                        p.name = info["nickname"]
        if client:
            client.poll()
            st = client.state
            if st in ("REJECTED", "CLOSED", "LOST", "TIMEOUT"):
                reason = client.reason or "Conexión terminada"
                self.close_online()
                self.match = None
                self.audio.set_jet(0)
                self.go("menu")
                self.build_online()
                self.flash(reason)
                return
            if st == "PLAYING" and self.state in ("online_lobby", "results", "match"):
                if self.client_match_id != client.match_id:
                    self.start_online_client_match()
            elif st == "LOBBY" and self.state == "match" and self.match is not None \
                    and self.match.net_role == "client" and not self.match.over:
                # el host volvió al lobby sin terminar la partida
                self.match = None
                self.audio.set_jet(0)
                self.audio.play_music()
                self.build_online_lobby()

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
            MItem("Puerto local (host)", "text", text=str(self.online_port),
                  on_change=self._set_port, maxlen=5),
            MItem("Crear Sala (Host)", action=self.create_online_host),
            MItem("Dirección del Host", "text", text=self.online_address,
                  on_change=self._set_address, maxlen=80),
            MItem("Unirse a Sala", action=self.join_online),
            MItem("Volver", action=lambda: (save_options(self.opts), self.go("menu"))),
        ]
        self.menu = Menu(items, title="ONLINE", center=(SCREEN_W // 2, 420), width=620,
                         item_h=46, gap=9, audio=self.audio,
                         on_back=lambda: (save_options(self.opts), self.go("menu")))

    def _set_port(self, text):
        digits = "".join(ch for ch in str(text) if ch.isdigit())
        try:
            port = int(digits)
        except ValueError:
            return
        if 1 <= port <= 65535:
            self.online_port = port
            self.opts["host_port"] = port

    def _set_address(self, text):
        self.online_address = str(text).strip()
        self.opts["last_address"] = self.online_address

    def create_online_host(self):
        self.close_online()
        try:
            self.online_host = GameHost(self.online_port, 10)
        except OSError as e:
            self.online_host = None
            self.flash(f"No se pudo abrir el puerto UDP {self.online_port}: ¿ya hay otra sala abierta? ({e})")
            return
        self.online_host.set_host_nickname(self.online_nickname)
        self.online_client = None
        save_options(self.opts)
        self.build_online_lobby()

    def join_online(self):
        self.close_online()
        self.online_client = GameClient()
        try:
            self.online_client.connect(self.online_address, self.online_nickname)
        except Exception as e:
            self.online_client.close()
            self.online_client = None
            if isinstance(e, socket.gaierror):
                self.flash("No se encontró esa dirección. Copia la dirección completa del túnel (dominio:puerto).")
            else:
                self.flash(f"No se pudo conectar: {e}")
            return
        save_options(self.opts)
        self.build_online_lobby()

    def close_online(self):
        if self.online_host:
            self.online_host.close()
        if self.online_client:
            self.online_client.close()
        self.online_host = None
        self.online_client = None
        self.client_match_id = None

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
        if self.online_results and (self.online_host or self.online_client):
            items = [MItem("VOLVER AL LOBBY", action=self.build_online_lobby),
                     MItem("SALIR AL MENÚ", action=self.leave_online_lobby)]
        else:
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
        online = m.online
        rows = []
        for pr in r["players"]:
            if online and not pr.get("local"):
                # en online cada equipo guarda sólo la XP de su propio jugador
                rows.append(dict(pr, old_level=0, new_level=0, lvl=0, xp_cur=0, xp_need=1))
                continue
            old_level, new_level, total = self.db.add_xp(pr["name"], pr["xp"])
            lvl, cur, need = self.db.progress(total)
            rows.append(dict(pr, old_level=old_level, new_level=new_level,
                             lvl=lvl, xp_cur=cur, xp_need=need))
        local_rows = [pr for pr in r["players"] if pr.get("local", True)] if online else r["players"]
        self.db.record_match(r["mode"], r["map"], r["duration"], r["victory"], local_rows)
        self.results = dict(r, rows=rows, online=online)
        self.online_results = online
        self.match = None
        self.paused = False
        self.audio.set_jet(0)
        self.audio.play_music()
        if online and self.online_host:
            self.online_host.end_match()
        self.go("results")

    # ------------------------------------------------------------ eventos
    def handle(self, e):
        if e.type == pygame.QUIT:
            self.running = False
            return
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
        pause_key = e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE
        if m.phase == "upgrade" and not self.paused and m.upgrade_current():
            self.ev_upgrade(e)
            return
        if self.paused:
            if pause_key:
                self.set_pause(False)
            else:
                self.pause_menu.handle(e)
            return
        if pause_key and not m.over and (m.phase != "countdown" or m.online):
            self.set_pause(True)

    def set_pause(self, on):
        self.paused = on
        self.audio.duck = 0.35 if on else 1.0
        self.audio.set_jet(0)
        if on:
            if self.match is not None and self.match.online:
                label = "CERRAR SALA" if self.online_host else "SALIR DE LA PARTIDA"
                items = [MItem("CONTINUAR", action=lambda: self.set_pause(False)),
                         MItem(label, action=self.quit_match)]
                title = "MENÚ (la partida sigue)"
            else:
                items = [MItem("CONTINUAR", action=lambda: self.set_pause(False)),
                         MItem("REINICIAR", action=self.restart_match),
                         MItem("SALIR AL MENÚ", action=self.quit_match)]
                title = "PAUSA"
            self.pause_menu = Menu(items, title=title, center=(SCREEN_W // 2, 400), width=380, audio=self.audio,
                                   on_back=lambda: self.set_pause(False))

    def restart_match(self):
        if self.match is not None and self.match.online:
            return
        self.set_pause(False)
        self.audio.set_jet(0)
        pc = self.match.players[0]
        pcfgs = [dict(name=pc.name, device=self.inputs.make("kbm"), weapon=pc.loadout)]
        old = self.match
        self.match = Match(self, old.mode, old.map_index, pcfgs, old.diff_idx, old.arsenal,
                           duration_minutes=old.duration_minutes)

    def quit_match(self):
        online = self.match is not None and self.match.online
        self.set_pause(False)
        self.match = None
        self.audio.set_jet(0)
        if online:
            save_options(self.opts)
            self.close_online()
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

    # ------------------------------------------------------------ actualización
    def update(self, dt):
        self.t += dt
        mt, txt = self.msg[1], self.msg[0]
        self.msg = (txt, max(0.0, mt - dt))
        if self.online_host or self.online_client:
            self.update_online(dt)
        if self.state == "match" and self.match:
            m = self.match
            if m.net_role == "host" and self.online_host:
                apply_remote_inputs(m, self.online_host)
            elif m.net_role == "client" and self.online_client:
                m.net_sync.ingest(self.online_client.pop_inbox())
            has_mouse = any(getattr(p.device, "uses_mouse", False) for p in m.players if p.local)
            pygame.mouse.set_visible(self.paused or m.phase == "upgrade" or not has_mouse)
            if m.online or not self.paused:
                m.update(dt)
            if m.net_role == "host" and self.online_host:
                m.net_sync.tick(self.online_host)
            elif m.net_role == "client" and self.online_client and m.local_player is not None:
                now = time.monotonic()
                connected_count = len(self.online_client.lobby)
                input_hz = 20 if connected_count > 7 else (24 if connected_count > 4 else 30)
                if now - getattr(m.net_sync, "last_input_send", 0.0) >= 1.0 / input_hz:
                    m.net_sync.last_input_send = now
                    self.online_client.send_input(m.net_sync.build_input(m.local_player))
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
        draw_text(s, "Johan Stiven Gonzalez H.", 15, (110, 115, 125),
                  (SCREEN_W // 2, SCREEN_H - 22), "center", outline=None, bold=False)

    dr_online = dr_menu

    def dr_online_lobby(self, s, dt):
        draw_title(s, self.t, "LOBBY ONLINE")
        if self.online_host:
            lobby = self.online_host.lobby_list()
            settings = self.lobby_settings()
        elif self.online_client:
            lobby = self.online_client.lobby
            settings = self.online_client.settings or {}
        else:
            lobby, settings = [], {}
        draw_text(s, self.online_status(), 18, C_YELLOW, (SCREEN_W // 2, 218), "center")
        panel(s, (40, 240, 560, 450), C_PANEL, 220, 12, C_SLATE)
        draw_text(s, "JUGADORES", 22, C_ORANGE, (320, 258), "center")
        draw_text(s, "Mapa: Puesto Avanzado", 18, C_WHITE, (320, 284), "center")
        my_id = 0 if self.online_host else (self.online_client.player_id if self.online_client else None)
        for i, player in enumerate(lobby[:10]):
            y = 312 + i * 29
            me = player.get("id") == my_id
            col = C_YELLOW if me else C_WHITE
            tag = "  (HOST)" if player.get("is_host") else ""
            tag += "  (TÚ)" if me else ""
            draw_text(s, f"{i + 1:>2}. {player.get('nickname', '?')}{tag}", 19, col, (70, y))
            if not player.get("is_host"):
                ping = int(player.get("ping", 0))
                pc = C_GREEN if ping < 90 else C_YELLOW if ping < 180 else C_RED
                draw_text(s, f"{ping} ms" if ping else "-- ms", 17, pc, (580, y), "topright")
        if self.online_client:
            mode = settings.get("mode", "arena_online")
            mods = settings.get("modifiers", {}) or {}
            on = [label for key, label in MODIFIER_LABELS if mods.get(key)]
            panel(s, (660, 420, 560, 250), C_PANEL, 220, 12, C_SLATE)
            draw_text(s, "AJUSTES DEL HOST", 22, C_ORANGE, (940, 440), "center")
            lines = [f"Modo: {ONLINE_MODE_LABELS.get(mode, mode)}"]
            if mode == "pvp":
                lines.append(f"Tiempo PVP: {settings.get('pvp_minutes', 5)} min")
            lines.append(f"Vida: {mods.get('health', 100)}%")
            lines.append("Modificadores: " + (", ".join(on) if on else "ninguno"))
            y = 470
            for line in lines:
                for chunk in _wrap(line, 52):
                    draw_text(s, chunk, 18, C_WHITE, (690, y))
                    y += 26
            draw_text(s, "Puedes cambiar tu nickname mientras esperas.", 16, (190, 205, 220), (940, 640), "center")
            draw_text(s, "El host inicia la partida.", 16, (190, 205, 220), (940, 660), "center")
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
        if m.online:
            draw_text(s, self.online_status(), 15, (200, 215, 230), (SCREEN_W - 14, SCREEN_H - 24), "topright")
        if (m.online or m.mode in (MODE_ARENA, MODE_PVP)) and pygame.key.get_pressed()[pygame.K_TAB]:
            rows = sorted(m.players, key=lambda x: (-x.kills, x.deaths))
            panel(s, (SCREEN_W // 2 - 240, 100, 480, 50 + len(rows) * 32), C_PANEL, 225, 10, C_SLATE)
            draw_text(s, "JUGADOR", 20, C_YELLOW, (SCREEN_W // 2 - 220, 114))
            draw_text(s, "K/D", 20, C_YELLOW, (SCREEN_W // 2 + 220, 114), "topright")
            for i, p in enumerate(rows):
                y = 148 + i * 32
                col = C_YELLOW if p.local else C_WHITE
                draw_text(s, p.name, 18, col, (SCREEN_W // 2 - 220, y))
                draw_text(s, f"{p.kills}/{p.deaths}", 18, col, (SCREEN_W // 2 + 220, y), "topright")
        if m.phase == "upgrade":
            draw_upgrade(s, m, self.up_sel, self.t)
        if m.over:
            k = min(1.0, m.over_t / 1.2)
            if m.online and m.mode in (MODE_ARENA, MODE_PVP):
                txt = f"GANA {m.winner.name.upper()}" if m.winner is not None else "¡EMPATE!"
                col = C_YELLOW if (m.winner is not None and m.winner.local) else C_ORANGE
            else:
                txt = "¡VICTORIA!" if m.victory else "DERROTA"
                col = C_YELLOW if m.victory else C_RED
            draw_text(s, txt, int(96 * k), col, (SCREEN_W // 2, SCREEN_H // 2 - 40), "center")
        if self.paused:
            panel(s, (0, 0, SCREEN_W, SCREEN_H), (4, 8, 14), 160, 0)
            self.pause_menu.draw(s, dt)
            draw_text(s, "", 16, (190, 205, 220), (SCREEN_W // 2, SCREEN_H - 24), "center", outline=None)

    def dr_results(self, s, dt):
        r = self.results
        if r.get("online"):
            self.dr_results_online(s, dt)
            return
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

    def dr_results_online(self, s, dt):
        r = self.results
        mode = r["mode"]
        rows = sorted(r["rows"], key=lambda x: (-x["kills"], x["deaths"]))
        if mode in (MODE_ARENA, MODE_PVP):
            title = f"GANA {r['winner'].upper()}" if r.get("winner") else "¡EMPATE!"
            col = C_YELLOW
        else:
            title, col = ("¡VICTORIA!", C_YELLOW) if r["victory"] else ("DERROTA", C_RED)
        draw_text(s, title, 64, col, (SCREEN_W // 2, 70), "center")
        sub = f"{ONLINE_MODE_LABELS.get(mode, mode)} · {MAP_INFO[r['map']][0]} · {fmt_time(r['duration'])}"
        if mode == MODE_COOP_STORY:
            sub += f" · Oleada {r['wave']}"
        draw_text(s, sub, 22, C_WHITE, (SCREEN_W // 2, 122), "center")
        x0, w = SCREEN_W // 2 - 420, 840
        panel(s, (x0, 150, w, 60 + len(rows) * 33), C_PANEL, 230, 14, (80, 100, 120))
        heads = [("JUGADOR", x0 + 24, "topleft"), ("BAJAS", x0 + 440, "topright"), ("MUERTES", x0 + 560, "topright"),
                 ("PUNTOS", x0 + 680, "topright"), ("PREC.", x0 + 816, "topright")]
        for label, x, anchor in heads:
            draw_text(s, label, 18, C_YELLOW, (x, 164), anchor)
        for i, row in enumerate(rows):
            y = 196 + i * 33
            colr = C_YELLOW if row.get("local") else C_WHITE
            draw_text(s, f"{i + 1}. {row['name']}", 20, colr, (x0 + 24, y))
            for value, (_, x, anchor) in zip((row["kills"], row["deaths"], row["score"], f"{row['acc']:.0f}%"), heads[1:]):
                draw_text(s, str(value), 20, colr, (x, y), anchor)
        me = next((row for row in r["rows"] if row.get("local")), None)
        if me:
            y = 210 + len(rows) * 33 + 14
            draw_text(s, f"+{me['xp']} XP  ·  Nivel {me['lvl']} ({me['xp_cur']}/{me['xp_need']})", 22, C_ORANGE,
                      (SCREEN_W // 2, min(y, 580)), "center")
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
        self.close_online()
        self.db.close()
        pygame.quit()


def _wrap(text, width):
    words, lines, cur = str(text).split(), [], ""
    for wd in words:
        if len(cur) + len(wd) + 1 > width and cur:
            lines.append(cur)
            cur = wd
        else:
            cur = f"{cur} {wd}".strip()
    if cur:
        lines.append(cur)
    return lines or [""]
