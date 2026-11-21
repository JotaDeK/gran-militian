import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from network import GameClient, GameHost, _decode, _encode  # noqa: E402


def _pump(host, clients, seconds=2.0, until=None):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        host.poll()
        for c in clients:
            c.poll()
        time.sleep(0.01)
        if until and until():
            return True
    return until() if until else True


def test_encode_roundtrip():
    msg = {"type": "STATE", "ñ": [1, 2.5, "acción"]}
    assert _decode(_encode(msg)) == msg


def test_host_and_two_clients_lobby_input_state():
    host = GameHost(0, 10)
    host.set_host_nickname("Anfitrion")
    clients = [GameClient(), GameClient()]
    address = f"127.0.0.1:{host.port}"
    for i, client in enumerate(clients, 1):
        client.connect(address, f"Jugador{i}")
    assert _pump(host, clients, until=lambda: all(c.connected for c in clients))
    assert len(host.lobby_list()) == 3
    assert all(c.token for c in clients)

    host.start_match(0, "pvp", 300, {"zombies": True})
    assert _pump(host, clients, until=lambda: all(c.state == "PLAYING" for c in clients))
    assert all(c.modifiers.get("zombies") for c in clients)
    for client in clients:
        client.send_input({"x": 100.0, "y": 200.0, "c": [1, 0, 0, 0, 0, 0], "aim": 0.5, "fi": True})
    _pump(host, clients, 0.3)
    for client in clients:
        assert host.inputs[client.player_id]["x"] == 100.0
        assert client.player_id in host.acked
    host.close()
    for client in clients:
        client.close()


def test_client_detects_host_closed():
    host = GameHost(0, 10)
    client = GameClient()
    client.connect(f"127.0.0.1:{host.port}", "X")
    assert _pump(host, [client], until=lambda: client.connected)
    host.close()
    end = time.monotonic() + 1
    while time.monotonic() < end and client.state != "CLOSED":
        client.poll()
        time.sleep(0.01)
    assert client.state == "CLOSED"
    client.close()


def test_bye_removes_player_immediately():
    host = GameHost(0, 10)
    client = GameClient()
    client.connect(f"127.0.0.1:{host.port}", "X")
    assert _pump(host, [client], until=lambda: client.connected)
    pid = client.player_id
    client.leave()
    _pump(host, [], 0.2)
    assert pid not in host.players
    assert pid in host.pop_events()[1]
    host.close()
    client.close()
