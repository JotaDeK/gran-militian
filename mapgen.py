"""Crea los 5 mapas como archivos JSON (assets/maps/mapN.json) si no existen.

Los mapas son cuadrículas de texto, editables a mano:
    .  vacío      #  bloque sólido      >  cinta hacia la derecha     <  cinta hacia la izquierda
Las posiciones de aparición se guardan en coordenadas de tile [x, y] = tile vacío
donde se paran los pies del personaje.
"""
import json
import math
import os
import random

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
    """Punto de pie encima del bloque (x, y)."""
    return [x, y - 1]


def save(idx, name, theme, g, players, enemies, perches, items, barrels, open_bottom=False):
    os.makedirs(MAP_DIR, exist_ok=True)
    data = dict(name=name, theme=theme, open_bottom=open_bottom, tiles=g.rows(),
                player_spawns=players, enemy_spawns=enemies, perches=perches,
                items=items, barrels=barrels)
    with open(os.path.join(MAP_DIR, f"map{idx}.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=0)


def map1():
    g = Grid(84, 30)
    g.fill(0, 0, 1, 30)
    g.fill(83, 0, 1, 30)
    g.fill(0, 27, 84, 3)
    plats = [(8, 22, 14), (30, 20, 16), (56, 22, 14), (70, 16, 10), (16, 15, 12), (42, 12, 14),
             (4, 9, 9), (62, 8, 12), (30, 5, 10)]
    for x, y, w in plats:
        g.fill(x, y, w, 2)
    save(1, "Puesto Avanzado", "meadow", g,
         players=[on(4, 27), on(8, 27)],
         enemies=[on(75, 27), on(60, 27), on(45, 27), on(62, 22), on(35, 20), on(48, 12)],
         perches=[on(34, 5), on(66, 8), on(75, 16)],
         items=[on(14, 22), on(38, 20), on(63, 22), on(75, 16), on(22, 15), on(48, 12), on(8, 9),
                on(68, 8), on(35, 5), on(40, 27), on(20, 27)],
         barrels=[])


def map2():
    W, H = 90, 28
    g = Grid(W, H)
    rng = random.Random(7)
    g.fill(0, 0, 1, H)
    g.fill(W - 1, 0, 1, H)
    floor = []
    for x in range(W):
        c = 3 + int(1.5 + 1.5 * math.sin(x / 4.0) + rng.random() * 1.5)
        g.fill(x, 0, 1, c)
        f = H - 3 - (1 if (x // 6) % 2 else 0) - (1 if (x // 15) % 3 == 1 else 0)
        g.fill(x, f, 1, H - f)
        floor.append(f)
    for x in range(6, W - 6, 6):                      # estalactitas
        g.fill(x, 0, 1, 7 + rng.randint(1, 3))
    plats = [(10, 18, 8), (24, 15, 9), (40, 19, 12), (58, 16, 9), (72, 13, 10), (33, 12, 7)]
    for x, y, w in plats:
        g.fill(x, y, w, 2)
    fp = lambda x: [x, floor[x] - 1]  # noqa: E731
    save(2, "Cavernas", "cave", g,
         players=[fp(4), fp(8)],
         enemies=[fp(80), fp(66), fp(50), on(44, 19), on(76, 13), on(62, 16)],
         perches=[on(36, 12), on(75, 13), on(27, 15)],
         items=[fp(20), fp(55), fp(78), on(14, 18), on(28, 15), on(46, 19), on(62, 16), on(76, 13), on(36, 12)],
         barrels=[fp(30), fp(70)])


def map3():
    W, H = 80, 40
    g = Grid(W, H)
    g.fill(0, 0, 1, H)
    g.fill(W - 1, 0, 1, H)
    g.fill(0, 37, W, 3)
    for x, top, w in ((8, 22, 8), (34, 12, 10), (62, 20, 8)):       # torres
        g.fill(x, top, w, 37 - top)
        for i in range(0, w, 2):
            g.put(x + i, top - 1)
    for x, y, w in ((17, 22, 17), (44, 14, 18), (70, 22, 9), (20, 30, 10), (48, 29, 10), (30, 6, 6), (56, 8, 8), (2, 14, 6)):
        g.fill(x, y, w, 1)
    save(3, "Fortaleza", "fortress", g,
         players=[on(4, 37), on(6, 37)],
         enemies=[on(74, 37), on(50, 37), on(26, 37), on(39, 12), on(67, 20), on(52, 29)],
         perches=[on(37, 12), on(65, 20), on(58, 8), on(32, 6)],
         items=[on(13, 22), on(39, 12), on(67, 20), on(25, 30), on(52, 29), on(33, 6), on(60, 8),
                on(20, 37), on(60, 37), on(75, 22), on(48, 14), on(4, 14)],
         barrels=[on(30, 37), on(56, 37)])


def map4():
    W, H = 100, 34
    g = Grid(W, H)
    g.fill(0, 0, 1, H)
    g.fill(W - 1, 0, 1, H)
    builds = [(1, 13, 24), (18, 10, 20), (32, 12, 26), (48, 9, 18), (61, 13, 23), (78, 10, 19), (89, 10, 25)]
    for x, w, top in builds:
        g.fill(x, top, w, H - top)
    for x, y in ((9, 24), (23, 20), (38, 26), (52, 18), (68, 23), (83, 19), (95, 25)):   # aires acondicionados
        g.fill(x, y - 2, 2, 2)
    for x, y, w in ((14, 22, 3), (28, 23, 3), (44, 22, 3), (57, 21, 3), (75, 22, 3), (87, 22, 2)):
        g.fill(x, y, w, 1)
    save(4, "Azoteas", "rooftops", g,
         players=[on(3, 24), on(6, 24)],
         enemies=[on(92, 25), on(64, 23), on(35, 26), on(50, 18), on(81, 19), on(21, 20)],
         perches=[on(34, 26), on(62, 23), on(91, 25), on(20, 20)],
         items=[on(12, 24), on(26, 20), on(40, 26), on(55, 18), on(70, 23), on(82, 19), on(15, 22), on(58, 21), on(94, 25)],
         barrels=[on(12, 24), on(66, 23)], open_bottom=True)


def map5():
    W, H = 84, 30
    g = Grid(W, H)
    g.fill(0, 0, 1, H)
    g.fill(W - 1, 0, 1, H)
    g.fill(0, 27, W, 3)
    g.fill(14, 27, 17, 1, ">")
    g.fill(54, 27, 17, 1, "<")
    g.fill(40, 10, 2, 17)
    for x, y, w in ((10, 21, 14), (34, 22, 4), (46, 22, 4), (60, 21, 14), (20, 14, 10), (54, 14, 10), (36, 8, 6), (4, 14, 6), (74, 14, 6)):
        g.fill(x, y, w, 1)
    save(5, "Fábrica", "factory", g,
         players=[on(4, 27), on(8, 27)],
         enemies=[on(78, 27), on(46, 27), on(34, 27), on(64, 21), on(24, 14), on(58, 14)],
         perches=[on(38, 8), on(76, 14), on(22, 14), on(6, 14)],
         items=[on(16, 21), on(36, 22), on(48, 22), on(66, 21), on(24, 14), on(58, 14), on(38, 8), on(6, 14),
                on(76, 14), on(20, 27), on(62, 27)],
         barrels=[on(30, 27), on(52, 27), on(12, 27), on(70, 27), on(15, 21), on(66, 21), on(26, 14), on(58, 14)])


def ensure_maps():
    os.makedirs(MAP_DIR, exist_ok=True)
    generators = (map1, map2, map3, map4, map5)
    for idx, generator in enumerate(generators, 1):
        path = os.path.join(MAP_DIR, f"map{idx}.json")
        if not os.path.exists(path):
            generator()


if __name__ == "__main__":
    map1()
    print("Mapas generados en", MAP_DIR)
