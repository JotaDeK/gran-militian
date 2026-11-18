"""Constantes y configuración global de Grand-Militia."""
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(BASE_DIR, "assets")
IMG_DIR = os.path.join(ASSETS_DIR, "img")
SND_DIR = os.path.join(ASSETS_DIR, "snd")
MAP_DIR = os.path.join(ASSETS_DIR, "maps")
ATLAS_PNG = os.path.join(IMG_DIR, "atlas.png")
ATLAS_JSON = os.path.join(IMG_DIR, "atlas.json")
LEGACY_DB_FILE = os.path.join(BASE_DIR, "militia.db")
DB_FILE = os.path.join(BASE_DIR, "grand-militia.db")
OPTIONS_FILE = os.path.join(BASE_DIR, "options.json")

TITLE = "Grand-Militia"
SCREEN_W, SCREEN_H = 1280, 720
FPS = 60
TILE = 32

# ---------------------------------------------------------------- Física
GRAVITY = 1900.0
MAX_FALL = 1000.0
RUN_SPEED = 285.0
JUMP_V = 560.0
JET_ACCEL = 3000.0
JET_MAX_UP = 380.0
JET_FUEL = 100.0
JET_USE = 34.0            # combustible por segundo
JET_REGEN_GROUND = 55.0
JET_REGEN_AIR = 9.0

# ---------------------------------------------------------------- Reglas
PLAYER_HP = 100
REGEN_DELAY = 5.0
REGEN_RATE = 3.0
RESPAWN_TIME = 3.0
LIVES = 3
START_GRENADES = 3
MAX_GRENADES = 4
SURVIVAL_WAVES = 10
DM_KILLS = 20
DM_TIME = 300
MELEE_DAMAGE = 28

# ---------------------------------------------------------------- Mando (SDL2 / Xbox)
PAD_AXIS_LX, PAD_AXIS_LY = 0, 1
PAD_AXIS_RX, PAD_AXIS_RY = 2, 3
PAD_AXIS_RT = 5
PAD_BTN_A, PAD_BTN_B, PAD_BTN_X, PAD_BTN_Y = 0, 1, 2, 3
PAD_BTN_LB, PAD_BTN_RB = 4, 5
PAD_BTN_START = 7

# ---------------------------------------------------------------- Colores
C_ORANGE = (245, 155, 20)
C_PANEL = (20, 30, 40)
C_SLATE = (52, 70, 92)
C_WHITE = (245, 247, 250)
C_GREEN = (46, 204, 113)
C_RED = (231, 76, 60)
C_YELLOW = (241, 196, 15)
C_BLUE = (52, 152, 219)
C_DARK = (14, 18, 26)

# ---------------------------------------------------------------- Modos y mapas
MODE_SURVIVAL, MODE_DM, MODE_PRACTICE = "survival", "deathmatch", "practice"
MODES = [MODE_SURVIVAL, MODE_DM, MODE_PRACTICE]
MODE_NAMES = ["Supervivencia", "Combate a muerte", "Práctica"]
DIFFICULTIES = ["Fácil", "Normal", "Difícil"]

MAP_INFO = [
    ("Puesto Avanzado", "meadow"),
    ("Cavernas", "cave"),
    ("Fortaleza", "fortress"),
    ("Azoteas", "rooftops"),
    ("Fábrica", "factory"),
]

# Mejoras entre oleadas: clave -> (título, descripción)
UPGRADES = {
    "hp": ("Más vida", "+25 de vida máxima"),
    "fuel": ("Más combustible", "+30 de combustible del jetpack"),
    "mag": ("Cargadores grandes", "+25% de capacidad de cargador"),
    "reload": ("Recarga rápida", "-20% de tiempo de recarga"),
    "gren": ("Más granadas", "+1 de capacidad y rellena granadas"),
    "dmg": ("Más daño", "+15% de daño con todas las armas"),
}


def xp_to_next(level):
    """XP necesaria para pasar del nivel `level` al siguiente."""
    return 200 + 100 * (level - 1)


def level_from_xp(xp):
    level = 1
    while xp >= xp_to_next(level):
        xp -= xp_to_next(level)
        level += 1
    return level
