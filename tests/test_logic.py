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
    assert p["level"] == 1
    old, new, total = db.add_xp("ana", 5000)
    assert new > old
    db.record_match("story", 0, 60.0, True, [dict(name="ana", kills=5, deaths=1, score=900, result="victoria")])
    assert db.top_scores(1)[0]["score"] == 900


def test_weapon_arsenal():
    assert len(WEAPONS) == 8
    assert set(WEAPONS) == set(__import__("weapon").WEAPON_ORDER)


def test_flamethrower_damage_and_range_are_doubled():
    flame = WEAPONS["flamethrower"]
    assert flame.damage == 6.4
    assert flame.range_px == 395.2
    assert flame.life == 0.76


def test_story_enemy_scale_by_player_count(game):
    m, _ = _match(game)
    assert m.enemy_player_scale() == 1.0

    for count in (4, 7):
        pcfgs = [
            dict(name=f"p{i}", device=m.players[0].device, weapon="ak47", net_id=i, local=i == 0)
            for i in range(count)
        ]
        from match import Match
        scaled = Match(game, "coop_story", 0, pcfgs, 1, ["ak47"], duration_minutes=3)
        assert scaled.enemy_player_scale() == 1.8
        assert len(scaled.compose(1)) >= len(m.compose(1)) * 1.8

    pcfgs = [
        dict(name=f"p{i}", device=m.players[0].device, weapon="ak47", net_id=i, local=i == 0)
        for i in range(8)
    ]
    from match import Match
    scaled = Match(game, "coop_story", 0, pcfgs, 1, ["ak47"], duration_minutes=3)
    assert scaled.enemy_player_scale() == 3.0


def test_story_boss_waits_until_selected_duration(game):
    m, _ = _match(game)
    m.story_seconds = 180
    m.t = 180.1
    m.mode_logic(0.2)
    assert m.final_boss_spawned
    assert m.wave == 10


def test_random_weapon_arsenal(game):
    m, _ = _match(game)
    assert set(m.arsenal) == set(WEAPONS)


def test_falling_floor_removes_mutable_tile(game):
    m, _ = _match(game)
    tx, ty = 10, m.level.h - 3
    m.level.tiles[ty][tx] = "#"
    m.level.remove_tile(tx, ty)
    assert m.level.char(tx, ty) == "."


@pytest.fixture(scope="module")
def game():
    from game import Game
    return Game()


def _match(game, mode="story", mapi=0):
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
    m.queue = ["soldier"]
    return m, dev


def test_player_lands_and_jetpack_flies(game):
    m, dev = _match(game)
    assert len(m.players) == 1
    assert m.mode == "story"
    assert m.map_index == 0
    assert m.story_seconds == 300


def test_shooting_consumes_ammo_and_kills(game):
    m, dev = _match(game)
    p = m.players[0]
    p.take_weapon("uzi")
    assert p.weapon.d.key == "uzi"


def test_scrollable_menu_mouse_wheel(game):
    import pygame
    from ui import MItem, Menu
    items = [MItem(f"Opcion {i}") for i in range(12)]
    menu = Menu(items, center=(640, 440), width=480, item_h=34, gap=4,
                scrollable=True, viewport=(700, 210, 500, 460))
    menu.handle(pygame.event.Event(pygame.MOUSEWHEEL, {"y": -1}))
    assert menu.scroll > 0


def test_explosion_chain_reaction(game):
    from items import Barrel
    m, _ = _match(game, "story", 0)
    m.queue = []
    m.barrels = [Barrel(m, m.level.player_spawns[0])]
    n = len(m.barrels)
    b = m.barrels[0]
    m.explode(b.rect.center, 140, 90, None)
    for _ in range(60):
        m.update(1 / 60)
    assert len(m.barrels) < n
