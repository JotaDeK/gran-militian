"""red udp compacta para salas multijugador de grand-militia."""
import json
import socket
import time
import zlib


def _encode(message):
    raw = json.dumps(message, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return zlib.compress(raw)


def _decode(payload):
    return json.loads(zlib.decompress(payload).decode("utf-8"))


class GameHost:
    def __init__(self, port=5555, max_players=10):
        self.port = int(port)
        self.max_players = min(10, max(1, int(max_players)))
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("0.0.0.0", self.port))
        self.sock.setblocking(False)
        if self.port == 0:
            self.port = self.sock.getsockname()[1]
        self.players = {
            0: {"id": 0, "nickname": "Host", "is_host": True, "last_seen": time.monotonic()}
        }
        self.next_id = 1
        self.addresses = {}
        self.inputs = {}
        self.state = "LOBBY"
        self.map_id = 0
        self.last_snapshot = 0.0

    def set_host_nickname(self, nickname):
        self.players[0]["nickname"] = str(nickname or "Host")[:20]
        self.broadcast_lobby()

    def _send(self, address, message):
        try:
            self.sock.sendto(_encode(message), address)
        except OSError:
            pass

    def lobby_list(self):
        return [
            {"id": p["id"], "nickname": p["nickname"], "is_host": p["is_host"]}
            for p in sorted(self.players.values(), key=lambda x: x["id"])
        ]

    def broadcast_lobby(self):
        message = {"type": "LOBBY", "players": self.lobby_list()}
        for address in self.addresses.values():
            self._send(address, message)

    def start_match(self, map_id=0, mode="arena_online", duration=300, modifiers=None):
        if self.state == "PLAYING":
            return
        self.state = "PLAYING"
        self.map_id = int(map_id)
        self.mode = mode
        self.duration = int(duration)
        self.modifiers = modifiers or {}
        message = {"type": "START_MATCH", "map_id": self.map_id, "mode": mode,
                   "duration": self.duration, "modifiers": self.modifiers,
                   "players": self.lobby_list()}
        for address in self.addresses.values():
            self._send(address, message)

    def send_snapshot(self, match_or_snapshot):
        now = time.monotonic()
        if now - self.last_snapshot < 1 / 30:
            return
        self.last_snapshot = now
        snapshot = match_or_snapshot if isinstance(match_or_snapshot, dict) else match_or_snapshot.build_snapshot()
        message = {"type": "STATE", "t": round(now, 3), "snapshot": snapshot}
        for address in self.addresses.values():
            self._send(address, message)

    def poll(self):
        while True:
            try:
                payload, address = self.sock.recvfrom(65535)
            except BlockingIOError:
                break
            except OSError:
                break
            try:
                message = _decode(payload)
            except Exception:
                continue
            kind = message.get("type")
            if kind in ("HELLO", "HEARTBEAT"):
                player_id = self.addresses_to_id(address)
                if kind == "HELLO" and player_id is None:
                    if len(self.players) >= self.max_players:
                        self._send(address, {"type": "REJECT", "reason": "Sala llena"})
                        continue
                    player_id = self.next_id
                    self.next_id += 1
                    nickname = str(message.get("nickname", f"Jugador {player_id}"))[:20]
                    self.players[player_id] = {
                        "id": player_id, "nickname": nickname, "is_host": False,
                        "last_seen": time.monotonic(),
                    }
                    self.addresses[player_id] = address
                    self.inputs[player_id] = {}
                    self._send(address, {
                        "type": "WELCOME", "player_id": player_id,
                        "players": self.lobby_list(),
                    })
                    self.broadcast_lobby()
            if kind == "HEARTBEAT":
                pid = self.addresses_to_id(address)
                if pid is not None:
                    self.players[pid]["last_seen"] = time.monotonic()
            elif kind == "INPUT":
                pid = self.addresses_to_id(address)
                if pid is not None:
                    self.players[pid]["last_seen"] = time.monotonic()
                    self.inputs[pid] = message.get("input", {})

        now = time.monotonic()
        disconnected = [
            pid for pid, player in self.players.items()
            if pid != 0 and now - player["last_seen"] > 5.0
        ]
        for pid in disconnected:
            address = self.addresses.pop(pid, None)
            self.players.pop(pid, None)
            self.inputs.pop(pid, None)
        if disconnected:
            self.broadcast_lobby()

    def addresses_to_id(self, address):
        for pid, addr in self.addresses.items():
            if addr == address:
                return pid
        return None

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass


class GameClient:
    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setblocking(False)
        self.server = None
        self.connected = False
        self.player_id = None
        self.lobby = []
        self.state = "DISCONNECTED"
        self.map_id = 0
        self.mode = "arena_online"
        self.duration = 300
        self.modifiers = {}
        self.last_snapshot = None
        self.last_heartbeat = 0.0
        self.last_hello = 0.0
        self.nickname = "Jugador"

    def resolve(self, host_address):
        value = str(host_address).strip()
        if ":" in value:
            host, port_text = value.rsplit(":", 1)
            port = int(port_text)
        else:
            host, port = value, 5555
        infos = socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_DGRAM)
        if not infos:
            raise socket.gaierror("No se pudo resolver la dirección")
        return infos[0][4]

    def connect(self, host_address, nickname="Jugador"):
        self.server = self.resolve(host_address)
        self.nickname = str(nickname or "Jugador")[:20]
        self.state = "CONNECTING"
        self.last_hello = 0
        self._send_hello()

    def _send_hello(self):
        if self.server:
            try:
                self.sock.sendto(_encode({"type": "HELLO", "nickname": self.nickname}), self.server)
            except OSError:
                pass
        self.last_hello = time.monotonic()

    def send_input(self, inp):
        if not self.connected or self.server is None:
            return
        try:
            self.sock.sendto(_encode({"type": "INPUT", "input": inp}), self.server)
        except OSError:
            pass

    def poll(self):
        now = time.monotonic()
        if self.server and now - self.last_heartbeat >= 0.5:
            try:
                self.sock.sendto(_encode({"type": "HEARTBEAT"}), self.server)
            except OSError:
                pass
            self.last_heartbeat = now
        if not self.connected and now - self.last_hello >= 1.0:
            self._send_hello()

        while True:
            try:
                payload, address = self.sock.recvfrom(65535)
            except BlockingIOError:
                break
            except OSError:
                break
            if address != self.server:
                continue
            try:
                message = _decode(payload)
            except Exception:
                continue
            kind = message.get("type")
            if kind == "WELCOME":
                self.connected = True
                self.player_id = int(message["player_id"])
                self.state = "LOBBY"
                self.lobby = message.get("players", [])
            elif kind == "LOBBY":
                self.lobby = message.get("players", [])
            elif kind == "START_MATCH":
                self.map_id = int(message.get("map_id", 0))
                self.mode = message.get("mode", "arena_online")
                self.duration = int(message.get("duration", 300))
                self.modifiers = message.get("modifiers", {})
                self.lobby = message.get("players", self.lobby)
                self.state = "PLAYING"
            elif kind == "STATE":
                self.last_snapshot = message.get("snapshot")
            elif kind == "REJECT":
                self.state = "REJECTED"

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass
