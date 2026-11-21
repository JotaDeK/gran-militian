"""Red UDP de Grand-Militia (protocolo v2).

Diseño pensado para túneles tipo playit.gg y conexiones por Internet:

* Cada cliente recibe un ``player_id`` y un ``token`` de sesión. Todos sus
  paquetes los llevan, así que si el túnel/NAT cambia el puerto de origen el
  host actualiza la dirección en lugar de perder al jugador.
* ``HELLO`` lleva un ``cid`` aleatorio: si se reenvía (porque el ``WELCOME`` se
  perdió) el host devuelve el mismo jugador en vez de crear un duplicado.
* ``START_MATCH`` se reenvía hasta que el cliente confirma con su ``mid``.
* ``LOBBY`` se difunde periódicamente (nombres, ping, ajustes del host).
* En Windows se desactiva ``SIO_UDP_CONNRESET``: sin esto un solo ICMP
  "puerto inalcanzable" hacía fallar ``recvfrom`` y se dejaban de leer entradas.
* Ningún datagrama supera ``MAX_PACKET`` bytes para evitar fragmentación IP,
  que los túneles suelen descartar.
"""
import json
import os
import socket
import time
import zlib

PROTOCOL = 2
MAGIC = b"GM2"
MAX_PACKET = 1200
TIMEOUT = 6.0            # segundos sin noticias antes de dar por perdido a un par
HEARTBEAT = 0.25
MAX_NICK = 20


