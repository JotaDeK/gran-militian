"""Pruebas de lógica y de BD (pytest).  Ejecutar:  pytest -q"""
import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from database import Database  # noqa: E402
from settings import level_from_xp, xp_to_next  # noqa: E402
from weapon import WEAPONS  # noqa: E402


def test_levels():
    assert level_from_xp(0) == 1
    assert level_from_xp(xp_to_next(1)) == 2
    assert level_from_xp(xp_to_next(1) + xp_to_next(2) - 1) == 2


def test_database(tmp_path):
    db = Database(str(tmp_path / "t.db"))
    p = db.get_player("ana")
    assert p["level"] == 1 and "0" in db.unlocked("ana", "map")
    old, new, total = db.add_xp("ana", 5000)
    assert new > old
    db.record_match("survival", 0, 60.0, True, [dict(name="ana", kills=5, deaths=1, score=900, result="victoria")])
    assert db.top_scores(1)[0]["score"] == 900


def test_weapon_arsenal():
    assert len(WEAPONS) == 8
    assert WEAPONS["pistol"].unlock == 1 and WEAPONS["minigun"].unlock == 7


@pytest.fixture(scope="module")
def game():
    from game import Game
    return Game()


def _match(game, mode="practice", mapi=0):
    from input_handler import InputState
    from match import Match

    class Dev:
        uses_mouse = False

        def __init__(self):
            self.state = InputState()

        def poll(self, dt):
            return self.state

    dev = Dev()
    m = Match(game, mode, mapi, [dict(name="t", device=dev, weapon="ak47")], 1, ["pistol", "ak47"])
    m.phase = "play"
    m.enemies.clear()      # sin bots, para probar la física a solas
    return m, dev


def test_player_lands_and_jetpack_flies(game):
    from input_handler import InputState
    m, dev = _match(game)
    p = m.players[0]
    for _ in range(90):
        m.update(1 / 60)
    assert p.grounded
    y0 = p.pos.y
    dev.state = InputState()
    dev.state.jet = True
    dev.state.jet_pressed = True
    for _ in range(60):
        m.update(1 / 60)
        dev.state.jet_pressed = False
    assert p.pos.y < y0 - 80          # voló
    assert p.fuel < p.max_fuel        # gastó combustible


def test_shooting_consumes_ammo_and_kills(game):
    from enemy import Difficulty, Enemy
    from input_handler import InputState
    m, dev = _match(game)
    p = m.players[0]
    for _ in range(60):
        m.update(1 / 60)
    e = Enemy(m, p.pos + (200, 0), "soldier", Difficulty(hp=0.1), weapons=["pistol"])
    e.protect = 0
    m.enemies.append(e)
    s = InputState()
    s.aim_angle = 0.0
    s.fire = True
    s.fire_pressed = True
    dev.state = s
    ammo = p.weapon.ammo
    for _ in range(40):
        m.update(1 / 60)
    assert p.weapon.ammo < ammo
    assert e.dead and p.kills == 1


def test_explosion_chain_reaction(game):
    m, _ = _match(game, "practice", 4)
    n = len(m.barrels)
    b = m.barrels[0]
    m.explode(b.rect.center, 140, 90, None)
    for _ in range(60):
        m.update(1 / 60)
    assert len(m.barrels) < n
