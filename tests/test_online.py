"""Pruebas online de extremo a extremo: host y clientes reales (Game) en el mismo proceso.

Simulan lo que pasaba con playit.gg: ids de jugador no consecutivos, reconexiones,
cambio del puerto de origen, 10 jugadores, cambio de nickname en el lobby, combate
cliente->host y host->cliente, reaparición y vuelta al lobby.

Ejecutar:  python -m pytest -q tests/test_online.py
"""
import math
import os
import random
import sys
import tempfile
import time

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402
import pytest  # noqa: E402
from pygame.math import Vector2  # noqa: E402

import database  # noqa: E402
import game as G  # noqa: E402
from input_handler import InputState  # noqa: E402
from network import GameClient, GameHost, MAX_PACKET  # noqa: E402

DT = 1 / 60


@pytest.fixture(autouse=True, scope="module")
def _headless():
    tmp = tempfile.mkdtemp()
    saved = (G.save_options, G.load_options, G.Database, pygame.display.set_mode)
    G.save_options = lambda o: None
    base_load = saved[1]

    def load():
        o = base_load()
        o["fullscreen"] = False
        return o

    G.load_options = load
    G.Database = lambda *a, **k: database.Database(os.path.join(tmp, f"{random.random()}.db"))
    screen = []

    def set_mode(size, flags=0, *a, **k):
        if not screen:
            screen.append(saved[3](size, 0))
        return screen[0]

    pygame.display.set_mode = set_mode
    yield
    G.save_options, G.load_options, G.Database, pygame.display.set_mode = saved


class Bot:
    uses_mouse = True

    def __init__(self, seed):
        self.r = random.Random(seed)
        self.t = self.r.random() * 4
        self.dir = self.r.choice((-1, 1))
        self.prev = {}

    def _edge(self, key, value):
        was = self.prev.get(key, False)
        self.prev[key] = value
        return value and not was

    def poll(self, dt):
        self.t += dt
        s = InputState()
        if self.r.random() < 0.01:
            self.dir *= -1
        s.move = float(self.dir)
        s.jet = int(self.t * 1.5) % 3 == 0
        s.jet_pressed = self._edge("j", s.jet)
        s.fire = int(self.t * 8) % 2 == 0
        s.fire_pressed = self._edge("f", s.fire)
        s.swap = self._edge("q", int(self.t) % 5 == 0)
        ang = math.sin(self.t) + (0 if self.dir > 0 else math.pi)
        s.aim_screen = (640 + math.cos(ang) * 200, 360 + math.sin(ang) * 150)
        return s


def make_game(seed):
    g = G.Game()
    bot = Bot(seed)
    g.inputs.make = lambda spec, b=bot: b
    return g


def step(games, frames, pick=True):
    for _ in range(frames):
        for g in games:
            g.update(DT)
            m = g.match
            if pick and m is not None and m.phase == "upgrade" and m.upgrade_current():
                m.pick_upgrade(0)
        time.sleep(DT / 2)


def room(n_clients, mode="pvp"):
    host = make_game(0)
    host.online_port = 0
    host.online_nickname = "Host"
    host.create_online_host()
    assert host.online_host is not None
    clients = []
    for i in range(n_clients):
        c = make_game(i + 1)
        c.online_address = f"127.0.0.1:{host.online_host.port}"
        c.online_nickname = f"Bot{i + 1}"
        c.join_online()
        clients.append(c)
    host.online_mode = mode
    step([host] + clients, 40)
    return host, clients


def close_all(*games):
    for g in games:
        g.close_online()


def test_client_moves_and_shoots_on_host_with_noncontiguous_id():
    host, (a, b) = room(2)
    # 'a' sale: el siguiente cliente recibe un id que ya no coincide con su posición en la lista
    a.leave_online_lobby()
    step([host, b], 20)
    c = make_game(9)
    c.online_address = f"127.0.0.1:{host.online_host.port}"
    c.join_online()
    step([host, b, c], 40)
    assert [p["id"] for p in host.online_host.lobby_list()] == [0, 2, 3]
    host.start_online_host_match()
    step([host, b, c], 30)
    hm = host.match
    start = {p.net_id: Vector2(p.pos) for p in hm.players}
    step([host, b, c], 60 * 5)
    for g in (b, c):
        pid = g.online_client.player_id
        hp = next(p for p in hm.players if p.net_id == pid)
        assert g.match.local_player.net_id == pid
        assert hp.shots > 0, "el host no recibe disparos del cliente"
        assert hp.pos.distance_to(start[pid]) > 40 or hp.deaths > 0, "el cliente no se mueve en el host"
        assert hp.pos.distance_to(g.match.local_player.pos) < 120 or hp.dead
        assert g.match.local_player.protect < 1.0, "estado fantasma: la protección nunca baja"
    close_all(host, b, c)