def _encode(message):
    raw = json.dumps(message, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return MAGIC + zlib.compress(raw, 6)


def _decode(payload):
    if not payload.startswith(MAGIC):
        raise ValueError("paquete ajeno")
    data = json.loads(zlib.decompress(payload[len(MAGIC):]).decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("formato inválido")
    return data


def packet_size(message):
    return len(_encode(message))


def encode(message):
    return _encode(message)


def clean_nickname(nickname, fallback="Jugador"):
    text = "".join(ch for ch in str(nickname or "") if ch.isprintable()).strip()
    return text[:MAX_NICK] or fallback


def _make_socket(bind_port=None):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    for opt in (socket.SO_RCVBUF, socket.SO_SNDBUF):
        try:
            sock.setsockopt(socket.SOL_SOCKET, opt, 1 << 20)
        except OSError:
            pass
    # Windows: un ICMP "port unreachable" hace que recvfrom lance WSAECONNRESET.
    if hasattr(socket, "SIO_UDP_CONNRESET"):
        try:
            sock.ioctl(socket.SIO_UDP_CONNRESET, False)
        except (OSError, ValueError, AttributeError):
            pass
    if bind_port is not None:
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            except OSError:
                pass
        sock.bind(("0.0.0.0", int(bind_port)))
    sock.setblocking(False)
    return sock


def _recv_all(sock, limit=4000):
    """Lee todos los datagramas pendientes tolerando errores transitorios."""
    out = []
    for _ in range(limit):
        try:
            payload, address = sock.recvfrom(65535)
        except (BlockingIOError, InterruptedError):
            break
        except (ConnectionResetError, ConnectionRefusedError, ConnectionAbortedError):
            continue
        except OSError:
            break
        out.append((payload, address))
    return out


class GameHost:
    def __init__(self, port=5555, max_players=10):
        self.max_players = min(10, max(1, int(max_players)))
        self.sock = _make_socket(int(port))
        self.port = self.sock.getsockname()[1]
        self.session = os.urandom(4).hex()
        now = time.monotonic()
        self.players = {
            0: {"id": 0, "nickname": "Host", "is_host": True, "last_seen": now, "ping": 0,
                "addr": None, "token": None, "cid": None}
        }
        self.next_id = 1
        self.inputs = {}              # pid -> último INPUT recibido (dict)
        self.input_seq = {}           # pid -> último seq aceptado
        self.state = "LOBBY"
        self.match_id = 0
        self.mode = "arena_online"
        self.duration = 300
        self.modifiers = {}
        self.settings = {}
        self.map_id = 0
        self.acked = set()            # pids que confirmaron el match_id actual
        self.joined, self.left = [], []
        self.last_lobby = 0.0
        self.last_start_resend = 0.0
        self.last_snapshot = 0.0
        self.bytes_out = 0
        self.closed = False

    # ------------------------------------------------------------ utilidades
    @property
    def addresses(self):
        return {pid: p["addr"] for pid, p in self.players.items() if p["addr"] is not None}

    def remote_ids(self):
        return [pid for pid, p in self.players.items() if pid != 0]

    def _send(self, address, message):
        if address is None or self.closed:
            return
        try:
            data = _encode(message)
            self.sock.sendto(data, address)
            self.bytes_out += len(data)
        except OSError:
            pass

    def send_to(self, pid, message):
        p = self.players.get(pid)
        if p:
            self._send(p["addr"], message)

    def send_raw(self, pid, data):
        p = self.players.get(pid)
        if p is None or p["addr"] is None or self.closed:
            return
        try:
            self.sock.sendto(data, p["addr"])
            self.bytes_out += len(data)
        except OSError:
            pass

    def broadcast(self, message):
        data = _encode(message)
        for p in self.players.values():
            if p["addr"] is None:
                continue
            try:
                self.sock.sendto(data, p["addr"])
                self.bytes_out += len(data)
            except OSError:
                pass

    def set_host_nickname(self, nickname):
        self.players[0]["nickname"] = clean_nickname(nickname, "Host")
        self.broadcast_lobby()

    def set_settings(self, settings):
        self.settings = dict(settings or {})
        self.broadcast_lobby()

    def lobby_list(self):
        return [
            {"id": p["id"], "nickname": p["nickname"], "is_host": p["is_host"], "ping": int(p.get("ping", 0))}
            for p in sorted(self.players.values(), key=lambda x: x["id"])
        ]

    def lobby_message(self):
        return {"type": "LOBBY", "players": self.lobby_list(), "state": self.state,
                "mid": self.match_id, "settings": self.settings, "sid": self.session}

    def broadcast_lobby(self):
        self.last_lobby = time.monotonic()
        self.broadcast(self.lobby_message())

    def start_message(self):
        return {"type": "START_MATCH", "mid": self.match_id, "map_id": self.map_id, "mode": self.mode,
                "duration": self.duration, "modifiers": self.modifiers, "players": self.lobby_list(),
                "sid": self.session}

    def start_match(self, map_id=0, mode="arena_online", duration=300, modifiers=None):
        if self.state == "PLAYING":
            return
        self.state = "PLAYING"
        self.match_id += 1
        self.map_id = int(map_id)
        self.mode = mode
        self.duration = int(duration)
        self.modifiers = dict(modifiers or {})
        self.acked = set()
        self.broadcast(self.start_message())
        self.last_start_resend = time.monotonic()

    def end_match(self):
        """Vuelve la sala al lobby (al terminar una partida)."""
        self.state = "LOBBY"
        self.broadcast_lobby()

    def send_snapshot(self, match_or_snapshot):
        """Compatibilidad: difunde un snapshot simple (usado por pruebas antiguas)."""
        now = time.monotonic()
        if now - self.last_snapshot < 1 / 30:
            return
        self.last_snapshot = now
        snap = match_or_snapshot if isinstance(match_or_snapshot, dict) else {}
        self.broadcast({"type": "STATE", "ht": round(now, 3), "snapshot": snap})

    def pop_events(self):
        joined, left = self.joined, self.left
        self.joined, self.left = [], []
        return joined, left

    def _find_by_cid(self, cid):
        for pid, p in self.players.items():
            if pid != 0 and p.get("cid") == cid:
                return pid
        return None

    def _auth(self, message, address):
        """Devuelve el pid si el paquete trae credenciales válidas y actualiza la dirección."""
        try:
            pid = int(message.get("pid", -1))
        except (TypeError, ValueError):
            return None
        p = self.players.get(pid)
        if pid == 0 or p is None or p["token"] != message.get("tok"):
            return None
        if p["addr"] != address:
            p["addr"] = address        # el túnel/NAT cambió el puerto: seguimos al jugador
        p["last_seen"] = time.monotonic()
        return pid

    def _welcome(self, pid):
        p = self.players[pid]
        self._send(p["addr"], {"type": "WELCOME", "player_id": pid, "tok": p["token"], "cid": p["cid"],
                               "players": self.lobby_list(), "state": self.state, "mid": self.match_id,
                               "settings": self.settings, "sid": self.session, "v": PROTOCOL})
        if self.state == "PLAYING":
            self._send(p["addr"], self.start_message())

    def remove_player(self, pid):
        if pid == 0 or pid not in self.players:
            return
        self.players.pop(pid, None)
        self.inputs.pop(pid, None)
        self.input_seq.pop(pid, None)
        self.acked.discard(pid)
        self.left.append(pid)
        self.broadcast_lobby()

    # ------------------------------------------------------------ bucle
    def poll(self):
        if self.closed:
            return
        now = time.monotonic()
        changed = False
        for payload, address in _recv_all(self.sock):
            try:
                message = _decode(payload)
            except Exception:
                continue
            try:
                changed = self._handle(message, address, now) or changed
            except (TypeError, ValueError, KeyError, AttributeError):
                continue


        # desconexiones por silencio
        for pid in [pid for pid, p in self.players.items() if pid != 0 and now - p["last_seen"] > TIMEOUT]:
            self.remove_player(pid)

        # START_MATCH fiable: reenviar a quien aún no confirmó
        if self.state == "PLAYING" and now - self.last_start_resend > 0.4:
            self.last_start_resend = now
            msg = None
            for pid, p in self.players.items():
                if pid != 0 and pid not in self.acked:
                    msg = msg or self.start_message()
                    self._send(p["addr"], msg)
        if changed or now - self.last_lobby > 1.0:
            self.broadcast_lobby()

    def _handle(self, message, address, now):
        changed = False
        kind = message.get("type")
        if kind == "HELLO":
            if int(message.get("v", 0)) != PROTOCOL:
                self._send(address, {"type": "REJECT", "reason": "Versión del juego distinta a la del host"})
                return changed
            cid = str(message.get("cid", ""))[:32]
            pid = self._find_by_cid(cid) if cid else None
            if pid is None:
                if len(self.players) >= self.max_players:
                    self._send(address, {"type": "REJECT", "reason": "Sala llena (10/10)"})
                    return changed
                pid = self.next_id
                self.next_id += 1
                self.players[pid] = {
                    "id": pid, "nickname": clean_nickname(message.get("nickname"), f"Jugador {pid}"),
                    "is_host": False, "last_seen": now, "ping": 0, "addr": address,
                    "token": os.urandom(6).hex(), "cid": cid,
                }
                self.inputs[pid] = {}
                self.joined.append(pid)
                changed = True
            p = self.players[pid]
            p["addr"] = address
            p["last_seen"] = now
            self._welcome(pid)
            return changed
        pid = self._auth(message, address)
        if pid is None:
            return changed
        p = self.players[pid]
        if kind == "HEARTBEAT":
            nick = message.get("nick")
            if nick is not None:
                nick = clean_nickname(nick, p["nickname"])
                if nick != p["nickname"]:
                    p["nickname"] = nick
                    changed = True
            p["ping"] = int(message.get("rtt", p.get("ping", 0)))
            self._send(address, {"type": "PONG", "ts": message.get("ts"), "sid": self.session})
        elif kind == "NICK":
            nick = clean_nickname(message.get("nick"), p["nickname"])
            if nick != p["nickname"]:
                p["nickname"] = nick
                changed = True
        elif kind == "INPUT":
            seq = int(message.get("seq", 0))
            if seq > self.input_seq.get(pid, -1):
                self.input_seq[pid] = seq
                self.inputs[pid] = message
            if int(message.get("mid", -1)) == self.match_id:
                self.acked.add(pid)
        elif kind == "ACK":
            if int(message.get("mid", -1)) == self.match_id:
                self.acked.add(pid)
        elif kind == "BYE":
            self.remove_player(pid)
        return changed

    def addresses_to_id(self, address):
        for pid, p in self.players.items():
            if p["addr"] == address:
                return pid
        return None

    def close(self):
        if self.closed:
            return
        for _ in range(3):
            self.broadcast({"type": "CLOSED", "sid": self.session})
        self.closed = True
        try:
            self.sock.close()
        except Exception:
            pass


class GameClient:
    def __init__(self):
        self.sock = _make_socket(None)
        self.server = None
        self.connected = False
        self.player_id = None
        self.token = None
        self.session = None
        self.cid = os.urandom(6).hex()
        self.lobby = []
        self.settings = {}
        self.state = "DISCONNECTED"
        self.reason = ""
        self.map_id = 0
        self.mode = "arena_online"
        self.duration = 300
        self.modifiers = {}
        self.match_id = 0
        self.host_state = "LOBBY"
        self.last_snapshot = None
        self.inbox = []               # mensajes de partida para netsync
        self.last_heartbeat = 0.0
        self.last_hello = 0.0
        self.connect_started = 0.0
        self.last_recv = 0.0
        self.rtt = 0.0
        self.seq = 0
        self.nickname = "Jugador"
        self.bytes_in = 0

    def resolve(self, host_address):
        value = str(host_address).strip()
        for prefix in ("udp://", "http://", "https://"):
            if value.lower().startswith(prefix):
                value = value[len(prefix):]
        value = value.strip().strip("/")
        if not value:
            raise ValueError("Escribe la dirección del host")
        if value.count(":") == 1:
            host, port_text = value.rsplit(":", 1)
            try:
                port = int(port_text)
            except ValueError:
                raise ValueError("Puerto inválido")
        else:
            host, port = value, 5555
        infos = socket.getaddrinfo(host.strip(), port, socket.AF_INET, socket.SOCK_DGRAM)
        if not infos:
            raise socket.gaierror("No se pudo resolver la dirección")
        return infos[0][4]

    def connect(self, host_address, nickname="Jugador"):
        self.server = self.resolve(host_address)
        self.nickname = clean_nickname(nickname)
        self.state = "CONNECTING"
        self.connect_started = time.monotonic()
        self.last_hello = 0
        self._send_hello()

    def _raw_send(self, message):
        if self.server is None:
            return
        try:
            self.sock.sendto(_encode(message), self.server)
        except OSError:
            pass

    def _send_hello(self):
        self._raw_send({"type": "HELLO", "nickname": self.nickname, "cid": self.cid, "v": PROTOCOL})
        self.last_hello = time.monotonic()

    def _auth_send(self, message):
        if not self.connected:
            return
        message["pid"] = self.player_id
        message["tok"] = self.token
        self._raw_send(message)

    def set_nickname(self, nickname):
        self.nickname = clean_nickname(nickname)
        self._auth_send({"type": "NICK", "nick": self.nickname})

    def send_input(self, inp):
        """Envía el estado de control. ``inp`` es un dict (ver netsync)."""
        if not self.connected or self.server is None:
            return
        self.seq += 1
        message = dict(inp)
        message["type"] = "INPUT"
        message["seq"] = self.seq
        message["mid"] = self.match_id
        self._auth_send(message)

    def poll(self):
        now = time.monotonic()
        if self.state in ("REJECTED", "CLOSED", "LOST", "TIMEOUT", "DISCONNECTED"):
            return
        if self.connected and now - self.last_heartbeat >= HEARTBEAT:
            self._auth_send({"type": "HEARTBEAT", "nick": self.nickname, "ts": round(now, 4),
                             "rtt": int(self.rtt * 1000)})
            self.last_heartbeat = now
        if not self.connected:
            if now - self.connect_started > 10.0:
                self.state = "TIMEOUT"
                self.reason = "El host no responde. Revisa la dirección, el puerto y el túnel."
                return
            if now - self.last_hello >= 0.5:
                self._send_hello()

        for payload, address in _recv_all(self.sock):
            try:
                message = _decode(payload)
            except Exception:
                continue
            self.bytes_in += len(payload)
            try:
                self._handle(message, address, now)
            except (TypeError, ValueError, KeyError, AttributeError):
                continue

        if self.connected and now - self.last_recv > TIMEOUT:
            self.state = "LOST"
            self.reason = "Se perdió la conexión con el host"
            self.connected = False

    def _handle(self, message, address, now):
        kind = message.get("type")
        sid = message.get("sid")
        if address != self.server:
            # sólo aceptamos tráfico de otra dirección si es de nuestra sesión
            if not (self.session and sid == self.session):
                if not (kind == "WELCOME" and message.get("cid") == self.cid):
                    return
        if self.session and sid and sid != self.session and kind != "WELCOME":
            return
        self.last_recv = now
        if kind == "WELCOME":
            if message.get("cid") != self.cid:
                return
            self.connected = True
            self.player_id = int(message["player_id"])
            self.token = message.get("tok")
            self.session = message.get("sid")
            self.lobby = message.get("players", [])
            self.settings = message.get("settings", {}) or {}
            self.host_state = message.get("state", "LOBBY")
            if self.state in ("CONNECTING", "DISCONNECTED"):
                self.state = "LOBBY"
        elif kind == "LOBBY":
            self.lobby = message.get("players", self.lobby)
            self.settings = message.get("settings", self.settings) or {}
            self.host_state = message.get("state", self.host_state)
            if (self.host_state == "LOBBY" and self.state == "PLAYING"
                    and int(message.get("mid", 0)) >= self.match_id):
                self.state = "LOBBY"
        elif kind == "START_MATCH":
            if not self.connected:
                return          # el WELCOME se perdió: el HELLO reenviado traerá ambos
            mid = int(message.get("mid", 0))
            self._auth_send({"type": "ACK", "mid": mid})
            if mid != self.match_id or self.state != "PLAYING":
                if mid < self.match_id:
                    return
                self.match_id = mid
                self.map_id = int(message.get("map_id", 0))
                self.mode = message.get("mode", "arena_online")
                self.duration = int(message.get("duration", 300))
                self.modifiers = message.get("modifiers", {}) or {}
                self.lobby = message.get("players", self.lobby)
                self.inbox = []
                self.state = "PLAYING"
        elif kind in ("STATE", "WORLD", "BUL", "TILES"):
            if kind == "STATE":
                self.last_snapshot = message.get("snapshot", message)
            if self.state == "PLAYING":
                self.inbox.append(message)
                if len(self.inbox) > 400:
                    del self.inbox[:-200]
        elif kind == "PONG":
            try:
                sample = now - float(message.get("ts"))
                if 0 <= sample < 5:
                    self.rtt = sample if self.rtt == 0 else self.rtt * 0.8 + sample * 0.2
            except (TypeError, ValueError):
                pass
        elif kind == "REJECT":
            self.state = "REJECTED"
            self.reason = str(message.get("reason", "Rechazado por el host"))
        elif kind == "CLOSED":
            self.state = "CLOSED"
            self.reason = "El host cerró la sala"
            self.connected = False


    def pop_inbox(self):
        box, self.inbox = self.inbox, []
        return box

    def leave(self):
        if self.connected:
            for _ in range(3):
                self._auth_send({"type": "BYE"})
        self.connected = False
        self.state = "DISCONNECTED"

    def close(self):
        self.leave()
        try:
            self.sock.close()
        except Exception:
            pass
