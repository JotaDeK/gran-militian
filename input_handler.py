"""Entrada: teclado+mouse, teclado solo (izquierda/derecha) y mando.

Cada jugador recibe sus órdenes de un DISPOSITIVO independiente. Todos devuelven el mismo
objeto `InputState`, así el personaje funciona igual sin importar quién lo controle
(los bots también construyen un InputState).
"""
import math

import pygame

from settings import (PAD_AXIS_LX, PAD_AXIS_LY, PAD_AXIS_RT, PAD_AXIS_RX, PAD_AXIS_RY, PAD_BTN_A, PAD_BTN_B,
                      PAD_BTN_LB, PAD_BTN_RB, PAD_BTN_X, PAD_BTN_Y)


class InputState:
    def __init__(self):
        self.move = 0.0
        self.jet = False
        self.jet_pressed = False
        self.crouch = False
        self.fire = False
        self.fire_pressed = False
        self.grenade = False
        self.reload = False
        self.swap = False
        self.pickup = False
        self.melee = False
        self.aim_angle = None     # radianes (mando / teclas / bots)
        self.aim_screen = None    # posición del mouse en pantalla


class _Edge:
    """Detecta el instante en que una tecla pasa de suelta a pulsada."""
    def __init__(self):
        self.prev = {}

    def __call__(self, key, cur):
        was = self.prev.get(key, False)
        self.prev[key] = bool(cur)
        return bool(cur) and not was


class KeyboardMouse:
    kind = "kbm"
    label = "Teclado + Mouse"
    uses_mouse = True

    def poll(self, dt):
        k = pygame.key.get_pressed()
        m = pygame.mouse.get_pressed()
        e = self.__dict__.setdefault("_e", _Edge())
        s = InputState()
        s.move = float(k[pygame.K_d]) - float(k[pygame.K_a])
        s.jet = bool(k[pygame.K_w] or k[pygame.K_SPACE])
        s.jet_pressed = e("jet", s.jet)
        s.crouch = bool(k[pygame.K_s])
        s.fire = bool(m[0])
        s.fire_pressed = e("fire", s.fire)
        s.grenade = e("gren", m[2])
        s.reload = e("rel", k[pygame.K_r])
        s.swap = e("swap", k[pygame.K_q])
        s.pickup = e("pick", k[pygame.K_e])
        s.melee = e("melee", k[pygame.K_f])
        s.aim_screen = pygame.mouse.get_pos()
        return s


LEFT_KEYS = dict(left=pygame.K_a, right=pygame.K_d, jet=pygame.K_w, crouch=pygame.K_s, up=pygame.K_q, down=pygame.K_e,
                 fire=pygame.K_f, grenade=pygame.K_g, reload=pygame.K_r, swap=pygame.K_t, melee=pygame.K_c)
RIGHT_KEYS = dict(left=pygame.K_j, right=pygame.K_l, jet=pygame.K_i, crouch=pygame.K_k, up=pygame.K_u, down=pygame.K_o,
                  fire=pygame.K_n, grenade=pygame.K_m, reload=pygame.K_COMMA, swap=pygame.K_PERIOD, melee=pygame.K_b)


class KeyboardOnly:
    """Un solo teclado compartido: se apunta con dos teclas que suben/bajan el arma."""
    uses_mouse = False

    def __init__(self, side):
        self.kind = "kbl" if side == "left" else "kbr"
        self.label = "Teclado izquierdo" if side == "left" else "Teclado derecho"
        self.keys = LEFT_KEYS if side == "left" else RIGHT_KEYS
        self.e = _Edge()
        self.elev = 0.0
        self.face = 1

    def poll(self, dt):
        k = pygame.key.get_pressed()
        K = self.keys
        s = InputState()
        s.move = float(k[K["right"]]) - float(k[K["left"]])
        if s.move:
            self.face = 1 if s.move > 0 else -1
        s.jet = bool(k[K["jet"]])
        s.jet_pressed = self.e("jet", s.jet)
        s.crouch = bool(k[K["crouch"]])
        if k[K["up"]]:
            self.elev -= 2.4 * dt
        if k[K["down"]]:
            self.elev += 2.4 * dt
        self.elev = max(-1.45, min(1.45, self.elev))
        s.aim_angle = self.elev if self.face > 0 else math.pi - self.elev
        s.fire = bool(k[K["fire"]])
        s.fire_pressed = self.e("fire", s.fire)
        s.grenade = self.e("gren", k[K["grenade"]])
        s.reload = self.e("rel", k[K["reload"]])
        sw = self.e("swap", k[K["swap"]])
        s.swap = s.pickup = sw                 # una sola tecla: recoge si hay arma cerca, si no cambia
        s.melee = self.e("melee", k[K["melee"]])
        return s


class Gamepad:
    uses_mouse = False

    def __init__(self, joy):
        self.joy = joy
        self.kind = "pad"
        self.label = "Mando"
        self.e = _Edge()
        self.aim = None
        self.face = 1

    def _ax(self, i):
        return self.joy.get_axis(i) if i < self.joy.get_numaxes() else 0.0

    def _btn(self, i):
        return bool(self.joy.get_button(i)) if i < self.joy.get_numbuttons() else False

    def poll(self, dt):
        j = self.joy
        s = InputState()
        lx, ly = self._ax(PAD_AXIS_LX), self._ax(PAD_AXIS_LY)
        hat = j.get_hat(0) if j.get_numhats() else (0, 0)
        s.move = lx if abs(lx) > 0.25 else float(hat[0])
        if s.move:
            self.face = 1 if s.move > 0 else -1
        s.crouch = ly > 0.75 or hat[1] < 0
        s.jet = self._btn(PAD_BTN_LB) or self._btn(PAD_BTN_A)
        s.jet_pressed = self.e("jet", s.jet)
        rx, ry = self._ax(PAD_AXIS_RX), self._ax(PAD_AXIS_RY)
        mag = math.hypot(rx, ry)
        if mag > 0.3:
            self.aim = math.atan2(ry, rx)
        s.aim_angle = self.aim if self.aim is not None else (0.0 if self.face > 0 else math.pi)
        s.fire = mag > 0.92 or self._ax(PAD_AXIS_RT) > 0.3
        s.fire_pressed = self.e("fire", s.fire)
        s.grenade = self.e("gren", self._btn(PAD_BTN_RB))
        s.reload = self.e("rel", self._btn(PAD_BTN_X))
        sw = self.e("swap", self._btn(PAD_BTN_Y))
        s.swap = s.pickup = sw
        s.melee = self.e("melee", self._btn(PAD_BTN_B))
        return s


class InputManager:
    """Registra mandos y fabrica dispositivos por nombre: 'kbm', 'kbl', 'kbr' o ('pad', id)."""
    def __init__(self):
        self.joys = {}
        self.refresh()

    def refresh(self):
        for i in range(pygame.joystick.get_count()):
            try:
                j = pygame.joystick.Joystick(i)
                self.joys[j.get_instance_id()] = j
            except pygame.error:
                pass

    def add_device(self, index):
        try:
            j = pygame.joystick.Joystick(index)
            self.joys[j.get_instance_id()] = j
        except pygame.error:
            pass

    def make(self, spec):
        if spec == "kbm":
            return KeyboardMouse()
        if spec == "kbl":
            return KeyboardOnly("left")
        if spec == "kbr":
            return KeyboardOnly("right")
        return Gamepad(self.joys[spec[1]])

    @staticmethod
    def label(spec):
        return {"kbm": "Teclado + Mouse", "kbl": "Teclado izquierdo (WASD)", "kbr": "Teclado derecho (IJKL)"}.get(spec, "Mando")
