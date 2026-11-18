"""Música y efectos de sonido.

Todos los sonidos se SINTETIZAN por código (no necesitas archivos). Si quieres usar los
tuyos, copia a assets/snd/ archivos con el mismo nombre (wav/ogg), por ejemplo:
    shoot_ak47.wav, explosion.ogg, reload.wav, music_menu.ogg, music_map1.ogg ...
y reemplazarán al sonido generado.
"""
import array
import math
import os
import random
import threading

import pygame

from settings import SND_DIR

SCALES = {
    "minor": [0, 2, 3, 5, 7, 8, 10],
    "major": [0, 2, 4, 5, 7, 9, 11],
    "phrygian": [0, 1, 3, 5, 7, 8, 10],
}
# nombre: (bpm, nota raíz MIDI, escala, progresión de grados, semilla)
TRACKS = {
    "menu": (118, 57, "minor", [0, 5, 3, 4], 1),
    "map1": (128, 60, "major", [0, 4, 5, 3], 2),
    "map2": (100, 52, "phrygian", [0, 1, 0, 6], 3),
    "map3": (132, 55, "minor", [0, 3, 4, 0], 4),
    "map4": (140, 57, "minor", [0, 5, 6, 4], 5),
    "map5": (150, 50, "phrygian", [0, 0, 1, 6], 6),
    "boss": (162, 48, "minor", [0, 1, 0, 4], 7),
}


class Audio:
    def __init__(self, music_vol=0.5, sfx_vol=0.8):
        self.ok = False
        self.sfx = {}
        self.music_cache = {}
        self.music_vol = music_vol
        self.sfx_vol = sfx_vol
        self._want = None
        self._playing = None
        self._gen = set()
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
        # reemplazos por archivos del usuario
        for name in list(self.sfx) + ["music_menu"]:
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
    def _freq(self, midi):
        return 440.0 * 2 ** ((midi - 69) / 12)

    def _make_music(self, name):
        bpm, root, scale, prog, seed = TRACKS[name]
        sc = SCALES[scale]
        rng = random.Random(seed)
        R = self.rate
        step = 60.0 / bpm / 4
        steps = 64
        n = int(step * steps * R)
        buf = [0.0] * n
        cache = {}

        def note(f, d, kind, vol, decay, duty=0.5):
            k = (round(f, 1), d, kind, vol, decay, duty)
            if k not in cache:
                cache[k] = self.tone(f, d, kind, vol, decay, 0, duty)
            return cache[k]

        def add(w, t0):
            for i, v in enumerate(w):
                j = t0 + i
                if j >= n:
                    break
                buf[j] += v

        def degree(d, octave=0):
            return root + sc[d % 7] + 12 * (d // 7) + 12 * octave

        kick = self.tone(120, .16, "sine", .7, 6, -90)
        snare = self._mixdown(self.noise(.12, .35, 8, .6), self.tone(190, .09, "tri", .25, 6))
        hat = self.noise(.03, .16, 6, .9)
        style = seed % 3
        arp_patterns = [[0, 2, 4, 7, 4, 2, 7, 4], [0, 4, 2, 7, 0, 4, 9, 7], [0, 7, 4, 7, 2, 9, 4, 7]]
        for s in range(steps):
            t0 = int(s * step * R)
            ch = prog[(s // 16) % len(prog)]
            if s % 2 == 0:  # bajo
                add(note(self._freq(degree(ch, -2)), step * 1.7, "square", .22, 3, .45), t0)
            if s % 4 == 0:
                add(kick, t0)
            if s % 8 == 4:
                add(snare, t0)
            if s % 2 == 1:
                add(hat, t0)
            pat = arp_patterns[style]
            d = ch + pat[s % len(pat)]
            add(note(self._freq(degree(d, 1)), step * 1.4, "square", .13, 4, .25), t0)
            if s % 16 == 0:  # acorde sostenido suave
                add(note(self._freq(degree(ch + 2, 0)), step * 12, "tri", .12, 1.2), t0)
        return buf

    def play_music(self, name):
        if not self.ok or name == self._want:
            return
        self._want = name
        if name in self.music_cache:
            return
        if name not in self._gen:
            self._gen.add(name)
            threading.Thread(target=self._gen_music, args=(name,), daemon=True).start()

    def _gen_music(self, name):
        snd = None
        for ext in (".ogg", ".wav", ".mp3"):
            p = os.path.join(SND_DIR, f"music_{name}{ext}")
            if os.path.exists(p):
                try:
                    snd = pygame.mixer.Sound(p)
                    break
                except Exception:
                    pass
        if snd is None:
            snd = self._snd(self._make_music(name))
        self.music_cache[name] = snd

    def stop_music(self):
        self._want = None

    def update(self):
        """Llamar cada frame: arranca/cambia la pista pedida cuando esté lista."""
        if not self.ok:
            return
        ch = pygame.mixer.Channel(0)
        if self._want != self._playing:
            if self._want is None:
                ch.fadeout(300)
                self._playing = None
            elif self._want in self.music_cache:
                ch.play(self.music_cache[self._want], loops=-1, fade_ms=400)
                self._playing = self._want
        ch.set_volume(self.music_vol * 0.55 * self.duck)
