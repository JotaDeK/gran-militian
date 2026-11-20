import time
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from network import GameHost, GameClient


def _wait(callback, timeout=2.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        callback()
        time.sleep(0.01)
        if getattr(callback, "_done", False):
            return


def test_host_and_two_clients_lobby_input_state():
    host = GameHost(0, 10)
    host.set_host_nickname("Anfitrion")
    clients = [
        GameClient(),
        GameClient(),
    ]
    address = f"127.0.0.1:{host.port}"

    for i, client in enumerate(clients, 1):
        client.connect(address, f"Jugador{i}")

    end = time.monotonic() + 2
    while time.monotonic() < end:
        host.poll()
        for client in clients:
            client.poll()
        time.sleep(0.01)
        if all(client.connected for client in clients):
            break

    assert all(client.connected for client in clients)
    assert len(host.lobby_list()) == 3

    host.start_match(2)
    for client in clients:
        client.send_input({
            "move": 1.0, "jump": True, "jet": False, "crouch": False,
            "aim_angle": 0.5, "fire": True, "grenade": False,
            "reload": False, "swap": False, "melee": False,
        })

    end = time.monotonic() + 2
    state_seen = False
    while time.monotonic() < end:
        host.poll()
        host.send_snapshot({"p": [[0, 100, 800, 100, "ak47", 0, "idle", 0, 0, False, 0]],
                            "b": [], "t": 1.0})
        for client in clients:
            client.poll()
            if client.last_snapshot is not None:
                state_seen = True
        time.sleep(0.02)
        if state_seen:
            break

    assert state_seen
    assert all(client.state == "PLAYING" for client in clients)

    host.close()
    for client in clients:
        client.close()