def test_nickname_change_in_lobby_and_settings_visible():
    host, (c,) = room(1)
    host.online_modifiers["zombies"] = True
    host.push_lobby_settings()
    c.set_online_nickname("NuevoNombre")
    step([host, c], 40)
    assert "NuevoNombre" in [p["nickname"] for p in host.online_host.lobby_list()]
    assert "NuevoNombre" in [p["nickname"] for p in c.online_client.lobby]
    assert c.online_client.settings["modifiers"]["zombies"] is True
    host.start_online_host_match()
    step([host, c], 30)
    assert any(p.name == "NuevoNombre" for p in host.match.players)
    close_all(host, c)


def test_hello_resend_does_not_duplicate_player():
    host = GameHost(0, 10)
    client = GameClient()
    client.connect(f"127.0.0.1:{host.port}", "Uno")
    for _ in range(3):
        client._send_hello()        # como si los WELCOME se hubieran perdido
    end = time.monotonic() + 1
    while time.monotonic() < end and not client.connected:
        host.poll()
        client.poll()
        time.sleep(0.01)
    host.poll()
    assert client.connected and len(host.players) == 2
    host.close()
    client.close()


def test_source_port_change_keeps_player():
    host = GameHost(0, 10)
    client = GameClient()
    client.connect(f"127.0.0.1:{host.port}", "Movil")
    for _ in range(50):
        host.poll()
        client.poll()
        time.sleep(0.005)
    assert client.connected
    pid = client.player_id
    # el túnel cambia el puerto de origen: nuevo socket, mismas credenciales
    client.sock.close()
    from network import _make_socket
    client.sock = _make_socket(None)
    client.send_input({"x": 1.0, "y": 2.0, "c": [0] * 6})
    time.sleep(0.02)
    host.poll()
    assert pid in host.players and host.inputs[pid].get("x") == 1.0
    assert host.players[pid]["addr"][1] == client.sock.getsockname()[1]
    host.close()
    client.close()


def test_room_full_rejects_eleventh():
    host, clients = room(9)
    extra = make_game(50)
    extra.online_address = f"127.0.0.1:{host.online_host.port}"
    extra.join_online()
    step([host, extra] + clients, 40)
    assert len(host.online_host.players) == 10
    assert extra.online_client is None and "llena" in extra.msg[0].lower()
    close_all(host, *clients)


def test_ten_players_match_and_return_to_lobby():
    host, clients = room(9, mode="pvp")
    games = [host] + clients
    host.start_online_host_match()
    step(games, 60 * 4)
    hm = host.match
    assert len(hm.players) == 10
    assert all(c.state == "match" and len(c.match.players) == 10 for c in clients)
    assert all(p.shots > 0 for p in hm.players if not p.local)
    assert hm.net_sync.max_state_bytes <= MAX_PACKET
    hm.pvp_time = 0.5
    step(games, 60 * 4)
    assert host.state == "results" and all(c.state == "results" for c in clients)
    host.build_online_lobby()
    step(games, 20)
    host.start_online_host_match()
    step(games, 60)
    assert all(c.state == "match" for c in clients)
    close_all(host, *clients)


def test_state_packet_fits_with_long_names():
    host, clients = room(9, mode="pvp")
    for i, c in enumerate(clients):
        c.set_online_nickname(f"NombreMuyLargo{i:06d}")
    host.set_online_nickname("AnfitrionLargo123456")
    step([host] + clients, 30)
    host.start_online_host_match()
    step([host] + clients, 90)
    assert host.match.net_sync.max_state_bytes <= MAX_PACKET
    close_all(host, *clients)


def test_coop_upgrades_each_player_picks():
    host, clients = room(2, mode="coop_story")
    games = [host] + clients
    host.start_online_host_match()
    step(games, 60 * 7)
    hm = host.match
    hm.queue = []
    for e in list(hm.enemies):
        e.take_damage(99999, None, source="void")
    step(games, 60 * 3)
    assert hm.wave == 2, "la oleada siguiente no empezó tras elegir mejoras"
    assert all(len(p.upgrades) == 1 for p in hm.players)
    assert all(c.match.wave == 2 for c in clients)
    close_all(host, *clients)
