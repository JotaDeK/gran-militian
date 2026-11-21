"""Interfaz gráfica: texto, barras, menús, HUD, mejoras y fondo del menú."""
import math

import pygame
from pygame.math import Vector2

from settings import (C_BLUE, C_DARK, C_GREEN, C_ORANGE, C_PANEL, C_RED, C_SLATE, C_WHITE, C_YELLOW,
                      SCREEN_H, SCREEN_W, STORY_WAVES, UPGRADES)

_fonts, _texts = {}, {}


def get_font(size, bold=True):
    k = (size, bold)
    f = _fonts.get(k)
    if f is None:
        try:
            f = pygame.font.SysFont("trebuchetms,verdana,dejavusans,arial", size, bold=bold)
        except Exception:
            f = pygame.font.Font(None, size)
        _fonts[k] = f
    return f


def render_text(text, size, color, outline=(10, 14, 20), bold=True):
    key = (text, size, color, outline, bold)
    s = _texts.get(key)
    if s is None:
        f = get_font(size, bold)
        base = f.render(text, True, color)
        if outline:
            o = max(1, size // 14)
            w, h = base.get_size()
            s = pygame.Surface((w + 2 * o, h + 2 * o), pygame.SRCALPHA)
            ol = f.render(text, True, outline)
            for dx, dy in ((-o, 0), (o, 0), (0, -o), (0, o), (-o, -o), (o, o), (-o, o), (o, -o)):
                s.blit(ol, (o + dx, o + dy))
            s.blit(base, (o, o))
        else:
            s = base
        if len(_texts) > 700:
            _texts.clear()
        _texts[key] = s
    return s


def draw_text(surf, text, size, color, pos, anchor="topleft", outline=(10, 14, 20), bold=True):
    s = render_text(str(text), size, tuple(color), outline, bold)
    r = s.get_rect(**{anchor: (int(pos[0]), int(pos[1]))})
    surf.blit(s, r)
    return r


def panel(surf, rect, color=(20, 30, 40), alpha=200, radius=10, border=None):
    rect = pygame.Rect(rect)
    s = pygame.Surface(rect.size, pygame.SRCALPHA)
    pygame.draw.rect(s, (*color, alpha), s.get_rect(), border_radius=radius)
    if border:
        pygame.draw.rect(s, border, s.get_rect(), 2, border_radius=radius)
    surf.blit(s, rect)


def bar(surf, rect, frac, color, back=(36, 40, 50)):
    rect = pygame.Rect(rect)
    pygame.draw.rect(surf, back, rect, border_radius=3)
    f = max(0.0, min(1.0, frac))
    if f > 0:
        pygame.draw.rect(surf, color, (rect.x, rect.y, max(2, int(rect.w * f)), rect.h), border_radius=3)
    pygame.draw.rect(surf, (10, 12, 18), rect, 1, border_radius=3)


def heart(surf, x, y, s=7, color=C_RED):
    pygame.draw.circle(surf, color, (x - s // 2, y), s // 2 + 1)
    pygame.draw.circle(surf, color, (x + s // 2, y), s // 2 + 1)
    pygame.draw.polygon(surf, color, [(x - s - 1, y + 1), (x + s + 1, y + 1), (x, y + s + 3)])


def fmt_time(t):
    t = max(0, int(t))
    return f"{t // 60:02d}:{t % 60:02d}"


# ------------------------------------------------------------------ menús
class MItem:
    def __init__(self, label, kind="button", action=None, options=None, index=0, on_change=None,
                 value=0.0, text="", maxlen=14, enabled=True):
        self.label, self.kind, self.action = label, kind, action
        self.options, self.index, self.on_change = options or [], index, on_change
        self.value, self.text, self.maxlen, self.enabled = value, text, maxlen, enabled


class Menu:
    def __init__(self, items, title=None, center=(SCREEN_W // 2, 400), width=480, item_h=50, gap=10, audio=None,
                 on_back=None, sel=0, scrollable=False, viewport=None):
        self.items, self.title, self.audio, self.on_back = items, title, audio, on_back
        self.width, self.item_h, self.gap = width, item_h, gap
        total = len(items) * (item_h + gap) - gap
        top = center[1] - total // 2
        self.rects = [pygame.Rect(center[0] - width // 2, top + i * (item_h + gap), width, item_h) for i in range(len(items))]
        self.scrollable = scrollable
        self.viewport = pygame.Rect(viewport) if viewport else None
        self.scroll = 0
        self.scroll_max = 0
        if self.viewport and self.rects:
            content_top = self.rects[0].top
            content_bottom = self.rects[-1].bottom
            self.scroll_max = max(0, content_bottom - self.viewport.bottom,
                                  content_top - self.viewport.top)
        self.base_rects = [r.copy() for r in self.rects]
        self.sel = min(sel, len(items) - 1)
        self.editing = False
        self._latch = {}
        self.t = 0.0

    def _snd(self, n):
        if self.audio:
            self.audio.play(n, 0.8)

    def visible_rects(self):
        if not self.scrollable or not self.viewport:
            return self.base_rects
        return [r.move(0, -self.scroll) for r in self.base_rects]

    def ensure_selected_visible(self):
        if not self.scrollable or not self.viewport or not self.base_rects:
            return
        r = self.base_rects[self.sel].move(0, -self.scroll)
        if r.top < self.viewport.top:
            self.scroll = max(0, self.scroll - (self.viewport.top - r.top))
        elif r.bottom > self.viewport.bottom:
            self.scroll = min(self.scroll_max, self.scroll + (r.bottom - self.viewport.bottom))

    def set_scroll(self, amount):
        if not self.scrollable:
            return
        self.scroll = max(0, min(self.scroll_max, self.scroll + amount))

    def move(self, d):
        n = len(self.items)
        for _ in range(n):
            self.sel = (self.sel + d) % n
            if self.items[self.sel].enabled:
                break
        self._snd("ui_move")
        self.ensure_selected_visible()

    def change(self, d):
        it = self.items[self.sel]
        if it.kind == "select" and it.options:
            it.index = (it.index + d) % len(it.options)
            self._snd("ui_move")
            if it.on_change:
                it.on_change(it.index)
        elif it.kind == "slider":
            it.value = max(0.0, min(1.0, it.value + d * 0.1))
            self._snd("ui_move")
            if it.on_change:
                it.on_change(it.value)

    def activate(self):
        it = self.items[self.sel]
        if not it.enabled:
            return
        self._snd("ui_click")
        if it.kind == "text":
            self.editing = not self.editing
        elif it.kind == "select":
            self.change(1)
        elif it.kind == "toggle":
            it.index = 1 - it.index
            if it.on_change:
                it.on_change(it.index)
        elif it.action:
            it.action()

    def handle(self, e):
        if e.type == pygame.MOUSEWHEEL and self.scrollable:
            # rueda arriba/abajo con desplazamiento suave por pasos.
            self.set_scroll(-e.y * 38)
        if e.type == pygame.MOUSEMOTION:
            for i, r in enumerate(self.visible_rects()):
                if r.collidepoint(e.pos) and i != self.sel and self.items[i].enabled:
                    self.sel = i
                    self._snd("ui_move")
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            for i, r in enumerate(self.visible_rects()):
                if r.collidepoint(e.pos) and self.items[i].enabled:
                    self.sel = i
                    it = self.items[i]
                    if it.kind in ("select", "slider"):
                        self.change(-1 if e.pos[0] < r.centerx else 1)
                    else:
                        self.activate()
        elif e.type == pygame.KEYDOWN:
            if self.editing:
                it = self.items[self.sel]
                if e.key in (pygame.K_RETURN, pygame.K_ESCAPE, pygame.K_KP_ENTER):
                    self.editing = False
                elif e.key == pygame.K_BACKSPACE:
                    it.text = it.text[:-1]
                elif e.unicode and e.unicode.isprintable() and len(it.text) < it.maxlen:
                    it.text += e.unicode
                if it.on_change:
                    it.on_change(it.text)
                return
            if e.key in (pygame.K_UP, pygame.K_w):
                self.move(-1)
            elif e.key in (pygame.K_DOWN, pygame.K_s):
                self.move(1)
            elif e.key in (pygame.K_LEFT, pygame.K_a):
                self.change(-1)
            elif e.key in (pygame.K_RIGHT, pygame.K_d):
                self.change(1)
            elif e.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
                self.activate()
            elif e.key == pygame.K_ESCAPE and self.on_back:
                self.on_back()

    def draw(self, surf, dt=0.0):
        self.t += dt
        if self.title:
            draw_text(surf, self.title, 40, C_WHITE, (SCREEN_W // 2, self.rects[0].top - 52), "center")
        visible = self.visible_rects()
        for i, (it, r) in enumerate(zip(self.items, visible)):
            if self.viewport and not self.viewport.colliderect(r):
                continue
            sel = i == self.sel
            col = C_ORANGE if sel else C_SLATE
            if not it.enabled:
                col = (60, 66, 76)
            rr = r.inflate(10, 4) if sel else r
            pygame.draw.rect(surf, (10, 14, 20), rr.move(0, 3), border_radius=9)
            pygame.draw.rect(surf, col, rr, border_radius=9)
            pygame.draw.rect(surf, (12, 16, 22), rr, 2, border_radius=9)
            tc = C_DARK if sel else C_WHITE
            if not it.enabled:
                tc = (130, 136, 146)
            if it.kind in ("button",):
                draw_text(surf, it.label, 24, tc, rr.center, "center", outline=None)
            elif it.kind in ("select", "toggle"):
                val = it.options[it.index] if it.options else ""
                draw_text(surf, f"{it.label}:", 21, tc, (rr.x + 16, rr.centery), "midleft", outline=None)
                draw_text(surf, val, 20 if len(val) < 17 else 16, tc, (rr.right - 130, rr.centery), "center", outline=None)
                if it.kind == "select":
                    for sx, d in ((rr.right - 245, -1), (rr.right - 30, 1)):
                        pygame.draw.polygon(surf, tc, [(sx + d * 6, rr.centery), (sx - d * 6, rr.centery - 8), (sx - d * 6, rr.centery + 8)])
            elif it.kind == "slider":
                draw_text(surf, f"{it.label}:", 21, tc, (rr.x + 16, rr.centery), "midleft", outline=None)
                bar(surf, (rr.right - 250, rr.centery - 7, 220, 14), it.value, C_DARK if sel else C_ORANGE, (30, 36, 46))
            elif it.kind == "text":
                caret = "_" if (self.editing and sel and int(self.t * 2) % 2 == 0) else ""
                draw_text(surf, f"{it.label}:", 21, tc, (rr.x + 16, rr.centery), "midleft", outline=None)
                draw_text(surf, it.text + caret, 22, tc, (rr.right - 130, rr.centery), "center", outline=None)
        if self.scrollable and self.scroll_max > 0 and self.viewport:
            # deslizador lateral visible para saber dónde está la lista.
            track = pygame.Rect(self.viewport.right + 12, self.viewport.top, 10, self.viewport.height)
            pygame.draw.rect(surf, (28, 36, 46), track, border_radius=5)
            thumb_h = max(34, int(track.h * track.h / (track.h + self.scroll_max)))
            thumb_y = track.y + int((track.h - thumb_h) * (self.scroll / self.scroll_max))
            pygame.draw.rect(surf, C_ORANGE, (track.x, thumb_y, track.w, thumb_h), border_radius=5)


# ------------------------------------------------------------------ fondo del menú
class MenuBackground:
    def __init__(self, atlas):
        from level import Background
        from particles import ParticleSystem
        self.atlas = atlas
        self.bg = Background("meadow", SCREEN_H)
        self.fx = ParticleSystem()
        self.t = 0.0

    def _soldier(self, surf, skin, weapon, pos, face, ang, k=2.0):
        a = self.atlas
        from sprites import blit_rotated
        flip = face < 0
        img = a.get(f"{skin}_idle", flip_x=flip, scale=k)
        piv = a.pivot(f"{skin}_idle", flip_x=flip, scale=k)
        surf.blit(img, (pos[0] - piv.x, pos[1] - piv.y))
        so = a.offset(f"{skin}_idle", "shoulder", scale=k)
        sh = Vector2(pos[0] + so.x * face, pos[1] + so.y)
        arm = a.get(f"{skin}_arm", flip_y=flip, scale=k)
        blit_rotated(surf, arm, sh, a.pivot(f"{skin}_arm", flip_y=flip, scale=k), -math.degrees(ang))
        hand = a.offset(f"{skin}_arm", "hand", scale=k).x
        grip = sh + Vector2(math.cos(ang), math.sin(ang)) * hand
        w = a.get(weapon, flip_y=flip, scale=k)
        blit_rotated(surf, w, grip, a.pivot(weapon, flip_y=flip, scale=k), -math.degrees(ang))

    def draw(self, surf, dt):
        self.t += dt
        self.bg.draw(surf, (self.t * 40, 0), self.t)
        side, skin, x = 1, "p1", SCREEN_W // 2
        y = 540 + math.sin(self.t * 2) * 14
        ang = -0.15 + math.sin(self.t * 1.3) * 0.1
        self._soldier(surf, skin, "wpn_ak47", (x, y), side, ang)
        self.fx.jet((x - 24, y - 28), (0, 0), 2.0)
        self.fx.update(dt)
        self.fx.draw(surf, (0, 0))


def draw_title(surf, t, sub=None):
    y = 118 + math.sin(t * 2) * 5
    draw_text(surf, "GRAND-MILITIA", 92, C_ORANGE, (SCREEN_W // 2, y), "center", outline=(30, 16, 4))
    if sub:
        draw_text(surf, sub, 28, C_WHITE, (SCREEN_W // 2, y + 62), "center")


# ------------------------------------------------------------------ vignette
_vig = {}


def vignette(color, strength):
    k = color
    if k not in _vig:
        small = pygame.Surface((80, 45), pygame.SRCALPHA)
        for y in range(45):
            for x in range(80):
                d = math.hypot((x - 40) / 40, (y - 22.5) / 22.5)
                a = max(0.0, min(1.0, (d - 0.55) / 0.75)) ** 1.6
                small.set_at((x, y), (*color, int(255 * a)))
        _vig[k] = pygame.transform.smoothscale(small, (SCREEN_W, SCREEN_H))
    s = _vig[k]
    s.set_alpha(int(255 * strength))
    return s


# ------------------------------------------------------------------ HUD
def _panel_player(surf, p, x, y, match):
    W, H = 340, 92
    panel(surf, (x, y, W, H), C_PANEL, 190, 12, (60, 80, 100))
    col = (110, 190, 255) if p.idx == 0 or match.online else (255, 130, 110)
    label = p.name.upper() if match.online else f"P{p.idx + 1}  {p.name.upper()}"
    draw_text(surf, label, 20, col, (x + 12, y + 6))
    frac = p.hp / max(1, p.max_hp)
    hcol = C_GREEN if frac > 0.5 else C_YELLOW if frac > 0.25 else C_RED
    bar(surf, (x + 12, y + 34, 200, 12), frac, hcol)
    draw_text(surf, f"HP {int(math.ceil(p.hp))}", 15, hcol, (x + 220, y + 40), "midleft")
    bar(surf, (x + 12, y + 50, 200, 9), p.fuel / p.max_fuel, (240, 190, 20) if not p.jet_locked else (200, 90, 40))
    draw_text(surf, "JET", 13, C_YELLOW, (x + 220, y + 55), "midleft")
    if p.shield > 0:
        bar(surf, (x + 270, y + 40, 60, 8), p.shield / 60, (100, 170, 255))
    w = p.weapon
    if w:
        if w.reloading:
            txt = f"{w.d.name}  RECARGANDO"
        else:
            txt = f"{w.d.name}  {w.ammo}/{w.reserve if w.reserve < 999 else '∞'}"
        draw_text(surf, f"{txt}   G x{p.grenades}", 18, C_YELLOW, (x + 12, y + 66))
    if p.lives is not None:
        for i in range(p.lives):
            heart(surf, x + W - 24 - i * 22, y + 16, 6)
    if p.nitro_t > 0 or p.invis_t > 0:
        draw_text(surf, "NITRO" if p.nitro_t > 0 else "INVISIBLE", 13, (200, 140, 255), (x + W - 12, y + 70), "topright")


def draw_hud(surf, m):
    local = m.local_player
    # online: sólo el panel propio (con 10 jugadores los paneles se superponían)
    hud_players = [local] if (m.online and local is not None) else ([] if m.online else m.players)
    for p in hud_players:
        x = 14 if (p.idx == 0 or m.online) else SCREEN_W - 14 - 340
        _panel_player(surf, p, x, 12, m)
    # panel central
    panel(surf, (SCREEN_W // 2 - 150, 12, 300, 66), C_SLATE, 215, 12, (60, 80, 100))
    cx = SCREEN_W // 2
    n = len([e for e in m.enemies if not e.dead]) + len(m.queue)
    if m.mode == "pvp":
        draw_text(surf, "PVP POR TIEMPO", 24, C_WHITE, (cx, 32), "center")
        draw_text(surf, f"Tiempo {fmt_time(m.pvp_time)}", 17, C_YELLOW, (cx, 60), "center")
    elif m.mode == "coop_story":
        draw_text(surf, f"COOPERATIVO · OLEADA {max(1, m.wave)} / {STORY_WAVES}", 22, C_WHITE, (cx, 32), "center")
        draw_text(surf, f"Enemigos: {n}     Jugadores: {len(m.players)}", 17, (200, 215, 230), (cx, 60), "center")
    elif m.mode == "arena_online":
        draw_text(surf, "ARENA ONLINE", 24, C_WHITE, (cx, 32), "center")
        draw_text(surf, f"Jugadores: {len(m.players)}", 17, (200, 215, 230), (cx, 60), "center")
    else:
        draw_text(surf, f"HISTORIA · OLEADA {max(1, m.wave)} / {STORY_WAVES}", 24, C_WHITE, (cx, 32), "center")
        draw_text(surf, f"Enemigos: {n}     {fmt_time(m.t)} / {fmt_time(m.story_seconds)}",
                  17, (200, 215, 230), (cx, 60), "center")
    # jefe
    b = m.boss
    if b is not None and not b.dead:
        w = 560
        x = cx - w // 2
        panel(surf, (x - 8, 88, w + 16, 40), C_PANEL, 200, 8, (120, 40, 40))
        draw_text(surf, "COMANDANTE", 15, (255, 190, 80), (cx, 96), "midtop")
        bar(surf, (x, 112, w, 10), b.hp / b.max_hp, C_RED)
    # reaparición
    for p in hud_players:
        if p.dead:
            xx = SCREEN_W // 2
            if p.eliminated:
                draw_text(surf, "ELIMINADO", 34, C_RED, (xx, SCREEN_H // 2 - 40), "center")
            else:
                draw_text(surf, f"Reapareces en {max(1, math.ceil(p.respawn_t))}", 30, C_WHITE, (xx, SCREEN_H // 2 - 40), "center")
    # anuncios
    y = 170
    for text, color, size, life, maxlife in m.announcements:
        k = life / maxlife
        sz = int(size * (1 + 0.35 * max(0, k - 0.85) * 6.0))
        draw_text(surf, text, sz, color, (cx, y), "center")
        y += size + 6
    if m.banner:
        txt, sub, life, maxlife = m.banner
        k = min(1.0, (maxlife - life) * 4, life * 3)
        yy = int(SCREEN_H * 0.32 - (1 - k) * 30)
        draw_text(surf, txt, int(72 * (0.8 + 0.2 * k)), C_ORANGE, (cx, yy), "center", outline=(40, 20, 4))
        draw_text(surf, sub, 26, C_WHITE, (cx, yy + 54), "center")
    # cuenta regresiva
    if m.phase == "countdown":
        n = math.ceil(m.phase_t)
        frac = m.phase_t - int(m.phase_t)
        if m.phase_t > 0.05:
            draw_text(surf, str(n) if n <= 3 else "¡PREPÁRATE!", int(150 * (0.7 + 0.5 * frac)), C_YELLOW, (cx, SCREEN_H // 2 - 60), "center")
    # viñeta de daño / vida baja
    hurt = max((getattr(p, "hurt_t", 0) for p in hud_players), default=0)
    low = min((p.hp / max(1, p.max_hp) for p in hud_players if not p.dead), default=1)
    if hurt > 0:
        surf.blit(vignette((220, 20, 20), min(1.0, hurt * 2.2)), (0, 0))
    elif low < 0.3:
        surf.blit(vignette((200, 0, 0), 0.35 + 0.25 * math.sin(m.t * 6)), (0, 0))
    else:
        surf.blit(vignette((0, 0, 0), 0.55), (0, 0))


# ------------------------------------------------------------------ mejoras entre oleadas
UP_COLORS = {"hp": C_RED, "fuel": C_YELLOW, "mag": C_ORANGE, "reload": C_BLUE, "gren": (110, 190, 90), "dmg": (230, 90, 200)}
UP_ICON = {"hp": "+", "fuel": "^", "mag": "||", "reload": "R", "gren": "G", "dmg": "x"}


def upgrade_rects(n=3):
    w, h, gap = 300, 280, 36
    total = n * w + (n - 1) * gap
    x0 = SCREEN_W // 2 - total // 2
    return [pygame.Rect(x0 + i * (w + gap), 250, w, h) for i in range(n)]


def draw_upgrade(surf, m, sel, t):
    surf.blit(vignette((0, 0, 0), 1.0), (0, 0))
    panel(surf, (0, 0, SCREEN_W, SCREEN_H), (6, 10, 18), 150, 0)
    cur = m.upgrade_current()
    if not cur:
        if m.online:
            draw_text(surf, f"¡OLEADA {m.wave} SUPERADA!", 56, C_ORANGE, (SCREEN_W // 2, 110), "center", outline=(40, 20, 4))
            secs = max(0, int(math.ceil(getattr(m, "upgrade_deadline", 0))))
            draw_text(surf, "Esperando a que los demás elijan su mejora…", 28, C_WHITE, (SCREEN_W // 2, 300), "center")
            if secs:
                draw_text(surf, f"La siguiente oleada empieza como máximo en {secs} s", 20, (190, 205, 220),
                          (SCREEN_W // 2, 346), "center")
        return
    p, choices = cur
    draw_text(surf, f"¡OLEADA {m.wave} SUPERADA!", 56, C_ORANGE, (SCREEN_W // 2, 110), "center", outline=(40, 20, 4))
    col = (110, 190, 255) if p.idx == 0 else (255, 130, 110)
    draw_text(surf, f"{p.name}: elige una mejora", 30, col, (SCREEN_W // 2, 170), "center")
    hint = "Clic / ← → + Enter / 1-2-3"
    if m.online and getattr(m, "upgrade_deadline", 0) > 0:
        hint += f"   ·   {int(math.ceil(m.upgrade_deadline))} s"
    draw_text(surf, hint, 17, (190, 205, 220), (SCREEN_W // 2, 205), "center")
    for i, (r, key) in enumerate(zip(upgrade_rects(len(choices)), choices)):
        title, desc = UPGRADES[key]
        s = i == sel
        rr = r.inflate(16, 16) if s else r
        rr = rr.move(0, -int(4 * math.sin(t * 5)) if s else 0)
        panel(surf, rr, (24, 34, 48), 240, 16, C_ORANGE if s else (70, 90, 110))
        c = UP_COLORS[key]
        pygame.draw.circle(surf, (10, 14, 20), (rr.centerx, rr.y + 90), 50)
        pygame.draw.circle(surf, c, (rr.centerx, rr.y + 90), 44)
        draw_text(surf, UP_ICON[key], 44, C_WHITE, (rr.centerx, rr.y + 90), "center")
        draw_text(surf, title, 27, C_WHITE, (rr.centerx, rr.y + 168), "center")
        draw_text(surf, desc, 16, (200, 215, 230), (rr.centerx, rr.y + 208), "center", outline=None)
        draw_text(surf, str(i + 1), 20, C_ORANGE, (rr.x + 18, rr.y + 12))
