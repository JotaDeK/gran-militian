"""Guardado de datos en SQLite (grand-militia.db): jugadores, partidas, estadísticas y desbloqueos."""
import os
import sqlite3
from datetime import datetime

from settings import DB_FILE, LEGACY_DB_FILE, level_from_xp, xp_to_next


class Database:
    def __init__(self, path=DB_FILE):
        if path == DB_FILE and not os.path.exists(DB_FILE) and os.path.exists(LEGACY_DB_FILE):
            try:
                os.rename(LEGACY_DB_FILE, DB_FILE)
            except OSError:
                pass
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS players(
                id INTEGER PRIMARY KEY, name TEXT UNIQUE, xp INTEGER DEFAULT 0, level INTEGER DEFAULT 1);
            CREATE TABLE IF NOT EXISTS matches(
                id INTEGER PRIMARY KEY, mode TEXT, map INTEGER, duration REAL, date TEXT,
                victory INTEGER, num_players INTEGER);
            CREATE TABLE IF NOT EXISTS stats(
                id INTEGER PRIMARY KEY, match_id INTEGER, player_id INTEGER,
                kills INTEGER, deaths INTEGER, score INTEGER, result TEXT);
            CREATE TABLE IF NOT EXISTS unlocks(
                player_id INTEGER, kind TEXT, item TEXT, UNIQUE(player_id, kind, item));
        """)
        self.conn.commit()

    # ------------------------------------------------------------ jugadores
    def get_player(self, name):
        row = self.conn.execute("SELECT * FROM players WHERE name=?", (name,)).fetchone()
        if row is None:
            self.conn.execute("INSERT INTO players(name) VALUES(?)", (name,))
            self.conn.commit()
            row = self.conn.execute("SELECT * FROM players WHERE name=?", (name,)).fetchone()
            self.unlock(name, "map", "0")
        return dict(row)

    def add_xp(self, name, xp):
        """Suma XP y devuelve (nivel_anterior, nivel_nuevo, xp_total)."""
        p = self.get_player(name)
        total = p["xp"] + int(xp)
        new = level_from_xp(total)
        self.conn.execute("UPDATE players SET xp=?, level=? WHERE id=?", (total, new, p["id"]))
        self.conn.commit()
        return p["level"], new, total

    @staticmethod
    def progress(xp):
        """(nivel, xp_en_el_nivel, xp_necesaria)"""
        lvl = level_from_xp(xp)
        rest = xp
        for L in range(1, lvl):
            rest -= xp_to_next(L)
        return lvl, rest, xp_to_next(lvl)

    # ------------------------------------------------------------ desbloqueos
    def unlock(self, name, kind, item):
        pid = self.conn.execute("SELECT id FROM players WHERE name=?", (name,)).fetchone()["id"]
        self.conn.execute("INSERT OR IGNORE INTO unlocks VALUES(?,?,?)", (pid, kind, str(item)))
        self.conn.commit()

    def unlocked(self, name, kind):
        p = self.get_player(name)
        rows = self.conn.execute("SELECT item FROM unlocks WHERE player_id=? AND kind=?", (p["id"], kind)).fetchall()
        return {r["item"] for r in rows}

    # ------------------------------------------------------------ partidas
    def record_match(self, mode, map_idx, duration, victory, players):
        """players: lista de dicts {name, kills, deaths, score, result}"""
        cur = self.conn.execute(
            "INSERT INTO matches(mode,map,duration,date,victory,num_players) VALUES(?,?,?,?,?,?)",
            (mode, map_idx, duration, datetime.now().strftime("%Y-%m-%d %H:%M"), int(victory), len(players)))
        mid = cur.lastrowid
        for pl in players:
            pid = self.get_player(pl["name"])["id"]
            self.conn.execute("INSERT INTO stats(match_id,player_id,kills,deaths,score,result) VALUES(?,?,?,?,?,?)",
                              (mid, pid, pl["kills"], pl["deaths"], pl["score"], pl["result"]))
        self.conn.commit()
        return mid

    def top_scores(self, limit=10):
        rows = self.conn.execute("""
            SELECT p.name, s.score, s.kills, s.deaths, s.result, m.mode, m.map, m.date
            FROM stats s JOIN players p ON p.id=s.player_id JOIN matches m ON m.id=s.match_id
            ORDER BY s.score DESC LIMIT ?""", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def close(self):
        self.conn.close()
