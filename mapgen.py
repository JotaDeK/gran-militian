"""generación del único mapa principal."""
import json
import os

from settings import MAP_DIR


class Grid:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.g = [["."] * w for _ in range(h)]

    def put(self, x, y, ch="#"):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.g[y][x] = ch

    def fill(self, x, y, w, h, ch="#"):
        for j in range(y, y + h):
            for i in range(x, x + w):
                self.put(i, j, ch)

    def rows(self):
        return ["".join(r) for r in self.g]


def on(x, y):
    return [x, y - 1]


def save_map():
    g = Grid(84, 30)
    g.fill(0, 0, 1, 30)
    g.fill(83, 0, 1, 30)
    g.fill(0, 27, 84, 3)
    for x, y, w in ((8, 22, 14), (30, 20, 16), (56, 22, 14),
                     (70, 16, 10), (16, 15, 12), (42, 12, 14),
                     (4, 9, 9), (62, 8, 12), (30, 5, 10)):
        g.fill(x, y, w, 2)
    data = {
        "name": "Puesto Avanzado",
        "theme": "meadow",
        "open_bottom": False,
        "tiles": g.rows(),
        "player_spawns": [on(4, 27), on(8, 27)],
        "enemy_spawns": [on(75, 27), on(60, 27), on(45, 27),
                         on(62, 22), on(35, 20), on(48, 12)],
        "perches": [on(34, 5), on(66, 8), on(75, 16)],
        "items": [on(14, 22), on(38, 20), on(63, 22), on(75, 16),
                  on(22, 15), on(48, 12), on(8, 9), on(68, 8),
                  on(35, 5), on(40, 27), on(20, 27)],
        "barrels": [],
    }
    os.makedirs(MAP_DIR, exist_ok=True)
    path = os.path.join(MAP_DIR, "map1.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)


def map1():
    save_map()


def ensure_maps():
    path = os.path.join(MAP_DIR, "map1.json")
    if not os.path.exists(path):
        save_map()


if __name__ == "__main__":
    save_map()
    print("Mapa principal generado en", MAP_DIR)
