#!/usr/bin/env python3
"""Deny Everything: The Cat on the Keyboard.

Pure Python standard library only. A tiny supersampling raster canvas
(2x, box-downsampled for anti-aliasing) draws one frame: a huge orange
tabby sitting ON a keyboard, caught mid-typing, staring at the viewer
with enormous innocent eyes while the monitor glows with gibberish.
Writes exactly one 1024x1024 PNG.
"""
import math
import os
import struct
import sys
import zlib

SIZE = 1024
SS = 2  # supersample factor


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    """RGB canvas in design coordinates (SIZE x SIZE), rendered at SSx."""

    def __init__(self):
        self.w = SIZE * SS
        self.h = SIZE * SS
        self.buf = bytearray(self.w * self.h * 3)
        self._tables = {}

    # -- low level -----------------------------------------------------
    def _table(self, channel_value, alpha):
        key = (channel_value, alpha)
        tab = self._tables.get(key)
        if tab is None:
            inv = 255 - alpha
            tab = bytes((channel_value * alpha + v * inv) // 255
                        for v in range(256))
            self._tables[key] = tab
        return tab

    def span(self, y, x0, x1, color, alpha=255):
        """Fill one internal pixel row from x0 to x1 inclusive."""
        if y < 0 or y >= self.h:
            return
        if x0 < 0:
            x0 = 0
        if x1 >= self.w:
            x1 = self.w - 1
        if x1 < x0:
            return
        n = x1 - x0 + 1
        i = (y * self.w + x0) * 3
        j = i + n * 3
        if alpha >= 255:
            self.buf[i:j] = bytes(color) * n
        elif alpha > 0:
            for c in range(3):
                seg = bytes(self.buf[i + c:j:3])
                self.buf[i + c:j:3] = seg.translate(
                    self._table(color[c], alpha))

    # -- shapes (design coordinates) -----------------------------------
    def rect(self, x, y, w, h, color, alpha=255):
        x0, x1 = int(x * SS), int((x + w) * SS) - 1
        for yy in range(int(y * SS), int((y + h) * SS)):
            self.span(yy, x0, x1, color, alpha)

    def gradient_rect(self, x, y, w, h, top, bottom, alpha=255):
        rows = int(h * SS)
        x0, x1 = int(x * SS), int((x + w) * SS) - 1
        for r in range(rows):
            t = r / max(1, rows - 1)
            self.span(int(y * SS) + r, x0, x1, lerp(top, bottom, t), alpha)

    def rrect(self, x, y, w, h, radius, color, alpha=255):
        r = min(radius, w / 2, h / 2)
        for yy in range(int(y * SS), int((y + h) * SS)):
            cy = (yy + 0.5) / SS
            inset = 0.0
            if cy < y + r:
                dy = (y + r) - cy
                inset = r - math.sqrt(max(0.0, r * r - dy * dy))
            elif cy > y + h - r:
                dy = cy - (y + h - r)
                inset = r - math.sqrt(max(0.0, r * r - dy * dy))
            self.span(yy, int((x + inset) * SS),
                      int((x + w - inset) * SS) - 1, color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=255):
        for yy in range(int((cy - ry) * SS), int((cy + ry) * SS)):
            py = (yy + 0.5) / SS
            t = (py - cy) / ry
            if abs(t) >= 1.0:
                continue
            dx = rx * math.sqrt(1.0 - t * t)
            self.span(yy, int((cx - dx) * SS), int((cx + dx) * SS) - 1,
                      color, alpha)

    def poly(self, points, color, alpha=255):
        ys = [p[1] for p in points]
        n = len(points)
        for yy in range(int(min(ys) * SS), int(max(ys) * SS)):
            py = (yy + 0.5) / SS
            xs = []
            for i in range(n):
                x1, y1 = points[i]
                x2, y2 = points[(i + 1) % n]
                if (y1 <= py < y2) or (y2 <= py < y1):
                    xs.append(x1 + (py - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                self.span(yy, int(xs[k] * SS), int(xs[k + 1] * SS) - 1,
                          color, alpha)

    def rotated_ellipse(self, cx, cy, rx, ry, deg, color, alpha=255):
        a = math.radians(deg)
        ca, sa = math.cos(a), math.sin(a)
        pts = []
        for i in range(48):
            t = 2 * math.pi * i / 48
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
        self.poly(pts, color, alpha)

    def line(self, p1, p2, width, color, alpha=255):
        dist = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        steps = max(1, int(dist / max(1.0, width / 3.0)))
        r = width / 2.0
        for i in range(steps + 1):
            t = i / steps
            self.ellipse(p1[0] + (p2[0] - p1[0]) * t,
                          p1[1] + (p2[1] - p1[1]) * t, r, r, color, alpha)

    def polyline(self, points, width, color, alpha=255):
        for i in range(len(points) - 1):
            self.line(points[i], points[i + 1], width, color, alpha)

    def arc(self, cx, cy, rx, ry, deg0, deg1, width, color, alpha=255):
        steps = max(4, int(abs(deg1 - deg0) / 4))
        prev = None
        for i in range(steps + 1):
            a = math.radians(deg0 + (deg1 - deg0) * i / steps)
            pt = (cx + rx * math.cos(a), cy + ry * math.sin(a))
            if prev is not None:
                self.line(prev, pt, width, color, alpha)
            prev = pt

    def glow(self, cx, cy, rx, ry, color, layers=48, max_alpha=90):
        for i in range(layers, 0, -1):
            t = i / layers
            self.ellipse(cx, cy, rx * t, ry * t, color,
                          int(max_alpha * (1.0 - t) ** 1.6))

    # -- output ---------------------------------------------------------
    def downsample(self):
        """Box-downsample SSx to SIZE x SIZE, return raw RGB bytes."""
        src, w = self.buf, self.w
        out = bytearray(SIZE * SIZE * 3)
        o = 0
        for y in range(SIZE):
            row0 = (2 * y) * w * 3
            row1 = row0 + w * 3
            for x in range(SIZE):
                i = row0 + x * 6
                j = row1 + x * 6
                out[o] = (src[i] + src[i + 3] + src[j] + src[j + 3]) >> 2
                out[o + 1] = (src[i + 1] + src[i + 4] +
                              src[j + 1] + src[j + 4]) >> 2
                out[o + 2] = (src[i + 2] + src[i + 5] +
                              src[j + 2] + src[j + 5]) >> 2
                o += 3
        return bytes(out)


def write_png(path, rgb):
    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


# ----------------------------------------------------------------------
# Stroke font on a 4 x 6 grid (y down). Each glyph: list of polylines.
# ----------------------------------------------------------------------
_O = [(1, 0), (3, 0), (4, 1.5), (4, 4.5), (3, 6), (1, 6), (0, 4.5), (0, 1.5), (1, 0)]
FONT = {
    "A": [[(0, 6), (2, 0), (4, 6)], [(0.9, 4), (3.1, 4)]],
    "B": [[(0, 0), (0, 6)], [(0, 0), (2.8, 0), (4, 1.4), (2.8, 3), (0, 3)],
          [(2.8, 3), (4, 4.5), (2.8, 6), (0, 6)]],
    "C": [[(4, 1.2), (2.6, 0), (1.2, 0.4), (0, 2), (0, 4), (1.2, 5.6),
           (2.6, 6), (4, 4.8)]],
    "D": [[(0, 0), (0, 6)], [(0, 0), (2.4, 0), (4, 2), (4, 4), (2.4, 6), (0, 6)]],
    "E": [[(4, 0), (0, 0), (0, 6), (4, 6)], [(0, 3), (3, 3)]],
    "F": [[(4, 0), (0, 0), (0, 6)], [(0, 3), (3, 3)]],
    "G": [[(4, 1.2), (2.6, 0), (1.2, 0.4), (0, 2), (0, 4), (1.2, 5.6),
           (2.6, 6), (4, 5), (4, 3.2), (2.4, 3.2)]],
    "H": [[(0, 0), (0, 6)], [(4, 0), (4, 6)], [(0, 3), (4, 3)]],
    "I": [[(2, 0), (2, 6)], [(0.6, 0), (3.4, 0)], [(0.6, 6), (3.4, 6)]],
    "J": [[(4, 0), (4, 4.8), (3, 6), (1.2, 6), (0, 5)]],
    "K": [[(0, 0), (0, 6)], [(4, 0), (0.4, 3.4)], [(1.6, 2.4), (4, 6)]],
    "L": [[(0, 0), (0, 6), (4, 6)]],
    "M": [[(0, 6), (0, 0), (2, 3), (4, 0), (4, 6)]],
    "N": [[(0, 6), (0, 0), (4, 6), (4, 0)]],
    "O": [_O],
    "P": [[(0, 6), (0, 0), (2.8, 0), (4, 1.4), (2.8, 3), (0, 3)]],
    "Q": [_O, [(2.4, 4.2), (4, 6.2)]],
    "R": [[(0, 6), (0, 0), (2.8, 0), (4, 1.4), (2.8, 3), (0, 3)],
          [(2, 3), (4, 6)]],
    "S": [[(4, 1.2), (2.6, 0), (1.2, 0.4), (0.4, 2), (1.4, 3.2), (3, 3.8),
           (3.6, 5), (2.4, 6), (0, 5)]],
    "T": [[(0, 0), (4, 0)], [(2, 0), (2, 6)]],
    "U": [[(0, 0), (0, 4.4), (1.2, 6), (2.8, 6), (4, 4.4), (4, 0)]],
    "V": [[(0, 0), (2, 6), (4, 0)]],
    "W": [[(0, 0), (0.9, 6), (2, 2.6), (3.1, 6), (4, 0)]],
    "X": [[(0, 0), (4, 6)], [(4, 0), (0, 6)]],
    "Y": [[(0, 0), (2, 3), (4, 0)], [(2, 3), (2, 6)]],
    "Z": [[(0, 0), (4, 0), (0, 6), (4, 6)]],
    "0": [_O],
    "1": [[(1, 1.2), (2.4, 0), (2.4, 6)], [(1, 6), (3.6, 6)]],
    "2": [[(0.4, 1.4), (1.4, 0), (3, 0.2), (3.8, 1.8), (0, 6), (4, 6)]],
    "3": [[(0.4, 1), (2.6, 0), (3.8, 1.4), (2.6, 3), (1.2, 3)],
          [(2.6, 3), (3.8, 4.6), (2.6, 6), (0.4, 5.2)]],
    "4": [[(2.8, 6), (2.8, 0), (0, 4.2), (4, 4.2)]],
    "5": [[(4, 0), (0.6, 0), (0.4, 2.6), (2.8, 2.4), (3.8, 4), (2.8, 6),
           (0.4, 5.4)]],
    "6": [[(3.6, 1), (1.6, 0.4), (0.4, 2.4), (0.2, 4.6), (1.4, 6),
           (3, 5.8), (3.8, 4.4), (2.6, 3), (0.4, 3.4)]],
    "7": [[(0, 0), (4, 0), (1.6, 6)]],
    "8": [[(2, 3), (0.8, 2.8), (0.6, 1), (2, 0), (3.4, 1), (3.2, 2.8),
           (2, 3), (3.6, 3.4), (3.6, 5.2), (2, 6), (0.4, 5.2), (0.4, 3.4),
           (2, 3)]],
    "9": [[(0.4, 5), (2.4, 5.6), (3.6, 3.6), (3.8, 1.4), (2.6, 0),
           (1, 0.2), (0.2, 1.6), (1.4, 3), (3.6, 2.6)]],
    ";": [[(2, 1.2), (2, 1.4)], [(2.4, 3.6), (1.8, 5.4)]],
    ":": [[(2, 1.4), (2, 1.6)], [(2, 4.6), (2, 4.8)]],
    "!": [[(2, 0), (2, 4)], [(2, 5.4), (2, 5.6)]],
    "?": [[(0.6, 1.4), (1.8, 0), (3.2, 0.4), (3.6, 1.8), (2, 3.2), (2, 4.2)],
          [(2, 5.4), (2, 5.6)]],
    "@": [[(3.6, 4.6), (3.6, 2), (2.6, 0.6), (1.2, 0.8), (0.2, 2.6),
           (0.8, 5), (2.4, 5.8), (4, 5)],
          [(2.8, 4.4), (2.8, 2.2), (1.6, 2), (1.4, 3.6), (2.2, 4.4)]],
    "#": [[(1.4, 0), (0.8, 6)], [(3.4, 0), (2.8, 6)],
          [(0, 2), (4, 2)], [(0, 4.2), (4, 4.2)]],
    "$": [[(4, 1.2), (2.6, 0.2), (1.2, 0.6), (0.4, 2), (1.4, 3.2),
           (3, 3.8), (3.6, 5), (2.4, 5.9), (0, 5)],
          [(2, -0.4), (2, 6.4)]],
    "%": [[(0.4, 0.4), (3.6, 5.6)],
          [(0.2, 1.2), (1, 0.2), (1.8, 1.2), (1, 2.2), (0.2, 1.2)],
          [(2.2, 4.8), (3, 3.8), (3.8, 4.8), (3, 5.8), (2.2, 4.8)]],
    ".": [[(2, 5.4), (2, 5.6)]],
    ",": [[(2.4, 4.4), (1.8, 6)]],
    "'": [[(2.2, 0), (1.8, 1.6)]],
    "-": [[(0.6, 3), (3.4, 3)]],
    "/": [[(3.6, 0), (0.4, 6)]],
    "*": [[(2, 0.6), (2, 5.4)], [(0.4, 1.6), (3.6, 4.4)],
          [(3.6, 1.6), (0.4, 4.4)]],
    "(": [[(3, 0), (1.4, 1.6), (1.4, 4.4), (3, 6)]],
    ")": [[(1, 0), (2.6, 1.6), (2.6, 4.4), (1, 6)]],
}


def draw_text(cv, x, y, text, size, color, alpha=255, thick=None):
    """Draw text with top-left at (x, y); glyph height = size."""
    unit = size / 6.0
    width = thick if thick is not None else max(2.0, size * 0.15)
    cx = x
    for ch in text.upper():
        glyph = FONT.get(ch)
        if glyph:
            for stroke in glyph:
                pts = [(cx + px * unit, y + py * unit) for px, py in stroke]
                if len(pts) == 1:
                    cv.ellipse(pts[0][0], pts[0][1], width / 2, width / 2,
                               color, alpha)
                else:
                    cv.polyline(pts, width, color, alpha)
        cx += 4.9 * unit
    return cx - x


# ----------------------------------------------------------------------
# Palette
# ----------------------------------------------------------------------
WALL_TOP = (18, 38, 58)
WALL_BOT = (10, 22, 38)
DESK_TOP = (96, 62, 40)
DESK_BOT = (58, 36, 24)
FRAME = (22, 26, 36)
SCREEN_TOP = (214, 244, 248)
SCREEN_BOT = (150, 214, 228)
INK = (24, 44, 66)
KB_BASE = (38, 46, 62)
KB_EDGE = (24, 30, 44)
KEY = (216, 226, 238)
KEY_SHADE = (150, 166, 188)
KEY_DARK = (52, 64, 86)
CAT = (244, 150, 52)
CAT_LIGHT = (252, 178, 92)
CAT_DARK = (196, 102, 30)
STRIPE = (176, 84, 24)
CREAM = (255, 238, 214)
PINK = (250, 140, 160)
PINK_DEEP = (232, 96, 124)
EYE_WHITE = (255, 253, 246)
IRIS = (146, 92, 20)
PUPIL = (26, 18, 14)
AMBER = (255, 196, 64)
RED_KEY = (240, 92, 84)
CYAN = (140, 230, 240)
WHITE = (255, 255, 255)
SHADOW = (6, 10, 18)


def draw_room(cv):
    cv.gradient_rect(0, 0, SIZE, SIZE, WALL_TOP, WALL_BOT)
    # faint wall panels / picture frame silhouettes for depth
    cv.rrect(56, 84, 150, 190, 10, (26, 52, 74), 160)
    cv.rrect(72, 100, 118, 158, 8, (34, 66, 92), 160)
    cv.ellipse(131, 168, 34, 34, (240, 200, 120), 120)   # moon in picture
    cv.poly([(72, 258), (130, 196), (190, 258)], (24, 58, 70), 170)
    cv.rrect(880, 560, 110, 150, 10, (26, 52, 74), 130)
    # warm lamp glow upper-left, cool monitor glow upper-right
    cv.glow(120, 90, 430, 360, (255, 190, 110), max_alpha=38)
    cv.glow(760, 280, 520, 430, (110, 210, 235), max_alpha=72)
    # desk
    cv.gradient_rect(0, 742, SIZE, SIZE - 742, DESK_TOP, DESK_BOT)
    cv.rect(0, 742, SIZE, 7, (140, 94, 58))
    cv.rect(0, 749, SIZE, 4, (40, 24, 16), 120)
    for i in range(6):  # desk wood streaks
        y = 800 + i * 40
        cv.line((0, y), (SIZE, y - 18), 3, (70, 44, 28), 90)


def draw_monitor(cv):
    # stand behind keyboard
    cv.poly([(712, 500), (792, 500), (812, 742), (692, 742)], FRAME)
    cv.rrect(640, 724, 230, 30, 14, FRAME)
    # frame + screen
    cv.rrect(508, 52, 484, 456, 26, FRAME)
    cv.rrect(508, 52, 484, 456, 26, (70, 90, 120), 70)
    cv.gradient_rect(532, 76, 436, 384, SCREEN_TOP, SCREEN_BOT)
    # screen top bar with window dots
    cv.rect(532, 76, 436, 40, (120, 190, 208))
    for i, col in enumerate([(240, 92, 84), (255, 196, 64), (96, 200, 120)]):
        cv.ellipse(560 + i * 34, 96, 10, 10, col)
    cv.rrect(700, 86, 240, 20, 10, (226, 246, 250), 200)
    # THE gibberish it typed -- huge, dark, unmissable
    draw_text(cv, 612, 140, "ASDFJKL;", 44, INK)
    draw_text(cv, 612, 206, "QWERTY!@#", 44, INK)
    draw_text(cv, 612, 272, "ZXCVBNM$%", 44, INK)
    draw_text(cv, 612, 342, "HELLO????", 44, (178, 40, 52))
    # cursor block after the last line
    cv.rect(612 + 9 * 4.9 * (44 / 6.0) + 4, 342, 22, 44, INK)
    # red squiggle under HELLO, like a spellchecker judging it
    pts = [(612 + i * 17, 404 + (7 if i % 2 else -7)) for i in range(19)]
    cv.polyline(pts, 5, (220, 60, 70))
    # glass glare diagonal
    cv.poly([(700, 76), (850, 76), (640, 460), (532, 460), (532, 330)],
            WHITE, 46)
    # power LED
    cv.ellipse(752, 488, 7, 7, (120, 240, 170))


def keycap(cv, cx, cy, w, h, label, face=KEY, pressed=False):
    """One chunky keycap centered at (cx, cy)."""
    drop = 7 if not pressed else 2
    cv.rrect(cx - w / 2, cy - h / 2 + drop, w, h, 9, KEY_SHADE)
    cv.rrect(cx - w / 2, cy - h / 2, w, h, 9, face)
    cv.rrect(cx - w / 2 + 5, cy - h / 2 + 4, w - 10, h * 0.34, 7, WHITE, 90)
    if label:
        size = min(h * 0.58, w * 0.62)
        tw = len(label) * 4.9 * (size / 6.0)
        draw_text(cv, cx - tw / 2 + size * 0.06, cy - size / 2,
                  label, size, KEY_DARK, thick=max(2.2, size * 0.17))


def draw_keyboard(cv):
    # perspective base slab
    cv.poly([(96, 766), (936, 766), (1006, 1014), (18, 1014)], KB_EDGE)
    cv.poly([(96, 752), (936, 752), (1006, 1000), (18, 1000)], KB_BASE)
    cv.poly([(96, 752), (936, 752), (950, 786), (82, 786)], (64, 78, 102))
    rows = [
        (806, 46, "QWERTYUIOP", 84),
        (862, 54, "ASDFGHJKL;", 88),
        (924, 62, "ZXCVBNM,.!", 92),
    ]
    hot = {"H", "J", "K"}  # keys under the planted paw glow
    for cy, kh, letters, kw in rows:
        total = len(letters) * kw
        x = 512 - total / 2 + kw / 2
        for ch in letters:
            face = AMBER if ch in hot and cy == 862 else KEY
            if ch in ("J", "K") and cy == 862:
                face = RED_KEY
            keycap(cv, x, cy, kw - 10, kh, ch, face=face,
                   pressed=(ch in hot and cy == 862))
            x += kw
    # bottom row: modifiers + long spacebar, half under the cat
    keycap(cv, 108, 982, 120, 40, "CTRL", face=(120, 140, 168))
    keycap(cv, 238, 982, 120, 40, "ALT", face=(120, 140, 168))
    keycap(cv, 560, 982, 470, 42, "", face=KEY)
    keycap(cv, 880, 982, 130, 40, "ENTER", face=(120, 200, 150))
    # cable curling off to the monitor
    cv.polyline([(900, 756), (952, 706), (918, 656), (956, 612)],
                9, (16, 20, 30))


def draw_tail(cv):
    # tail curls around the right side of the keyboard, tip flicking up
    path = [(560, 880), (700, 922), (830, 916), (916, 856),
            (934, 770), (896, 700), (838, 676)]
    for i in range(len(path) - 1):
        w = 58 - i * 5
        cv.line(path[i], path[i + 1], w, CAT)
    for i in range(1, len(path) - 1):  # tail stripes
        cv.line(path[i], path[i], 60 - i * 5, CAT)
    for px, py, w in [(760, 924, 56), (872, 892, 50), (928, 800, 44),
                      (908, 716, 38)]:
        cv.arc(px, py, w * 0.52, w * 0.52, -70, 110, 13, STRIPE)
    cv.ellipse(838, 676, 23, 27, CREAM)  # cream tip


def draw_cat_body(cv):
    # soft shadow squashed onto the keys
    cv.ellipse(400, 936, 330, 66, SHADOW, 150)
    # haunches spread wide, sitting ON the keyboard
    cv.ellipse(196, 852, 138, 122, CAT)
    cv.ellipse(590, 852, 126, 118, CAT)
    # main squashed body
    cv.ellipse(400, 764, 248, 208, CAT)
    cv.ellipse(400, 730, 226, 180, CAT_LIGHT, 120)
    # cream belly
    cv.ellipse(400, 812, 150, 128, CREAM)
    # body stripes on the flanks
    for sx, sy, flip in [(196, 730, 1), (186, 800, 1), (606, 730, -1),
                         (616, 800, -1)]:
        cv.arc(sx, sy, 58, 30, -60 if flip > 0 else 120,
               60 if flip > 0 else 240, 15, STRIPE)
    # hind paws planted on keys at the front corners
    for px in (196, 724):
        cv.ellipse(px, 952, 86, 44, CAT_LIGHT)
        cv.ellipse(px, 944, 72, 34, CREAM)
        for t in (-38, 0, 38):
            cv.line((px + t, 922), (px + t, 946), 6, CAT_DARK)


def draw_planted_paw(cv):
    # front leg reaching down, paw FLAT on the glowing keys: caught.
    cv.polyline([(500, 700), (578, 798), (614, 866)], 86, CAT)
    cv.polyline([(500, 700), (578, 798), (614, 866)], 60, CAT_LIGHT)
    cv.arc(532, 754, 40, 26, 200, 340, 13, STRIPE)
    # paw squashed wide over the glowing H-J-K key cluster
    cv.ellipse(626, 892, 94, 50, CAT)
    cv.ellipse(626, 882, 86, 42, CAT_LIGHT)
    for t in (-52, -18, 18, 52):  # toe separations
        cv.line((626 + t, 854), (626 + t * 1.08, 886), 7, CAT_DARK)
    # pressure starbursts where keys are being mashed
    for sx, sy in [(528, 846), (724, 838), (676, 936)]:
        for a in range(0, 360, 60):
            r = math.radians(a)
            cv.line((sx + 12 * math.cos(r), sy + 12 * math.sin(r)),
                    (sx + 30 * math.cos(r), sy + 30 * math.sin(r)),
                    7, AMBER)


def draw_raised_paw(cv):
    # other paw UP in the universal "wasn't me" gesture, beans out
    cv.polyline([(252, 706), (168, 646), (128, 580)], 80, CAT)
    cv.polyline([(252, 706), (168, 646), (128, 580)], 54, CAT_LIGHT)
    cv.arc(196, 646, 36, 24, 160, 300, 12, STRIPE)
    # paw pad facing the viewer
    cv.ellipse(122, 528, 66, 76, CAT)
    cv.ellipse(122, 536, 54, 62, CREAM)
    cv.ellipse(122, 562, 30, 24, PINK)               # main bean
    for tx, ty in [(82, 500), (108, 482), (136, 482), (162, 500)]:
        cv.ellipse(tx, ty, 14, 18, PINK)             # toe beans


def draw_head(cv):
    cx, cy = 392, 436
    # ears: left upright, right folded back in embarrassment
    cv.poly([(196, 330), (222, 158), (356, 262)], CAT)
    cv.poly([(228, 306), (244, 200), (322, 266)], PINK)
    cv.poly([(470, 252), (612, 196), (580, 340)], CAT)          # folded
    cv.poly([(500, 262), (584, 226), (560, 318)], PINK_DEEP)
    cv.line((470, 252), (580, 340), 10, CAT_DARK)               # fold crease
    # huge head
    cv.ellipse(cx, cy, 238, 208, CAT)
    cv.ellipse(cx - 30, cy - 46, 196, 158, CAT_LIGHT, 110)
    # forehead stripes
    for dx in (-84, -30, 30, 84):
        cv.polyline([(cx + dx, cy - 196), (cx + dx * 0.94, cy - 152),
                     (cx + dx * 0.9, cy - 132)], 17, STRIPE)
    # cheek stripes
    for sx, flip in [(cx - 196, -1), (cx + 196, 1)]:
        cv.polyline([(sx, cy + 30), (sx - 52 * flip, cy + 48)], 14, STRIPE)
        cv.polyline([(sx, cy + 78), (sx - 48 * flip, cy + 92)], 14, STRIPE)
    # cream muzzle
    cv.ellipse(cx, cy + 108, 128, 84, CREAM)
    cv.ellipse(cx - 58, cy + 88, 62, 52, CREAM)
    cv.ellipse(cx + 58, cy + 88, 62, 52, CREAM)
    # blush: guilty
    cv.ellipse(cx - 152, cy + 76, 42, 24, PINK, 130)
    cv.ellipse(cx + 152, cy + 76, 42, 24, PINK, 130)

    # ---- THE FACE: enormous innocent eyes, straight at the viewer ----
    for ex in (cx - 104, cx + 104):
        cv.ellipse(ex, cy - 6, 68, 84, EYE_WHITE)
        cv.arc(ex, cy - 6, 68, 84, 0, 360, 7, CAT_DARK)
        cv.ellipse(ex, cy - 2, 40, 54, IRIS)
        cv.ellipse(ex, cy - 2, 25, 40, PUPIL)          # huge pupils
        cv.ellipse(ex - 13, cy - 30, 13, 17, WHITE)    # big highlight
        cv.ellipse(ex + 14, cy + 22, 7, 9, WHITE, 220)  # small highlight
        # upper lid line, wide open
        cv.arc(ex, cy - 10, 70, 86, 195, 345, 11, CAT_DARK)
    # brows raised to the ceiling: pure innocence, allegedly
    cv.arc(cx - 104, cy - 118, 62, 34, 200, 340, 13, STRIPE)
    cv.arc(cx + 104, cy - 118, 62, 34, 200, 340, 13, STRIPE)

    # pink nose + tiny "o" mouth of denial
    cv.poly([(cx - 26, cy + 74), (cx + 26, cy + 74), (cx, cy + 102)],
            PINK_DEEP)
    cv.ellipse(cx, cy + 82, 27, 15, PINK_DEEP)
    cv.ellipse(cx - 9, cy + 76, 9, 5, WHITE, 160)
    cv.line((cx, cy + 100), (cx, cy + 118), 6, CAT_DARK)
    cv.ellipse(cx, cy + 140, 17, 21, (120, 52, 44))     # the little o
    cv.ellipse(cx, cy + 148, 10, 11, PINK)             # tongue hint
    # whiskers, splayed in shock
    for flip in (-1, 1):
        for dy, tilt in [(-16, -34), (6, 2), (28, 38)]:
            cv.line((cx + 84 * flip, cy + 92 + dy),
                    (cx + 262 * flip, cy + 92 + dy + tilt), 6, WHITE, 235)
    # one guilty sweat drop flying off the forehead
    cv.poly([(588, 262), (568, 308), (608, 308)], CYAN)
    cv.ellipse(588, 308, 21, 23, CYAN)
    cv.ellipse(581, 301, 7, 10, WHITE, 200)
    # cyan rim light from the monitor on the right side of the head
    cv.arc(cx, cy, 234, 204, -46, 40, 10, CYAN, 110)


def draw_flying_keycaps(cv):
    # keycaps popped clean off by the mashing
    for cx, cy, deg, label, face in [
            (706, 640, -18, "A", KEY), (800, 548, 22, "!", AMBER),
            (652, 736, 14, "S", KEY), (918, 598, -26, "?", KEY)]:
        a = math.radians(deg)
        ca, sa = math.cos(a), math.sin(a)
        pts = []
        for px, py in [(-34, -34), (34, -34), (34, 34), (-34, 34)]:
            pts.append((cx + px * ca - py * sa, cy + px * sa + py * ca))
        shadow = [(px + 8, py + 14) for px, py in pts]
        cv.poly(shadow, SHADOW, 110)
        cv.poly(pts, face)
        inner = []
        for px, py in [(-25, -25), (25, -25), (25, 25), (-25, 25)]:
            inner.append((cx + px * ca - py * sa, cy + px * sa + py * ca))
        cv.poly(inner, WHITE, 110)
        draw_text(cv, cx - 13, cy - 19, label, 38, KEY_DARK, thick=6)
        # motion arcs
        cv.arc(cx, cy, 52, 52, 120, 210, 6, CYAN, 170)


def draw_vignette(cv):
    for i in range(9):
        inset = i * 16
        cv.rrect(inset, inset, SIZE - 2 * inset, SIZE - 2 * inset,
                 60, SHADOW, 0)  # placeholder keeps loop cheap/no-op
    # darken corners with soft alpha blobs
    for cx, cy in [(0, 0), (SIZE, 0), (0, SIZE), (SIZE, SIZE)]:
        cv.glow(cx, cy, 400, 400, SHADOW, max_alpha=44)


def render():
    cv = Canvas()
    draw_room(cv)
    draw_monitor(cv)
    draw_keyboard(cv)
    draw_tail(cv)
    draw_cat_body(cv)
    draw_planted_paw(cv)
    draw_head(cv)
    draw_raised_paw(cv)
    draw_flying_keycaps(cv)
    draw_vignette(cv)
    return cv.downsample()


def main():
    if len(sys.argv) > 1:
        out = sys.argv[1]
    else:
        out_dir = (os.environ.get("MAKEFUN_OUTPUT_DIR")
                   or os.environ.get("OUTPUT_DIR") or "/output")
        out = os.path.join(out_dir, "entry.png")
    parent = os.path.dirname(os.path.abspath(out))
    os.makedirs(parent, exist_ok=True)
    write_png(out, render())


if __name__ == "__main__":
    main()
