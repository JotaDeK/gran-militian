"""Sincronización de partidas online.

Modelo:

* **Host autoritativo** para daño, vida, muertes, reapariciones, armas, ítems,
  enemigos, oleadas y reglas.
* **Movimiento predicho por el cliente**: cada cliente simula la física de su
  propio soldado al instante (sin esperar al host) y envía posición/velocidad.
  El host la acepta y aplica empujones (explosiones, retroceso) devolviéndolos
  como impulsos. Con un túnel tipo playit.gg (50-150 ms) el control se siente
  inmediato.
* **Interpolación**: el resto de jugadores, enemigos y balas se dibujan con un
  pequeño retardo (≈100 ms) interpolando entre snapshots, así no saltan aunque
  lleguen paquetes con jitter o se pierda alguno.
* **Eventos**: explosiones, sangre, textos, sonidos y anuncios viajan como
  eventos con id; se envían dos veces y el cliente descarta repetidos.
"""
import math
import random
import time

from pygame.math import Vector2

from input_handler import InputState
from network import MAX_PACKET, encode
from settings import RUN_SPEED

SPRITES = ["bullet", "bullet_enemy", "pellet", "rocket", "flame"]
SPRITE_CODE = {name: i for i, name in enumerate(SPRITES)}

F_DEAD, F_GROUND, F_CROUCH, F_JET, F_ELIM, F_RELOAD, F_MELEE, F_INVIS, F_NITRO, F_FLASH, F_PROTECT = (
    1, 2, 4, 8, 32, 64, 128, 256, 512, 1024, 2048)

PRESS_KEYS = ("fire_pressed", "grenade", "reload", "swap", "pickup", "melee")
SFX_SKIP = {"land", "beep", "go", "explosion"}
FX_RECORDED = ("explosion", "blood", "text", "ring", "pickup", "spark")


def _r(v, n=1):
    return round(float(v), n)


def _vec(v):
    return [_r(v[0]), _r(v[1])]


def _col(c):
    return [int(x) for x in c] if c is not None else None


def lerp_angle(a, b, k):
    d = (b - a + math.pi) % (2 * math.pi) - math.pi
    return a + d * k


# ====================================================================== host
class RecordingFX:
    """Envuelve el sistema de partículas del host y registra efectos para los clientes."""

    def __init__(self, fx, match):
        self._fx = fx
        self._match = match

    def __getattr__(self, name):
        attr = getattr(self._fx, name)
        if name not in FX_RECORDED:
            return attr

        def wrapper(*args, **kwargs):
            try:
                self._match.net_event("fx", [name, _jsonable(args), _jsonable(kwargs)])
            except Exception:
                pass
            return attr(*args, **kwargs)
        return wrapper


def _jsonable(value):
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, Vector2):
        return [_r(value.x), _r(value.y)]
    if isinstance(value, float):
        return round(value, 2)
    if isinstance(value, (int, str, bool)) or value is None:
        return value
    return None


class RemoteDevice:
    """Dispositivo del host que representa a un jugador remoto."""
    uses_mouse = False

    def __init__(self):
        self.msg = {}
        self.recv_t = 0.0
        self.counts = [0] * len(PRESS_KEYS)
        self.pending = [0] * len(PRESS_KEYS)
        self.last_up = 0

    def set_input(self, msg):
        if not msg or msg is self.msg:
            return
        self.msg = msg
        self.recv_t = time.monotonic()
        c = msg.get("c")
        if isinstance(c, list) and len(c) == len(PRESS_KEYS):
            for i, value in enumerate(c):
                try:
                    value = int(value)
                except (TypeError, ValueError):
                    continue
                if value > self.counts[i]:
                    self.pending[i] = min(3, self.pending[i] + value - self.counts[i])
                    self.counts[i] = value

    def _take(self, i):
        if self.pending[i] > 0:
            self.pending[i] -= 1
            return True
        return False

    def poll(self, dt):
        s = InputState()
        m = self.msg
        try:
            s.move = max(-1.0, min(1.0, float(m.get("mv", 0.0))))
            s.jet = bool(m.get("jt", False))
            s.fire = bool(m.get("fi", False))
            aim = float(m.get("aim", 0.0))
            s.aim_angle = aim if math.isfinite(aim) else 0.0
        except (TypeError, ValueError):
            pass
        for i, key in enumerate(PRESS_KEYS):
            setattr(s, key, self._take(i))
        s.motion = None
        if "x" in m:
            try:
                vals = [float(m["x"]), float(m["y"]), float(m.get("vx", 0)), float(m.get("vy", 0))]
                if all(math.isfinite(v) for v in vals):
                    s.motion = (*vals, int(m.get("f", 0)), time.monotonic() - self.recv_t, int(m.get("ss", -1)))
            except (TypeError, ValueError):
                s.motion = None
        s.crouch = bool(s.motion and s.motion[4] & F_CROUCH)
        return s

    def upgrade_pick(self):
        up = self.msg.get("up")
        if isinstance(up, list) and len(up) == 2:
            try:
                seq, idx = int(up[0]), int(up[1])
            except (TypeError, ValueError):
                return None
            if seq > self.last_up:
                self.last_up = seq
                return idx
        return None


