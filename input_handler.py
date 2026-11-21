"""entrada básica por teclado y mouse para una partida de pc."""
import pygame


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
        self.aim_angle = None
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


class InputManager:
    """fabrica el único dispositivo de entrada disponible para pc."""
    def __init__(self):
        pass

    def make(self, spec):
        return KeyboardMouse()

    @staticmethod
    def label(spec):
        return "Teclado + Mouse"
