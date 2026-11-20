"""Efectos de sonido y reproducción de la música del juego."""
import array
import math
import os
import random

import pygame

from settings import SND_DIR

class Audio:
    def __init__(self, music_vol=0.5, sfx_vol=0.8):
        self.ok = False
        self.sfx = {}
        self.music_vol = music_vol
        self.sfx_vol = sfx_vol
        self._want = None
        self._music_index = 0
        self._music_playing = False
        self.music_paths = [
            os.path.join(SND_DIR, "01.mp3"),
            os.path.join(SND_DIR, "02.mp3"),
        ]
        self.duck = 1.0
        self.rate, self.chan = 22050, 1
        try:
            pygame.mixer.init(22050, -16, 1, 512, allowedchanges=0)
            pygame.mixer.set_num_channels(24)
            pygame.mixer.set_reserved(2)
            self.rate, _, self.chan = pygame.mixer.get_init()
            self.ok = True
        except Exception as e:  # sin audio disponible: el juego sigue funcionando
            print("[audio] desactivado:", e)
        self._jet = None
        self._jet_on = False
        if self.ok:
            self._build_sfx()

    # ------------------------------------------------------------ síntesis
    def _snd(self, samples):
        buf = array.array("h")
        two = self.chan == 2
        for v in samples:
            i = int(max(-1.0, min(1.0, v)) * 30000)
            buf.append(i)
            if two:
                buf.append(i)
        return pygame.mixer.Sound(buffer=buf.tobytes())

    def tone(self, f, d, kind="square", vol=0.5, decay=4.0, sweep=0.0, duty=0.5):
        R = self.rate
        n = int(R * d)
        out = [0.0] * n
        ph = 0.0
        for i in range(n):
            t = i / R
            ph += (f + sweep * t / d) / R
            x = ph % 1.0
            if kind == "square":
                v = 1.0 if x < duty else -1.0
            elif kind == "tri":
                v = 4 * abs(x - 0.5) - 1
            elif kind == "saw":
                v = 2 * x - 1
            else:
                v = math.sin(6.2831853 * x)
            out[i] = v * math.exp(-decay * t / d) * min(1.0, t / 0.002) * vol
        return out

    def noise(self, d, vol=0.5, decay=5.0, lp=1.0):
        n = int(self.rate * d)
        y = 0.0
        out = [0.0] * n
        for i in range(n):
            y += (random.uniform(-1, 1) - y) * lp
            out[i] = y * vol * math.exp(-decay * i / n)
        return out

    @staticmethod
    def mix(*parts):
        items = [(p, 0.0) if isinstance(p, list) else p for p in parts]
        return items

    def _mixdown(self, *parts):
        R = self.rate
        items = [(p, 0) if isinstance(p, list) else (p[0], int(p[1] * R)) for p in parts]
        n = max(off + len(s) for s, off in items)
        out = [0.0] * n
        for s, off in items:
            for i, v in enumerate(s):
                out[off + i] += v
        return out

    def _build_sfx(self):
        T, N, M = self.tone, self.noise, self._mixdown
        recipes = {
            "shoot_pistol": lambda: M(T(520, .1, "square", .35, 8, -360), N(.07, .4, 10, .5)),
            "shoot_uzi": lambda: M(T(720, .06, "square", .3, 10, -420), N(.05, .35, 12, .6)),
            "shoot_ak47": lambda: M(T(260, .1, "saw", .4, 8, -120), N(.09, .5, 9, .4)),
            "shoot_shotgun": lambda: M(N(.26, .85, 6, .25), T(120, .22, "saw", .5, 6, -70)),
            "shoot_sniper": lambda: M(N(.42, .8, 5, .2), T(90, .4, "sine", .7, 4, -50), T(1200, .05, "square", .2, 10, -900)),
            "shoot_bazooka": lambda: M(N(.4, .5, 3, .15), T(200, .35, "saw", .4, 3, -120)),
            "shoot_flamethrower": lambda: N(.12, .3, 2, .3),
            "shoot_minigun": lambda: M(T(380, .05, "square", .28, 9, -150), N(.05, .4, 10, .5)),
            "reload": lambda: M(T(900, .03, "square", .22, 8), (T(500, .05, "square", .22, 6), .22), (T(1100, .04, "square", .22, 8), .5)),
            "empty": lambda: T(300, .04, "square", .25, 6),
            "explosion": lambda: M(N(.9, .9, 3.2, .08), T(70, .8, "sine", .8, 3, -40)),
            "hit": lambda: M(T(220, .06, "square", .3, 10, -100), N(.04, .3, 10, .6)),
            "hurt": lambda: T(330, .18, "saw", .35, 5, -180),
            "death": lambda: M(T(400, .5, "saw", .4, 3, -330), N(.3, .3, 5, .3)),
            "pickup": lambda: M(T(600, .07, "square", .28, 3), (T(900, .1, "square", .28, 3), .07)),
            "powerup": lambda: M(T(500, .08, "square", .25, 2), (T(660, .08, "square", .25, 2), .08), (T(800, .08, "square", .25, 2), .16), (T(1000, .2, "square", .25, 3), .24)),
            "grenade": lambda: N(.12, .3, 6, .3),
            "bounce": lambda: T(260, .05, "sine", .4, 6),
            "melee": lambda: N(.1, .5, 8, .35),
            "spawn": lambda: T(300, .3, "sine", .4, 2, 600),
            "ui_move": lambda: T(700, .04, "square", .16, 6),
            "ui_click": lambda: M(T(500, .06, "square", .2, 3), (T(800, .08, "square", .2, 3), .05)),
            "beep": lambda: T(660, .15, "square", .28, 3),
            "go": lambda: T(990, .4, "square", .3, 2),
            "wave": lambda: M(T(220, .5, "saw", .35, 2, 330), N(.4, .15, 2, .1)),
            "win": lambda: M(T(523, .15, "square", .28, 2), (T(659, .15, "square", .28, 2), .15), (T(784, .15, "square", .28, 2), .3), (T(1047, .5, "square", .3, 3), .45)),
            "lose": lambda: M(T(400, .25, "saw", .3, 2), (T(330, .25, "saw", .3, 2), .25), (T(262, .6, "saw", .3, 3), .5)),
            "land": lambda: N(.08, .3, 8, .2),
            "shield": lambda: M(T(900, .1, "sine", .3, 5, 300), N(.05, .2, 8, .6)),
        }
        for name, fn in recipes.items():
            self.sfx[name] = self._snd(fn())
        self._jet = self._snd(self.noise(.5, .32, 0.0, .16))
        # Reemplazos opcionales de efectos por archivos del usuario
        for name in list(self.sfx):
            for ext in (".wav", ".ogg"):
                p = os.path.join(SND_DIR, name + ext)
                if os.path.exists(p) and not name.startswith("music_"):
                    try:
                        self.sfx[name] = pygame.mixer.Sound(p)
                    except Exception:
                        pass

    # ------------------------------------------------------------ reproducción
    def play(self, name, vol=1.0):
        if not self.ok:
            return
        snd = self.sfx.get(name)
        if snd is None:
            return
        ch = snd.play()
        if ch:
            ch.set_volume(max(0.0, min(1.0, vol * self.sfx_vol)))

    def set_jet(self, level):
        """level 0..1: volumen del rugido de los jetpacks (canal reservado 1)."""
        if not self.ok:
            return
        ch = pygame.mixer.Channel(1)
        if level > 0.01:
            if not self._jet_on:
                ch.play(self._jet, loops=-1)
                self._jet_on = True
            ch.set_volume(min(1.0, level) * 0.45 * self.sfx_vol)
        elif self._jet_on:
            ch.fadeout(120)
            self._jet_on = False

    # ------------------------------------------------------------ música
    def play_music(self, name=None):
        if not self.ok:
            return
        self._want = True
        if not self._music_playing:
            self._start_current_music()

    def _start_current_music(self):
        if not self._want or not self.ok:
            return
        path = self.music_paths[self._music_index]
        if not os.path.exists(path):
            print(f"[audio] música no encontrada: {path}")
            return
        try:
            pygame.mixer.music.load(path)
            pygame.mixer.music.set_volume(self.music_vol * self.duck)
            pygame.mixer.music.play()
            self._music_playing = True
        except Exception as e:
            print("[audio] no se pudo reproducir música:", e)
            self._music_playing = False

    def stop_music(self):
        self._want = None

    def update(self):
        if not self.ok:
            return
        pygame.mixer.music.set_volume(self.music_vol * self.duck)
        if self._want is None:
            if self._music_playing:
                pygame.mixer.music.fadeout(300)
                self._music_playing = False
            return
        if not self._music_playing or not pygame.mixer.music.get_busy():
            if self._music_playing:
                self._music_index = (self._music_index + 1) % len(self.music_paths)
            self._start_current_music()