def player_flags(p):
    f = 0
    if p.dead:
        f |= F_DEAD
    if p.grounded:
        f |= F_GROUND
    if p.crouch:
        f |= F_CROUCH
    if p.jetting:
        f |= F_JET
    if getattr(p, "eliminated", False):
        f |= F_ELIM
    if p.weapon and p.weapon.reloading:
        f |= F_RELOAD
    if p.melee_t > 0:
        f |= F_MELEE
    if p.invis_t > 0:
        f |= F_INVIS
    if p.nitro_t > 0:
        f |= F_NITRO
    if p.flash > 0:
        f |= F_FLASH
    if p.protect > 0:
        f |= F_PROTECT
    return f


class HostSync:
    """Construye y envía snapshots desde el host."""

    def __init__(self, match):
        self.match = match
        self.events = []          # [id, ht, kind, data, sent]
        self.next_event = 1
        self.next_item = 1
        self.next_enemy = 1
        self.last_send = 0.0
        self.last_tiles = 0.0
        self.knock_seq = {}
        self.knock_log = {}
        self.max_state_bytes = 0

    # ---- ids estables
    def _item_id(self, it):
        if not hasattr(it, "net_id"):
            it.net_id = self.next_item
            self.next_item += 1
        return it.net_id

    def enemy_id(self, e):
        if getattr(e, "net_id", None) is None:
            e.net_id = self.next_enemy
            self.next_enemy += 1
        return e.net_id

    # ---- eventos
    def collect_events(self, ht):
        m = self.match
        for kind, data in m.net_events:
            self.events.append([self.next_event, round(ht, 3), kind, data, 0])
            self.next_event += 1
        m.net_events = []
        if len(self.events) > 160:
            self.events = self.events[-160:]

    def _event_rows(self):
        rows = [[e[0], e[1], e[2], e[3]] for e in self.events if e[4] < 2][:70]
        return rows

    def _mark_sent(self, rows):
        ids = {r[0] for r in rows}
        for e in self.events:
            if e[0] in ids:
                e[4] += 1
        self.events = [e for e in self.events if e[4] < 2]

    # ---- filas
    def player_row(self, p):
        w = p.weapon.d.key if p.weapon else "pistol"
        return [p.net_id, p.name, _r(p.pos.x), _r(p.pos.y), _r(p.vel.x, 0), _r(p.vel.y, 0), _r(p.aim, 3),
                _r(p.hp), int(p.max_hp), w, player_flags(p), int(p.kills), int(p.deaths), int(p.score),
                _r(max(0.0, p.respawn_t)), _r(p.protect), int(p.shots), int(p.spawn_seq),
                -1 if p.lives is None else int(p.lives), _r(p.shield, 0)]

    def enemy_row(self, e):
        w = e.weapon.d.key if e.weapon else "pistol"
        return [self.enemy_id(e), e.kind, _r(e.pos.x), _r(e.pos.y), _r(e.vel.x, 0), _r(e.vel.y, 0), _r(e.aim, 3),
                _r(e.hp), int(e.max_hp), w, player_flags(e), int(e.shots), int(e.team), e.name]

    def me(self, p):
        w = p.weapon
        nid = p.net_id
        k = getattr(p, "net_knock", None)
        log = self.knock_log.setdefault(nid, [])
        if k is not None and k.length_squared() > 1:
            self.knock_seq[nid] = self.knock_seq.get(nid, 0) + 1
            log.append([self.knock_seq[nid], _r(k.x, 0), _r(k.y, 0)])
            del log[:-4]
            p.net_knock = Vector2()
        out = {
            "g": int(p.grenades), "mg": int(p.max_grenades), "mf": _r(p.max_fuel, 0),
            "nt": _r(p.nitro_t), "iv": _r(p.invis_t), "kn": log, "cur": p.cur,
            "ws": [x.d.key if x else None for x in p.weapons],
            "ups": list(p.upgrades),
        }
        if w:
            out.update(a=int(w.ammo), r=int(w.reserve), rp=_r(w.reload_progress, 2), mag=int(w.mag_cap()))
        choices = self.match.upgrade_pending.get(nid) if self.match.upgrade_pending else None
        out["up"] = choices
        return out

    def meta(self):
        m = self.match
        winner = getattr(m.winner, "net_id", -1) if m.winner is not None else -1
        boss = self.enemy_id(m.boss) if m.boss is not None and not m.boss.dead else -1
        meta = {"ph": m.phase, "pt": _r(m.phase_t, 2), "w": m.wave, "pvp": _r(m.pvp_time),
                "t": _r(m.t, 2), "ov": m.over, "vi": m.victory, "wi": winner, "bo": boss,
                "q": len(m.queue), "upt": _r(m.upgrade_deadline)}
        if m.over and m.result:
            # resultados definitivos calculados por el host (precisión, puntos, XP)
            meta["res"] = [[r["net_id"], r["name"], r["kills"], r["deaths"], r["score"], round(r["acc"]), r["xp"]]
                           for r in m.result["players"]]
            meta["dur"] = _r(m.result["duration"])
        return meta

    # ---- envío
    def tick(self, host, force=False):
        m = self.match
        now = time.monotonic()
        clients = [pid for pid in host.remote_ids() if host.players[pid]["addr"] is not None]
        if len(clients) <= 4:
            rate = 24
        elif len(clients) <= 7:
            rate = 18
        else:
            rate = 12
        self.collect_events(now)
        if not force and now - self.last_send < 1.0 / rate:
            return
        self.last_send = now
        if not clients:
            self._mark_sent(self._event_rows())
            return
        ht = round(now, 3)
        rows = [self.player_row(p) for p in m.players]
        meta = self.meta()
        events = self._event_rows()
        by_id = {p.net_id: p for p in m.players}
        for pid in clients:
            p = by_id.get(pid)
            ev = events
            me = self.me(p) if p else None
            while True:
                data = encode({"type": "STATE", "sid": host.session, "ht": ht, "m": meta, "p": rows, "ev": ev,
                               "me": me})
                if len(data) <= MAX_PACKET or not ev:
                    break
                ev = ev[:len(ev) // 2]
            self.max_state_bytes = max(self.max_state_bytes, len(data))
            host.send_raw(pid, data)
        self._mark_sent(events)

        # mundo: enemigos, ítems, granadas, barriles
        enemies = [self.enemy_row(e) for e in m.enemies]
        items = [[self._item_id(it), it.kind, _r(it.pos.x), _r(it.pos.y), it.weapon or ""]
                 for it in m.items if not it.dead]
        grenades = [[_r(g.pos.x), _r(g.pos.y), _r(g.vel.x, 0), _r(g.vel.y, 0), _r(g.fuse, 2)]
                    for g in m.grenades if not g.dead]
        dead_barrels = [i for i, b in enumerate(m.all_barrels) if b.dead]
        chunk = 24
        parts = [enemies[i:i + chunk] for i in range(0, len(enemies), chunk)] or [[]]
        for k, part in enumerate(parts):
            msg = {"type": "WORLD", "sid": host.session, "ht": ht, "n": len(parts), "k": k, "e": part}
            if k == 0:
                msg.update(i=items, g=grenades, bd=dead_barrels)
            host.broadcast(msg)

        # balas en trozos pequeños
        bullets = []
        for b in m.bullets:
            if b.dead:
                continue
            owner = getattr(b.owner, "net_id", -1) if getattr(b.owner, "is_player", False) else -1
            bullets.append([_r(b.pos.x), _r(b.pos.y), _r(b.vel.x, 0), _r(b.vel.y, 0),
                            SPRITE_CODE.get(b.sprite if b.d.kind != "flame" else "flame", 0),
                            _r(b.d.life - b.life, 3), owner])
        bullets = bullets[-160:]
        chunk = 32
        parts = [bullets[i:i + chunk] for i in range(0, len(bullets), chunk)] or [[]]
        for k, part in enumerate(parts):
            host.broadcast({"type": "BUL", "sid": host.session, "ht": ht, "n": len(parts), "k": k, "b": part})

        if m.removed_tiles and now - self.last_tiles > 1.0:
            self.last_tiles = now
            tiles = m.removed_tiles
            for i in range(0, len(tiles), 120):
                host.broadcast({"type": "TILES", "sid": host.session, "r": tiles[i:i + 120]})


def apply_remote_inputs(match, host):
    """Pasa los últimos INPUT recibidos a los dispositivos remotos y procesa elecciones de mejora."""
    for pid, device in match.remote_devices.items():
        device.set_input(host.inputs.get(pid, {}))
        pick = device.upgrade_pick()
        if pick is not None:
            match.pick_upgrade_for(pid, pick)


# ==================================================================== cliente
class Track:
    """Búfer de estados con marca de tiempo del host para interpolar."""

    def __init__(self):
        self.buf = []

    def push(self, ht, row):
        if self.buf and ht <= self.buf[-1][0]:
            return
        self.buf.append((ht, row))
        if len(self.buf) > 24:
            del self.buf[:-24]

    def sample(self, rt, ix=2, iy=3, ivx=4, ivy=5, iaim=6):
        """Devuelve (x, y, vx, vy, aim, fila_discreta)."""
        b = self.buf
        if not b:
            return None
        if rt <= b[0][0]:
            r = b[0][1]
            return r[ix], r[iy], r[ivx], r[ivy], r[iaim], r
        for i in range(len(b) - 1, -1, -1):
            if b[i][0] <= rt:
                t0, r0 = b[i]
                if i + 1 < len(b):
                    t1, r1 = b[i + 1]
                    k = (rt - t0) / max(1e-4, t1 - t0)
                    tele = abs(r1[ix] - r0[ix]) + abs(r1[iy] - r0[iy]) > 300
                    if tele:
                        k = 0.0 if k < 0.5 else 1.0
                    x = r0[ix] + (r1[ix] - r0[ix]) * k
                    y = r0[iy] + (r1[iy] - r0[iy]) * k
                    vx = r0[ivx] + (r1[ivx] - r0[ivx]) * k
                    vy = r0[ivy] + (r1[ivy] - r0[ivy]) * k
                    aim = lerp_angle(r0[iaim], r1[iaim], k)
                    return x, y, vx, vy, aim, (r1 if k >= 1.0 else r0)
                ex = min(0.15, rt - t0)
                return r0[ix] + r0[ivx] * ex, r0[iy] + r0[ivy] * ex, r0[ivx], r0[ivy], r0[iaim], r0
        r = b[0][1]
        return r[ix], r[iy], r[ivx], r[ivy], r[iaim], r


class NetBullet:
    __slots__ = ("x", "y", "vx", "vy", "sprite", "born", "ht", "owner", "angle", "trail")

    def __init__(self, row, ht):
        self.x, self.y, self.vx, self.vy = row[0], row[1], row[2], row[3]
        self.sprite = SPRITES[row[4]] if 0 <= row[4] < len(SPRITES) else "bullet"
        self.born = ht - row[5]
        self.ht = ht
        self.owner = row[6]
        self.angle = math.degrees(math.atan2(-self.vy, self.vx))
        self.trail = 0.0


class NetGrenade:
    def __init__(self, row, ht):
        self.x, self.y, self.vx, self.vy, self.fuse = row
        self.ht = ht


class ClientSync:
    def __init__(self, match, client):
        self.match = match
        self.client = client
        self.offset = None
        self.interval = 1 / 30
        self.last_state_ht = 0.0
        self.p_tracks, self.e_tracks = {}, {}
        self.latest_p = {}
        self.world_ht = -1.0
        self.world_parts = {}
        self.enemy_rows = {}
        self.items_rows = []
        self.grenades = []
        self.dead_barrels = set()
        self.bul_ht = -1.0
        self.bul_parts = {}
        self.bullets = []
        self.event_seen = set()
        self.event_order = []
        self.event_queue = []
        self.meta = {}
        self.me = {}
        self.knock_seq = 0
        self.tiles = set()
        self.shots_seen = {}
        self.last_phase_int = None
        self.got_state = False
        self.upgrade_seq = 0
        self.upgrade_pick = None
        self.last_input_send = 0.0

    # ---- reloj
    def _clock(self, ht):
        now = time.monotonic()
        sample = ht - now
        if self.offset is None or sample > self.offset:
            self.offset = sample
        else:
            self.offset += (sample - self.offset) * 0.02

    def now_host(self):
        return time.monotonic() + (self.offset or 0.0)

    def render_time(self):
        delay = max(0.09, min(0.25, self.interval * 2.6))
        return self.now_host() - delay

    # ---- entrada de mensajes
    def ingest(self, messages):
        for msg in messages:
            kind = msg.get("type")
            try:
                ht = float(msg.get("ht", 0.0))
            except (TypeError, ValueError):
                continue
            try:
                if kind == "STATE":
                    self._state(msg, ht)
                elif kind == "WORLD":
                    self._world(msg, ht)
                elif kind == "BUL":
                    self._bul(msg, ht)
                elif kind == "TILES":
                    for t in msg.get("r", []):
                        self.tiles.add((int(t[0]), int(t[1])))
            except (TypeError, ValueError, IndexError, KeyError):
                continue

    def _state(self, msg, ht):
        if ht <= self.last_state_ht:
            return
        if self.last_state_ht > 0:
            gap = ht - self.last_state_ht
            if 0 < gap < 0.5:
                self.interval = self.interval * 0.9 + gap * 0.1
        self.last_state_ht = ht
        self._clock(ht)
        self.got_state = True
        self.meta = msg.get("m") or {}
        if msg.get("me"):
            self.me = msg["me"]
        rows = msg.get("p") or []
        self.latest_p = {int(r[0]): r for r in rows}
        for nid, r in self.latest_p.items():
            self.p_tracks.setdefault(nid, Track()).push(ht, r)
        for nid in list(self.p_tracks):
            if nid not in self.latest_p:
                del self.p_tracks[nid]
        for ev in msg.get("ev") or []:
            eid = ev[0]
            if eid in self.event_seen:
                continue
            self.event_seen.add(eid)
            self.event_order.append(eid)
            self.event_queue.append(ev)
        if len(self.event_order) > 800:
            for eid in self.event_order[:-400]:
                self.event_seen.discard(eid)
            self.event_order = self.event_order[-400:]

    def _world(self, msg, ht):
        if ht < self.world_ht:
            return
        if ht > self.world_ht:
            self.world_ht = ht
            self.world_parts = {}
        self.world_parts[int(msg.get("k", 0))] = msg.get("e") or []
        if "i" in msg:
            self.items_rows = msg.get("i") or []
            self.grenades = [NetGrenade(r, ht) for r in msg.get("g") or []]
            self.dead_barrels = set(msg.get("bd") or [])
        if len(self.world_parts) >= int(msg.get("n", 1)):
            rows = [r for k in sorted(self.world_parts) for r in self.world_parts[k]]
            self.enemy_rows = {int(r[0]): r for r in rows}
            for nid, r in self.enemy_rows.items():
                self.e_tracks.setdefault(nid, Track()).push(ht, r)
            for nid in list(self.e_tracks):
                if nid not in self.enemy_rows:
                    del self.e_tracks[nid]

    def _bul(self, msg, ht):
        if ht < self.bul_ht:
            return
        if ht > self.bul_ht:
            self.bul_ht = ht
            self.bul_parts = {}
        self.bul_parts[int(msg.get("k", 0))] = [NetBullet(r, ht) for r in msg.get("b") or []]
        if len(self.bul_parts) >= int(msg.get("n", 1)):
            self.bullets = [b for k in sorted(self.bul_parts) for b in self.bul_parts[k]]

    # ---- aplicar al mundo
    def update(self, dt):
        m = self.match
        if self.offset is None:
            return
        rt = self.render_time()
        self._apply_meta(dt)
        self._sync_players(dt, rt)
        self._sync_enemies(dt, rt)
        self._sync_items()
        for i, b in enumerate(m.all_barrels):
            b.dead = i in self.dead_barrels
        m.barrels = [b for b in m.all_barrels if not b.dead]
        if len(self.tiles) != len(m.removed_tiles_set):
            for tx, ty in self.tiles - m.removed_tiles_set:
                m.level.tiles[ty][tx] = "."
                m.removed_tiles_set.add((tx, ty))
            m.level.conveyors = []
            m.level._prerender()
        self._play_events(rt)

    def _apply_meta(self, dt):
        m, meta = self.match, self.meta
        if not meta:
            return
        prev_phase = m.phase
        m.phase = meta.get("ph", m.phase)
        m.phase_t = float(meta.get("pt", m.phase_t))
        if m.phase == "countdown":
            n = int(m.phase_t)
            if self.last_phase_int is not None and n != self.last_phase_int and m.phase_t > 0:
                m.sfx("beep", vol=0.7)
            self.last_phase_int = n
        elif prev_phase == "countdown":
            m.sfx("go")
        m.wave = int(meta.get("w", m.wave))
        m.pvp_time = float(meta.get("pvp", m.pvp_time))
        m.t = float(meta.get("t", m.t))
        m.queue = [None] * int(meta.get("q", 0))
        m.upgrade_deadline = float(meta.get("upt", 0.0))
        bo = int(meta.get("bo", -1))
        m.boss = m.enemy_by_net.get(bo) if bo >= 0 else None
        if meta.get("ov") and not m.over:
            wi = int(meta.get("wi", -1))
            winner = next((p for p in m.players if p.net_id == wi), None)
            m.finish(bool(meta.get("vi")), winner)
        if m.over and m.result and meta.get("res") and not getattr(m, "host_result", False):
            m.host_result = True
            rows = []
            for nid, name, kills, deaths, score, acc, xp in meta["res"]:
                rows.append(dict(name=name, kills=kills, deaths=deaths, score=score, shots=0, hits=0, acc=acc,
                                 result="victoria" if m.victory else "derrota", xp=xp, idx=nid, net_id=nid,
                                 local=nid == m.local_net_id))
            m.result["players"] = rows
            m.result["duration"] = float(meta.get("dur", m.result["duration"]))
        choices = self.me.get("up") if self.me else None
        if m.phase == "upgrade" and choices and self.upgrade_pick is None:
            m.client_upgrade = list(choices)
        else:
            m.client_upgrade = None
        if m.phase != "upgrade":
            self.upgrade_pick = None

    def _sync_players(self, dt, rt):
        m = self.match
        known = {p.net_id: p for p in m.players}
        for nid, row in self.latest_p.items():
            if nid not in known:
                known[nid] = m.add_network_player(nid, row[1])
        for p in list(m.players):
            if p.net_id not in self.latest_p:
                m.remove_network_player(p.net_id)
        for p in m.players:
            row = self.latest_p.get(p.net_id)
            if row is None:
                continue
            if p is m.local_player:
                self._apply_local(p, row, dt)
                continue
            s = self.p_tracks[p.net_id].sample(rt)
            if s is None:
                continue
            x, y, vx, vy, aim, drow = s
            self._apply_visual(p, x, y, vx, vy, aim, drow, dt, enemy=False)
            p.name = row[1]
            p.kills, p.deaths, p.score = row[11], row[12], row[13]
            p.respawn_t = row[14]
            p.lives = None if row[18] < 0 else row[18]
            p.eliminated = bool(row[10] & F_ELIM)

    def _apply_visual(self, c, x, y, vx, vy, aim, row, dt, enemy):
        flags = row[10]
        was_dead = c.dead
        c.pos.update(x, y)
        c.vel.update(vx, vy)
        c.aim = aim
        c.face = 1 if math.cos(aim) >= 0 else -1
        c.dead = bool(flags & F_DEAD)
        if c.dead and not was_dead:
            c.dead_t = 0.0
        c.grounded = bool(flags & F_GROUND)
        want_crouch = bool(flags & F_CROUCH)
        if want_crouch != c.crouch:
            c.crouch = want_crouch
            c.cur_h = int(c.h * 0.7) if want_crouch else c.h
        c.jetting = bool(flags & F_JET)
        c.invis_t = 1.0 if flags & F_INVIS else 0.0
        c.nitro_t = 1.0 if flags & F_NITRO else 0.0
        c.protect = 0.5 if flags & F_PROTECT else 0.0
        if flags & F_FLASH:
            c.flash = max(c.flash, 0.06)
        if flags & F_MELEE and c.melee_t <= 0:
            c.melee_t = 0.16
        hp = float(row[7])
        if enemy:
            c.max_hp = max(1, int(row[8]))
        else:
            c.max_hp = max(1, int(row[8]))
            c.shield = float(row[19])
        c.hp = hp
        key = row[9]
        self._set_weapon(c, key, bool(flags & F_RELOAD))
        shots = int(row[11] if enemy else row[16])
        sk = ("e" if enemy else "p", getattr(c, "net_id", id(c)))
        prev = self.shots_seen.get(sk)
        self.shots_seen[sk] = shots
        if prev is not None and shots > prev and not c.dead:
            self._shot_fx(c)
        c.sync_rect()
        self._visual_tick(c, dt)

    def _set_weapon(self, c, key, reloading=False):
        from weapon import WEAPONS
        if key not in WEAPONS:
            return
        if c.weapon is None or c.weapon.d.key != key:
            c.give_weapon(key, c.cur)
        c.weapon.reloading = reloading
        if reloading:
            c.weapon.reload_t = c.weapon.d.reload * 0.5

    def _shot_fx(self, c):
        m = self.match
        w = c.weapon
        if not w:
            return
        w.kick = 1.0
        if w.d.kind != "flame":
            try:
                m.fx.muzzle(c.muzzle_pos(), c.aim, w.d.color)
            except Exception:
                pass
        m.sfx("shoot_" + w.d.key, c.pos, 0.55 if w.d.kind == "flame" else 1.0)

    def _visual_tick(self, c, dt):
        m = self.match
        c.anim_t += dt
        c.flash = max(0.0, c.flash - dt)
        c.melee_t = max(0.0, c.melee_t - dt)
        if c.dead:
            c.dead_t += dt
        for w in c.weapons:
            if w:
                w.kick = max(0.0, w.kick - dt * 8)
        speed = abs(c.vel.x)
        if c.grounded and speed > 20:
            c.run_phase += dt * speed / RUN_SPEED
        if c.jetting and not c.dead:
            c.jet_fx_t -= dt
            if c.jet_fx_t <= 0:
                c.jet_fx_t = 0.03
                back = Vector2(-c.face * 12 * c.sc, -14 * c.sc)
                m.fx.jet(c.pos + back, c.vel, 1.4 if c.nitro_t > 0 else 1.0)

    def _apply_local(self, p, row, dt):
        m = self.match
        flags = row[10]
        ss = int(row[17])
        if ss != p.spawn_seq:
            # reaparición (o primer snapshot): el host decide dónde
            p.spawn_seq = ss
            p.pos.update(row[2], row[3])
            p.vel.update(0, 0)
            p.dead = bool(flags & F_DEAD)
            p.fuel = p.max_fuel
            p.jet_locked = False
            p.sync_rect()
            if not p.dead:
                m.camera.snap([p.center])
        dead = bool(flags & F_DEAD)
        if dead and not p.dead:
            p.dead = True
            p.dead_t = 0.0
            m.camera.add_trauma(0.5)
        elif not dead and p.dead and ss == p.spawn_seq:
            p.dead = False
        old_hp = p.hp
        p.hp = float(row[7])
        p.max_hp = max(1, int(row[8]))
        if p.hp < old_hp - 0.5 and not p.dead:
            p.hurt_t = 0.4
            m.camera.add_trauma(min(0.5, 0.15 + (old_hp - p.hp) / 120))
        p.kills, p.deaths, p.score = row[11], row[12], row[13]
        p.respawn_t = row[14]
        p.protect = row[15]
        p.lives = None if row[18] < 0 else row[18]
        p.eliminated = bool(flags & F_ELIM)
        p.shield = float(row[19])
        p.name = row[1]
        if flags & F_FLASH:
            p.flash = max(p.flash, 0.06)
        me = self.me or {}
        ws = me.get("ws")
        if isinstance(ws, list) and len(ws) == 2:
            p.cur = int(me.get("cur", p.cur)) if me.get("cur") in (0, 1) else p.cur
            for slot, key in enumerate(ws):
                if key is None:
                    p.weapons[slot] = None
                elif p.weapons[slot] is None or p.weapons[slot].d.key != key:
                    p.give_weapon(key, slot)
        else:
            self._set_weapon(p, row[9])
        w = p.weapon
        if w and me:
            w.ammo = int(me.get("a", w.ammo))
            w.reserve = int(me.get("r", w.reserve))
            rp = float(me.get("rp", 0.0))
            w.reloading = bool(flags & F_RELOAD)
            total = w.d.reload * p.reload_mul
            w.reload_t = (1 - rp) * total
        if me:
            p.grenades = int(me.get("g", p.grenades))
            p.max_grenades = int(me.get("mg", p.max_grenades))
            p.max_fuel = float(me.get("mf", p.max_fuel))
            p.nitro_t = float(me.get("nt", 0.0))
            p.invis_t = float(me.get("iv", 0.0))
            p.upgrades = list(me.get("ups", p.upgrades))
            for seq, kx, ky in me.get("kn") or []:
                if seq > self.knock_seq:
                    self.knock_seq = seq
                    if not p.dead:
                        p.vel += Vector2(kx, ky)
                        if ky < -100:
                            p.grounded = False
        shots = int(row[16])
        prev = self.shots_seen.get(("p", p.net_id))
        self.shots_seen[("p", p.net_id)] = shots
        if prev is not None and shots > prev and not p.dead:
            self._shot_fx(p)
            if w:
                m.camera.add_trauma(w.d.shake)

    def _sync_enemies(self, dt, rt):
        m = self.match
        from enemy import Difficulty, Enemy, ENEMY_TYPES
        for nid, row in self.enemy_rows.items():
            e = m.enemy_by_net.get(nid)
            if e is None:
                kind = row[1] if row[1] in ENEMY_TYPES else "soldier"
                e = Enemy(m, Vector2(row[2], row[3]), kind, Difficulty(), team=int(row[12]),
                          weapons=[row[9]] if row[9] else None, name=row[13])
                e.net_id = nid
                m.enemies.append(e)
                m.enemy_by_net[nid] = e
        for nid in list(m.enemy_by_net):
            if nid not in self.enemy_rows:
                e = m.enemy_by_net.pop(nid)
                if e in m.enemies:
                    m.enemies.remove(e)
        for nid, e in m.enemy_by_net.items():
            tr = self.e_tracks.get(nid)
            s = tr.sample(rt) if tr else None
            if s is None:
                continue
            x, y, vx, vy, aim, drow = s
            self._apply_visual(e, x, y, vx, vy, aim, drow, dt, enemy=True)

    def _sync_items(self):
        from items import Item
        m = self.match
        alive = {}
        for row in self.items_rows:
            nid = row[0]
            it = m.item_by_net.get(nid)
            if it is None:
                it = Item(m, row[1], (row[2], row[3]), weapon=row[4] or None)
                it.net_id = nid
                m.item_by_net[nid] = it
            it.pos.update(row[2], row[3])
            it.rect.midbottom = (int(row[2]), int(row[3]))
            alive[nid] = it
        m.item_by_net = alive
        m.items = list(alive.values())

    def _play_events(self, rt):
        m = self.match
        if not self.event_queue:
            return
        due = [e for e in self.event_queue if e[1] <= rt + 0.02 or e[2] in ("an", "bn", "hm")]
        if not due:
            return
        self.event_queue = [e for e in self.event_queue if e not in due]
        for _eid, _ht, kind, data in due:
            try:
                self._event(kind, data)
            except Exception:
                continue
        if len(self.event_queue) > 300:
            self.event_queue = self.event_queue[-150:]

    def _event(self, kind, data):
        m = self.match
        if kind == "fx":
            name, args, kwargs = data
            args = [_tuple(a) for a in args]
            kwargs = {k: _tuple(v) for k, v in (kwargs or {}).items()}
            if name == "explosion":
                pos = Vector2(args[0])
                d = pos.distance_to(m.camera.center)
                m.camera.add_trauma(max(0.0, 0.8 * (1 - d / 1100)))
                m.sfx("explosion", pos)
            getattr(m.fx, name)(*args, **kwargs)
        elif kind == "s":
            name, pos, vol = data
            m.sfx(name, Vector2(pos) if pos is not None else None, vol)
        elif kind == "an":
            m.announce(*data)
        elif kind == "bn":
            m.banner = [data[0], data[1], data[2], data[2]]
        elif kind == "co":
            skin, flip, x, y, vx, vy = data
            img = m.atlas.get(f"{skin}_idle", flip_x=bool(flip))
            m.fx.corpse(img, Vector2(x, y), (vx, vy))
        elif kind == "hm":
            nid, kill = data
            lp = m.local_player
            if lp is not None and lp.net_id == nid:
                lp.hitmarker = 0.25 if kill else 0.14
                if kill:
                    lp.hitmarker_kill = True

    # ---- proyectiles (sólo visuales en el cliente)
    def _bullet_time(self, b, rt, now_h):
        return now_h if (self.match.local_player is not None and b.owner == self.match.local_player.net_id) else rt

    def update_projectiles(self, dt):
        m = self.match
        if self.offset is None:
            return
        rt, now_h = self.render_time(), self.now_host()
        lvl = m.level
        for b in self.bullets:
            t = self._bullet_time(b, rt, now_h)
            if t < b.born:
                continue
            e = min(0.25, t - b.ht)
            x, y = b.x + b.vx * e, b.y + b.vy * e
            if e > 0 and lvl.solid_at(x, y):
                continue
            if b.sprite == "flame":
                m.fx.flame(Vector2(x, y), Vector2(b.vx, b.vy))
            elif b.sprite == "rocket":
                b.trail -= dt
                if b.trail <= 0:
                    b.trail = 0.016
                    m.fx.rocket_trail(Vector2(x, y))

    def draw_projectiles(self, surf, off):
        m = self.match
        if self.offset is None:
            return
        rt, now_h = self.render_time(), self.now_host()
        lvl = m.level
        for b in self.bullets:
            if b.sprite == "flame":
                continue
            t = self._bullet_time(b, rt, now_h)
            if t < b.born:
                continue
            e = min(0.25, t - b.ht)
            x, y = b.x + b.vx * e, b.y + b.vy * e
            if e > 0 and lvl.solid_at(x, y):
                continue
            img = m.atlas.get(b.sprite, angle=int(b.angle // 4 * 4))
            surf.blit(img, img.get_rect(center=(round(x - off[0]), round(y - off[1]))))
        for g in self.grenades:
            e = max(-0.1, min(0.2, rt - g.ht))
            x = g.x + g.vx * e
            y = g.y + g.vy * e + 0.5 * 1500 * e * e if g.vy != 0 else g.y
            if lvl.solid_at(x, y):
                x, y = g.x, g.y
            img = m.atlas.get("grenade", angle=int(x * 1.6) // 15 * 15 % 360)
            gx, gy = round(x - off[0]), round(y - off[1])
            surf.blit(img, img.get_rect(center=(gx, gy)))
            fuse = g.fuse - max(0.0, e)
            if fuse < 0.9 and int(fuse * 10) % 2 == 0:
                import pygame
                pygame.draw.circle(surf, (255, 60, 40), (gx, gy - 8), 4)

    # ---- entrada que se envía al host
    def build_input(self, p):
        inp = getattr(p, "last_input", None) or InputState()
        flags = 0
        if p.grounded:
            flags |= F_GROUND
        if p.crouch:
            flags |= F_CROUCH
        if p.jetting:
            flags |= F_JET
        msg = {"x": _r(p.pos.x, 2), "y": _r(p.pos.y, 2), "vx": _r(p.vel.x), "vy": _r(p.vel.y), "f": flags,
               "aim": _r(p.aim, 4), "mv": _r(inp.move, 2), "jt": bool(inp.jet), "fi": bool(inp.fire),
               "c": list(p.net_counts), "ss": p.spawn_seq}
        if self.upgrade_pick is not None:
            msg["up"] = [self.upgrade_seq, self.upgrade_pick]
        return msg

    def choose_upgrade(self, idx):
        self.upgrade_seq += 1
        self.upgrade_pick = int(idx)
        self.match.client_upgrade = None


def _tuple(v):
    if isinstance(v, list):
        return tuple(_tuple(x) for x in v)
    return v
