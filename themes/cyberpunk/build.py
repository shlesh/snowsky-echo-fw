#!/usr/bin/env python3
"""Build the Cyberpunk theme for ECHO V3.0.0. It replaces the built-in "Midnight Black" theme.

  python themes/cyberpunk/build.py ECHOV300.IMG out/cyberpunk
  python tools/echofw.py apply ECHOV300.IMG <fix patches...> out/cyberpunk/theme.json out/ECHOV300.IMG

The big art is drawn here from scratch. Small icons and digits are recoloured from your own
firmware file, so nothing of FiiO/Snowsky's artwork is stored in this repository; keep the
output folder private for the same reason.

The theme changes pictures and names only, no code. Three rules follow from that:
  * The firmware fills areas behind text with fixed colours for this theme: BAR (0x2945),
    PANE (0x10C3) and BODY (0x10A2). Art under such text must be exactly that colour.
  * Pure red (0xF800) means "transparent" to the firmware. Only the key areas may use it.
  * Text is drawn in light grey (0xE71C), so everything under text must be dark.
See docs/FORMAT.md for the role of each image.
"""
import json
import math
import multiprocessing
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tools"))
import echofw  # noqa: E402

BAR, PANE, BODY = (41, 40, 41), (16, 24, 24), (16, 20, 16)
BACK = (3, 5, 9)
CY, MG, YL, RD, WH = (0, 232, 255), (255, 0, 124), (252, 232, 10), (255, 48, 72), (232, 250, 255)
DIM, SEL, INK = (0, 92, 108), (120, 0, 62), (12, 12, 18)
KEY = (255, 0, 0)
W, H, SS = 480, 222, 4


# ---------------------------------------------------------------- stroke font (original, angular)
FONT = {  # polylines on a 4 x 6 grid, y down
    "A": "06 02 20 42 46|04 44", "B": "00 30 41 42 33 03|33 44 45 36 06 00", "C": "40 10 01 05 16 46",
    "D": "00 30 42 45 36 06 00", "E": "40 00 06 46|03 33", "F": "40 00 06|03 33", "G": "40 10 01 05 16 46 43 23",
    "H": "00 06|40 46|03 43", "I": "20 26", "J": "40 45 36 16 05", "K": "00 06|40 03 46", "L": "00 06 46",
    "M": "06 00 23 40 46", "N": "06 00 46 40", "O": "10 40 45 36 06 01 10", "P": "06 00 30 41 42 33 03",
    "Q": "10 40 45 36 06 01 10|34 46", "R": "06 00 30 41 42 33 03|23 46", "S": "40 10 01 02 13 33 44 45 36 06",
    "T": "00 40|20 26", "U": "00 05 16 46 40", "V": "00 04 26 44 40", "W": "00 06 23 46 40", "X": "00 46|40 06",
    "Y": "00 23 40|23 26", "Z": "00 40 06 46", "0": "10 40 45 36 06 01 10|32 14", "1": "11 20 26",
    "2": "00 30 41 42 06 46",
    "3": "00 40 23 33 44 45 36 06", "4": "30 04 44|32 36", "5": "40 00 02 32 43 45 36 06", "6": "30 10 01 05 16 36 45 44 33 03",
    "7": "00 40 16", "8": "10 30 41 42 33 13 02 01 10|13 04 05 16 36 45 44 33", "9": "43 13 02 01 10 30 41 45 36 16",
    "+": "21 25|03 43", "-": "03 43", "/": "06 40", ".": "25 26", ":": "21 22|24 25", " ": "",
}


def text_lines(s, x, y, h, gap=0.42):
    """Polylines of a string whose top-left is x, y and height is h pixels. Returns (lines, width)."""
    u, out, cx = h / 6, [], x
    for ch in s:
        for pl in FONT[ch].split("|"):
            pts = [(cx + int(p[0]) * u, y + int(p[1]) * u) for p in pl.split()]
            if pts:
                out.append(pts)
        cx += (4 + 4 * gap) * u
    return out, cx - x - 4 * gap * u


# ---------------------------------------------------------------- canvas
class Art:
    """Float RGB canvas; shapes are drawn at 4x and averaged down, with an optional neon glow."""

    def __init__(self, w=W, h=H, fill=BACK):
        self.w, self.h = w, h
        self.a = np.empty((h, w, 3), np.float32)
        self.a[:] = fill

    def put(self, fn, color, glow=0.0, blur=3.0, alpha=1.0):
        pen = Pen()
        fn(pen)
        m, x0, y0 = pen.render(self.w, self.h, int(3 * blur) + 3 if glow else 1)
        if m is None:
            return self
        part = self.a[y0:y0 + m.height, x0:x0 + m.width]           # only the area the shape touches
        color = np.array(color, np.float32)
        if glow:
            part += np.asarray(m.filter(ImageFilter.GaussianBlur(blur)), np.float32)[..., None] / 255 * glow * color
        k = np.asarray(m, np.float32)[..., None] / 255 * alpha
        part += (color - part) * k
        np.clip(part, 0, 255, out=part)
        return self

    def text(self, s, x, y, h, color, width=1.4, glow=0.0, center=False, blur=3.0):
        lines, tw = text_lines(s, 0, y, h)
        x0 = x - tw / 2 if center else x
        lines = [[(px + x0, py) for px, py in pl] for pl in lines]
        return self.put(lambda p: [p.line(pl, width) for pl in lines], color, glow, blur)

    def flat(self, x0, y0, x1, y1, color):
        """Exact colour, no blending: for areas the firmware also fills itself. x1, y1 inclusive."""
        self.a[y0:y1 + 1, x0:x1 + 1] = color
        return self

    def copy(self):
        o = Art.__new__(Art)
        o.w, o.h, o.a = self.w, self.h, self.a.copy()
        return o

    def crop(self, x, y, w, h):
        o = Art.__new__(Art)
        o.w, o.h, o.a = w, h, self.a[y:y + h, x:x + w].copy()
        assert o.a.shape == (h, w, 3), (x, y, w, h)
        return o

    def rgb(self):
        return np.clip(np.rint(self.a), 0, 255).astype(np.uint8)


class Pen:
    """Collects shapes given in pixel units, then renders them into a mask at 4x size and averages it down."""

    def __init__(self):
        self.ops = []

    def line(self, pts, w=1.0):
        self.ops.append(("line", [(x + .5, y + .5) for x, y in pts], w))

    def poly(self, pts):
        self.ops.append(("poly", list(pts), 0))

    def rect(self, x0, y0, x1, y1):
        self.ops.append(("rect", [(x0, y0), (x1, y1)], 0))

    def disc(self, x, y, r):
        self.ops.append(("disc", [(x - r, y - r), (x + r, y + r)], 0))

    def render(self, w, h, margin):
        """(mask, x, y) covering the shapes plus a margin, clipped to a w x h canvas."""
        xs = [x for _, pts, _ in self.ops for x, _ in pts]
        ys = [y for _, pts, _ in self.ops for _, y in pts]
        if not xs:
            return None, 0, 0
        pad = margin + max(o[2] for o in self.ops)
        x0, y0 = max(0, math.floor(min(xs) - pad)), max(0, math.floor(min(ys) - pad))
        x1, y1 = min(w, math.ceil(max(xs) + pad)), min(h, math.ceil(max(ys) + pad))
        if x1 <= x0 or y1 <= y0:
            return None, 0, 0
        im = Image.new("L", ((x1 - x0) * SS, (y1 - y0) * SS), 0)
        d = ImageDraw.Draw(im)
        for kind, pts, lw in self.ops:
            q = [((x - x0) * SS, (y - y0) * SS) for x, y in pts]
            if kind == "line":
                d.line(q, fill=255, width=max(1, round(lw * SS)), joint="curve")
            elif kind == "poly":
                d.polygon(q, fill=255)
            elif kind == "rect":
                d.rectangle([*q[0], q[1][0] - 1, q[1][1] - 1], fill=255)
            else:
                d.ellipse([*q[0], *q[1]], fill=255)
        return im.resize((x1 - x0, y1 - y0), Image.BOX), x0, y0

    def outline(self, pts, w=1.0):
        self.line(list(pts) + [pts[0], pts[1]], w)

    def arc(self, x, y, r, a0, a1, w=1.0):
        n = max(2, int(abs(a1 - a0) / 3))
        self.line([(x + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)) - .5,
                    y + r * math.sin(math.radians(a0 + (a1 - a0) * i / n)) - .5) for i in range(n + 1)], w)


def notch(x0, y0, x1, y1, c, corners="tl tr br bl"):
    """Rectangle outline with the named corners cut off by c pixels."""
    p = []
    p += [(x0, y0 + c), (x0 + c, y0)] if "tl" in corners else [(x0, y0)]
    p += [(x1 - c, y0), (x1, y0 + c)] if "tr" in corners else [(x1, y0)]
    p += [(x1, y1 - c), (x1 - c, y1)] if "br" in corners else [(x1, y1)]
    p += [(x0 + c, y1), (x0, y1 - c)] if "bl" in corners else [(x0, y1)]
    return p


# ---------------------------------------------------------------- pictograms, centred on cx, cy, s = half size
def icon(name, cx, cy, s):
    def L(*pts):
        return [(cx + x * s, cy + y * s) for x, y in pts]

    def fn(p, w=max(1.3, s * 0.17)):
        if name == "folder":
            p.outline(L((-1, -.75), (-.25, -.75), (0, -.45), (1, -.45), (1, .8), (-1, .8)), w)
        elif name == "list":
            p.line(L((-1, -.7), (.9, -.7)), w); p.line(L((-1, -.1), (.2, -.1)), w); p.line(L((-1, .5), (0, .5)), w)
            p.line(L((.7, .6), (.7, -.2), (1.1, 0)), w); p.disc(cx + .5 * s, cy + .65 * s, .28 * s)
        elif name == "music":
            p.line(L((-.4, .7), (-.4, -.7), (.8, -.95), (.8, .45)), w); p.line(L((-.4, -.25), (.8, -.5)), w)
            p.disc(cx - .65 * s, cy + .75 * s, .32 * s); p.disc(cx + .55 * s, cy + .5 * s, .32 * s)
        elif name == "book":
            p.outline(L((-.45, -1), (.8, -1), (.8, .65), (-.45, .65)), w); p.line(L((-.75, -.7), (-.75, 1), (.5, 1)), w)
        elif name == "play":
            p.outline(notch(cx - s, cy - s, cx + s, cy + s, s * .5), w)
            p.poly(L((-.35, -.5), (.55, .05), (-.35, .6)))
        elif name == "gear":
            for k in range(6):
                a = math.radians(60 * k + 30)
                p.line([(cx + .6 * s * math.cos(a), cy + .6 * s * math.sin(a)),
                        (cx + 1.05 * s * math.cos(a), cy + 1.05 * s * math.sin(a))], w * 1.7)
            p.arc(cx + .5, cy + .5, .7 * s, 0, 360, w); p.disc(cx + .5, cy + .5, .22 * s)
        elif name == "person":
            p.arc(cx - .1 * s, cy - .4 * s, .45 * s, 0, 360, w); p.line(L((-1, .95), (-.7, .25), (.1, .15)), w)
            p.line(L((.65, .7), (.65, -.1), (1, .1)), w); p.disc(cx + .45 * s, cy + .8 * s, .27 * s)
        elif name == "disc":
            p.arc(cx + .5, cy + .5, s, 0, 360, w); p.disc(cx + .5, cy + .5, .33 * s)
        elif name == "bars":
            for k, n in enumerate((3, 1, 4, 2, 3)):
                for j in range(n + 1):
                    x, y = cx - s + k * .42 * s, cy + s - (j + 1) * .42 * s
                    p.rect(x, y, x + .3 * s, y + .27 * s)
        elif name == "screen":
            p.outline(L((-.7, -1), (1, -1), (1, .25), (-.7, .25)), w); p.line(L((-.35, .6), (.65, .6)), w)
            p.line(L((-.95, -.4), (-1.25, -.4), (-1.25, 1), (0, 1)), w); p.rect(cx, cy + .82 * s, cx + .4 * s, cy + 1.2 * s)
    return fn


# ---------------------------------------------------------------- screens
def shell(bottom, tabs=False):
    """Frame shared by all screens: title bar, body panel down to `bottom`, and the deck below."""
    c = Art()
    frame = notch(4, 2, 475, 219, 12)
    c.put(lambda p: p.poly(frame), BODY)
    for y in range(28, 220, 4):                                    # scan lines, only in the side margins
        c.put(lambda p: (p.rect(6, y, 27, y + 1), p.rect(453, y, 474, y + 1)), (10, 40, 46), alpha=.8)
    c.put(lambda p: p.outline(frame, 1.2), DIM, .5, 2)
    # deck
    top = bottom + 3
    c.put(lambda p: p.line([(28, bottom), (452, bottom)], 1), DIM)
    for sx in (1, -1):
        def X(x):
            return x if sx == 1 else 479 - x
        for k in range(4):                                         # hazard stripes
            x = 22 + k * 11
            c.put(lambda p: p.poly([(X(x), 214), (X(x + 6), 214), (X(x + 12), 206), (X(x + 6), 206)]), YL, .12, 2, .85)
        c.put(lambda p: p.line([(X(18), top + 6), (X(44), top + 6), (X(56), top + 18), (X(72), top + 18)], 1), MG, .5, 2.5)
        c.put(lambda p: (p.disc(X(18) + .5, top + 6.5, 2.2), p.disc(X(72) + .5, top + 18.5, 1.6)), MG, .4, 2)
        c.put(lambda p: p.line([(X(18), top + 14), (X(36), top + 14), (X(44), top + 22), (X(60), top + 22)], 1), DIM)
        c.put(lambda p: p.line([(X(9), 60), (X(9), 120), (X(14), 126), (X(14), 150)], 1), CY, .35, 2, .7)
        c.put(lambda p: p.rect(min(X(11), X(20)), 40, max(X(11), X(20)) + 1, 42), MG, .5, 2)
    if not tabs:                                                   # frame around the play time
        c.put(lambda p: (p.line([(150, 217), (96, 217), (84, 205), (84, top + 6), (92, top + 2), (150, top + 2)], 1.2),
                         p.line([(329, 217), (383, 217), (395, 205), (395, top + 6), (387, top + 2), (329, top + 2)], 1.2)),
              CY, .4, 2.5)
        c.put(lambda p: [p.rect(98 + 6 * k, 209, 101 + 6 * k, 213) for k in range(7)], DIM)
        c.put(lambda p: [p.rect(340 + 6 * k, 209, 343 + 6 * k, 213) for k in range(7)], DIM)
    # title bar
    bar = notch(10, 3, 469, 24, 7, "tl tr")
    c.put(lambda p: p.poly([(x, y + (y == 24)) for x, y in bar]), BAR)
    c.flat(17, 5, 462, 23, BAR)
    c.put(lambda p: p.line([(10, 25), (330, 25)], 1.6), YL, .35, 2)
    c.put(lambda p: p.line([(338, 25), (400, 25)], 1.6), MG, .5, 2)
    c.put(lambda p: p.line([(408, 25), (469, 25)], 1.6), CY, .5, 2)
    c.flat(17, 5, 462, 22, BAR)
    # places where the firmware draws time, hearts and quality badges
    c.flat(158, max(181, top + 4), 322, 210, BODY)
    c.flat(323, 172 if bottom < 172 else bottom + 1, 355, 196, BODY)
    return c


def corners(c, x0, y0, x1, y1, n=9, color=CY):
    c.put(lambda p: [p.line(l, 1.4) for l in (
        [(x0, y0 + n), (x0, y0), (x0 + n, y0)], [(x1 - n, y0), (x1, y0), (x1, y0 + n)],
        [(x0, y1 - n), (x0, y1), (x0 + n, y1)], [(x1 - n, y1), (x1, y1), (x1, y1 - n)])], color, .5, 2.5)


REELS = ((147, 93), (333, 93))
WIN = (187, 70, 293, 116)
WIN_FILL = (16, 16, 16)


def reel(c, cx, cy, tape, deg, full):
    """full: whole tape pack; otherwise only its outer side, clear of the text above and below."""
    x, y = cx + .5, cy + .5
    a0, a1 = (0, 360) if full else (146, 214) if cx < 240 else (-34, 34)
    for r in range(38, tape, 3):                                   # tape pack
        c.put(lambda p: p.arc(x, y, r, a0, a1, .8), (0, 60, 74), alpha=.75)
    c.put(lambda p: p.arc(x, y, tape, a0, a1, 1.2), MG, .5, 3)
    c.put(lambda p: p.disc(x, y, 35), (6, 12, 18))
    c.put(lambda p: p.arc(x, y, 34, 0, 360, 2), CY, .8, 3)
    rot = [math.radians(60 * k - deg) for k in range(6)]           # frames advance counter-clockwise

    def spokes(p):
        for k, a in enumerate(rot):
            q = a + math.radians(30)
            p.poly([(x + r * math.cos(a + d), y + r * math.sin(a + d)) for r, d in
                    ((29, -.30), (29, .30), (17, .22), (17, -.22))])
            p.disc(x + 24 * math.cos(q), y + 24 * math.sin(q), 1.7)
    c.put(spokes, (0, 150, 172), .25, 3)
    c.put(lambda p: [p.arc(x, y, 29.5, math.degrees(a) - 17, math.degrees(a) + 17, 1.4) for a in rot], WH)
    c.put(lambda p: p.arc(x, y, 14, 0, 360, 1.4), YL, .5, 2.5)
    c.put(lambda p: [p.line([(x + 6 * math.cos(a) - .5, y + 6 * math.sin(a) - .5),
                             (x + 12 * math.cos(a) - .5, y + 12 * math.sin(a) - .5)], 2.6) for a in rot], MG, .6, 2.5)
    c.put(lambda p: p.disc(x, y, 5.5), MG, .5, 3)
    c.put(lambda p: p.disc(x, y, 2), WH)


def window(c, kind):
    x0, y0, x1, y1 = WIN
    pts = notch(x0, y0, x1, y1, 8, "tl br")
    c.put(lambda p: p.poly(pts), WIN_FILL)
    c.put(lambda p: p.outline(pts, 1.2), CY, .6, 3)
    mx, my = (x0 + x1) // 2, (y0 + y1) // 2
    if kind == "scope":
        def tick(p):
            for k in range(-9, 10):
                h = 7 if k % 3 == 0 else 3
                p.line([(mx + k * 5, my - h), (mx + k * 5, my + h)], 1)
        c.put(tick, (0, 150, 168)); c.put(lambda p: p.line([(x0 + 7, my), (x1 - 7, my)], 1), WH, .3, 2)
        c.put(lambda p: p.line([(mx, y0 + 7), (mx, y1 - 7)], 1.6), MG, .9, 3)
    elif kind == "usbdac":
        c.text("USB DAC", mx, my - 6, 12, YL, 1.7, .7, True)
    elif kind == "vol":                                            # the level digits go in the middle
        c.put(lambda p: [p.line([(mx + s * k, my - 5), (mx + s * k, my + 5)], 1) for s in (1, -1) for k in (32, 37, 42)], DIM)
        c.flat(mx - 26, my - 14, mx + 26, my + 14, WIN_FILL)
    else:
        c.put(icon(kind, mx, my, 14), YL, .9, 5)


def cassette(kind, deg=0, info=True, tabs=False, vol=None, dots=None, ruler=False):
    c = shell(162, tabs)
    corners(c, 31, 30, 448, 158)
    for (cx, cy), r in zip(REELS, (62, 50)):
        reel(c, cx, cy, r, deg, not (info or vol))
    c.put(lambda p: p.line([(188, 62), (293, 62)], 1) if info else (p.line([(147, 56), (333, 56)], 1), p.line([(147, 130), (333, 130)], 1)), DIM)
    window(c, kind)
    if info:                                                       # artist / album / format line
        c.flat(78, 129, 460, 145, BODY)
        c.flat(28, 36, 452, 54, BODY)                              # song title
        c.put(lambda p: p.line([(78, 146), (400, 146), (408, 154), (446, 154)], 1), DIM)
        for x, n in ((88, "person"), (214, "disc"), (351, "bars")):
            c.put(icon(n, x, 135, 7), YL)
    if vol:
        c.flat(180, 122, 300, 150, BODY)
        c.put(lambda p: p.line([(165, 151), (315, 151)], 2), MG, 1, 4)
        c.text(vol, 240, 131, 13, WH, 1.7, 0, True)
    if ruler:
        c.flat(76, 32, 400, 52, BODY)
        c.put(lambda p: [p.rect(81 + 5 * k, 38 if k % 2 == 0 else 41, 82.4 + 5 * k, 49) for k in range(64)], (0, 190, 210))
    if dots:
        xs, on = dots
        for k, x in enumerate(xs):
            d = [(x + .5, 39.5), (x + 5, 44), (x + .5, 48.5), (x - 4, 44)]
            if k == on:
                c.put(lambda p: p.poly(d), YL, .5, 1.5)
            else:
                c.put(lambda p: p.outline([(a - .5, b - .5) for a, b in d], 1), DIM)
    return c


TABS = [(80, 130), (134, 184), (188, 238), (242, 292), (296, 346), (350, 400)]
TAB_ICONS = ["folder", "list", "music", "book", "play", "gear"]


def tab(c, x0, x1, on, draw):
    pts = notch(x0, 168, x1, 213, 9, "tl br")
    if on:
        c.put(lambda p: p.poly(pts), YL, .35, 5)
        c.put(lambda p: p.rect(x0 + 4, 215, x1 - 4, 217), MG, .6, 2)
    else:
        c.put(lambda p: p.poly(pts), (12, 30, 36))
        c.put(lambda p: p.outline(pts, 1.1), DIM)
    draw(INK if on else CY)


def home(k):
    c = cassette(TAB_ICONS[k], info=False, tabs=True, dots=([178, 203, 228, 253, 277, 302], k))
    for i, (x0, x1) in enumerate(TABS):
        tab(c, x0, x1, i == k, lambda col: c.put(icon(TAB_ICONS[i], (x0 + x1) / 2, 191, 11), col))
    return c


def usb_mode(dac, deg=0):
    c = cassette("scope", deg, info=False, tabs=True, dots=([220, 259], int(dac)))
    for i, (x0, x1, s) in enumerate(((91, 237, "USB DATA"), (243, 389, "USB DAC"))):
        tab(c, x0, x1, i == int(dac), lambda col: c.text(s, (x0 + x1) / 2, 185, 12, col, 1.7, 0, True))
    return c


def usb_dac(deg=0):
    c = cassette("usbdac", deg, info=False)
    c.flat(156, 176, 322, 210, BODY)
    c.text("NEON//AUDIO", 240, 187, 12, MG, 1.6, .6, True)
    return c


def pane(c, x0, y0, x1, y1):
    c.put(lambda p: p.outline(notch(x0, y0, x1, y1, 7, "tr bl"), 1.1), DIM, .4, 2)
    c.put(lambda p: p.line([(x0, y0 + 8), (x0, y0), (x0 + 14, y0)], 1.6), YL, .4, 2)
    c.put(lambda p: p.line([(x1 - 14, y1), (x1, y1), (x1, y1 - 8)], 1.6), MG, .4, 2)
    c.flat(x0 + 2, y0 + 2, x1 - 9, y1 - 9, PANE)                   # keep the glow outside
    c.flat(x0 + 9, y0 + 9, x1 - 2, y1 - 2, PANE)


def menu():
    c = shell(177)
    c.flat(158, 183, 322, 210, BODY)
    c.text("SNOWSKY", 240, 190, 12, (0, 120, 138), 1.5, 0, True)
    for x0, x1 in ((29, 189), (193, 450)):
        c.put(lambda p: p.poly(notch(x0, 27, x1, 174, 7, "tr bl")), PANE)
        pane(c, x0, 27, x1, 174)
        for y in (57, 86, 115, 144):
            c.put(lambda p: p.line([(x0 + 4, y), (x1 - 4, y)], 1), (10, 58, 66))
    return c


def list_screen():
    c = shell(162)
    c.put(lambda p: p.outline(notch(28, 27, 451, 161, 5, "tr bl"), 1.2), CY, .5, 2.5)
    c.flat(30, 29, 449, 159, BAR)
    c.put(lambda p: p.line([(28, 40), (28, 27), (44, 27)], 2), YL, .4, 2)
    return c


def city(c, y, seed=7):
    """Skyline silhouette standing on row y: decoration for the wide panels."""
    r = np.random.RandomState(seed)
    x = 30
    while x < 446:
        w, h = r.randint(10, 26), r.randint(8, 40)
        w = min(w, 449 - x)
        c.put(lambda p: p.rect(x, y - h, x + w, y), (14, 34, 40))
        for wy in range(int(y - h + 3), y - 2, 5):
            for wx in range(x + 2, x + w - 2, 4):
                if r.rand() < .22:
                    c.put(lambda p: p.rect(wx, wy, wx + 1.5, wy + 2), [(0, 120, 134), (130, 0, 66), (128, 116, 8)][r.randint(3)])
        x += w + r.randint(1, 4)


def vu():
    c = shell(177)
    corners(c, 30, 29, 449, 174)
    for px in (136, 350):
        py = 138

        def P(r, a):
            a = math.radians(a)
            return px + r * math.sin(a), py - r * math.cos(a)
        face = [P(82, a) for a in range(-64, 65, 4)] + [P(14, 64), P(14, -64)]
        c.put(lambda p: p.poly(face), (6, 34, 42), .3, 6)
        c.put(lambda p: p.arc(px + .5, py + .5, 53, -148, -70, 1.6), CY, .6, 3)
        c.put(lambda p: p.arc(px + .5, py + .5, 53, -70, -32, 3.4), MG, .8, 3)
        for k in range(7):
            a, col = -58 + k * 19.33, MG if k >= 5 else WH
            c.put(lambda p: p.line([P(53, a), P(66, a)], 1.6), col, .3, 2)
            if k < 6:
                c.put(lambda p: p.line([P(53, a + 9.67), P(60, a + 9.67)], 1.1), MG if k >= 4 else CY)
            lx, ly = P(75, a)
            c.text(str(60 - 10 * k), lx, ly - 4, 8, col, 1.2, 0, True)
        c.text("-", px - 54, 120, 8, CY, 1.4, 0, True); c.text("+", px + 54, 118, 8, MG, 1.4, 0, True)
        c.text("L" if px < 240 else "R", px, 148, 7, YL, 1.3, 0, True)
    c.flat(28, 31, 452, 46, BODY)                                  # song title
    c.flat(50, 142, 118, 157, BODY); c.flat(384, 142, 451, 157, BODY)     # play time
    c.flat(28, 158, 452, 172, BODY); c.flat(323, 174, 355, 196, BODY)
    for x, n in ((74, "person"), (200, "disc"), (326, "bars")):
        c.put(icon(n, x, 165, 6.5), YL)
    return c


def pc_link():
    c = shell(177)
    city(c, 174)
    corners(c, 30, 29, 449, 174)
    c.put(icon("screen", 240, 78, 27), CY, .7, 5)
    return c


def cover():
    c = shell(177)
    c.put(lambda p: p.poly(notch(242, 29, 449, 171, 7, "tr bl")), PANE)
    pane(c, 242, 29, 449, 171)
    c.put(lambda p: p.line([(248, 57), (443, 57)], 1), (10, 58, 66))
    for y, n in ((77, "person"), (106, "disc"), (134, "bars")):
        c.put(icon(n, 270, y, 6.5), YL)
    corners(c, 31, 30, 234, 173)
    c.flat(323, 174, 355, 196, BODY)                               # quality badge
    return c


def vinyl(base):
    c = base.crop(0, 27, 240, 141)
    x, y = 122.5, 73.5
    c.put(lambda p: p.disc(x, y, 60), (6, 10, 14), .0)
    c.put(lambda p: p.arc(x, y, 60, 0, 360, 2), CY, .9, 4)
    for r in range(34, 58, 3):
        c.put(lambda p: p.arc(x, y, r, 0, 360, .8), (0, 58, 70))
    for a in (-60, 120):
        c.put(lambda p: p.poly([(x, y)] + [(x + 57 * math.cos(math.radians(a + d)), y + 57 * math.sin(math.radians(a + d)))
                                          for d in range(-14, 15, 4)]), (0, 200, 220), 0, 0, .16)
    c.put(lambda p: p.disc(x, y, 30), MG, .5, 5)
    c.put(lambda p: p.arc(x, y, 26, 0, 360, 1), INK)
    c.text("NEON", x, y - 20, 9, YL, 1.5, 0, True); c.text("ECHO", x, y + 12, 9, WH, 1.5, 0, True)
    c.put(lambda p: p.disc(x, y, 6), INK); c.put(lambda p: p.disc(x, y, 2), WH)
    c.put(lambda p: p.line([(200, 14), (194, 42), (168, 68)], 3), YL, .4, 3)
    c.put(lambda p: p.disc(200.5, 13.5, 6), YL, .4, 3); c.put(lambda p: p.disc(200.5, 13.5, 2.5), INK)
    return c


def clock_set(base):
    c = base.crop(0, 27, 480, 195)
    c.flat(28, 0, 452, 148, (0, 0, 0))
    corners(c, 31, 2, 449, 145)
    for x, labels in ((165, ("YY", "HH")), (223, ("MM", "MM")), (281, ("DD", "SS"))):
        for y, s in zip((12, 85), labels):
            c.a[y:y + 40, x:x + 40] = box40(False).a
            c.text(s, x + 20, y + 47, 9, CY, 1.4, 0, True)
    return c


def box40(on):
    c = Art(40, 40, (0, 0, 0))
    pts = notch(0, 0, 39, 39, 6, "tl br")
    c.put(lambda p: p.poly(notch(0, 0, 40, 40, 6, "tl br")), SEL if on else (12, 34, 40))
    c.put(lambda p: p.outline(pts, 1.4), MG if on else DIM)
    return c


def row(w, h, top, bottom):
    c = Art(w, h, SEL)
    c.put(lambda p: p.rect(0, 0, w, 1), MG if top else (190, 0, 96))
    c.put(lambda p: p.rect(0, h - 1, w, h), MG if bottom else (190, 0, 96))
    c.put(lambda p: p.rect(0, 0, 3, h), YL)
    return c


def dialog(low_battery=False):
    c = Art(263, 110, (74, 46, 100))
    c.put(lambda p: p.outline(notch(0, 0, 262, 109, 9, "tr bl"), 2), CY)
    c.put(lambda p: p.line([(1, 20), (1, 1), (30, 1)], 3), YL)
    if low_battery:
        c.put(lambda p: (p.outline([(104, 45), (158, 45), (158, 69), (104, 69)], 1.6), p.rect(159, 52, 163, 63), p.rect(107, 48, 111, 67)), RD, .3, 3)
        c.put(lambda p: p.poly([(135, 47), (125, 59), (131, 59), (127, 68), (138, 55), (132, 55)]), YL)
    c.a[KEYS["dialog"]] = KEY
    return c


def progress(k):
    c = Art(90, 16, (0, 0, 0))
    c.put(lambda p: p.outline([(1, 1), (88, 1), (88, 14), (1, 14)], 1), CY)
    x = (2, 16, 32, 46)[k]
    c.put(lambda p: [p.poly([(x + i * 8 + 4, 3), (x + i * 8 + 9, 3), (x + i * 8 + 5, 13), (x + i * 8, 13)]) for i in range(5)],
          (MG, YL, MG, YL)[k])
    c.flat(0, 0, 0, 15, (0, 0, 0)); c.flat(89, 0, 89, 15, (0, 0, 0))
    return c


# ---------------------------------------------------------------- recolouring of small stock icons
def ramp(stops):
    xs = [s[0] for s in stops]
    return lambda v: np.stack([np.interp(v, xs, [s[1][k] for s in stops]) for k in range(3)], -1)


CHIP_ON = (214, 0, 108)
RAMPS = {
    "pane": ramp([(0, PANE), (34, PANE), (49, (10, 52, 60)), (75, (8, 62, 72)), (255, CY)]),
    "body": ramp([(0, BODY), (70, BODY), (255, WH)]),
    "bar": ramp([(0, BAR), (46, BAR), (255, WH)]),
    "sel": ramp([(0, SEL), (100, SEL), (148, CHIP_ON), (160, CHIP_ON), (255, YL)]),
    "win": ramp([(0, WIN_FILL), (30, WIN_FILL), (255, YL)]),
    "eq": ramp([(0, (0, 104, 122)), (12, (0, 104, 122)), (24, PANE), (45, PANE), (255, CY)]),
    "help": ramp([(0, PANE), (46, PANE), (100, (0, 170, 190)), (156, (0, 120, 138)), (255, CY)]),
    "keys": ramp([(0, PANE), (46, PANE), (156, (0, 104, 122)), (255, CY)]),
    "white": ramp([(0, INK), (255, YL)]),
}


def recolor(stock, kind):
    """Grey pixels go through the ramp; coloured ones keep their hue, except red, which turns neon pink."""
    a = stock.astype(np.float32)
    hi, lo = a.max(-1), a.min(-1)
    out = RAMPS[kind](a.mean(-1))
    chroma = np.clip((hi - lo - 24) / 60, 0, 1)[..., None]
    red = (a[..., 0] > 90) & (a[..., 1] < a[..., 0] * .5) & (a[..., 2] < a[..., 0] * .5)
    col = np.where(red[..., None], (hi / 255)[..., None] * np.array(RD, np.float32), a)
    return np.rint(out * (1 - chroma) + col * chroma).clip(0, 255).astype(np.uint8)


def border_level(a):
    e = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]]).mean(-1)
    return float(np.median(e))


KEYS = {}


def frame(job):
    """One animation frame: (first image of the animation, frame number)."""
    first, k = job
    if first == 598:
        return cassette("scope", 4 * k).crop(0, 27, 480, 134)
    if first == 783:
        return usb_dac(4 * k).crop(0, 27, 400, 134)
    if first == 618:
        return cassette("vol", 12 * k, vol="+ VOL -", info=False, ruler=True).crop(0, 27, 400, 134)
    return usb_mode(True, 12 * k).crop(0, 27, 400, 134)


def build(fw):
    d = echofw.load(fw)
    ims = echofw.images(d)
    if len(ims) != 1185:
        sys.exit(f"{fw}: expected the 1185 images of V3.0.0, found {len(ims)}")
    stock = {i: echofw.decode565(d[o:o + s], w, h) for i, w, h, s, o in ims if 456 <= i <= 820}

    def keymask(i):
        return (stock[i] == KEY).all(-1)

    KEYS["dialog"] = keymask(539)
    out = {}

    def add(i, art):
        if isinstance(art, Art) and (art.h, art.w) == (H, W):
            art.flat(17, 5, 462, 22, BAR)                          # no glow from the panels below
        a = art.rgb() if isinstance(art, Art) else art
        assert a.shape == stock[i].shape, f"image {i}: {a.shape} != {stock[i].shape}"
        assert i not in out, i
        out[i] = a

    # full screens
    play = cassette("scope")
    m, ls, v, cv = menu(), list_screen(), vu(), cover()
    for i, k in ((466, 0), (465, 1), (464, 2), (469, 3), (468, 4), (467, 5)):
        add(i, home(k))
    add(462, v); add(463, pc_link()); add(473, play)
    add(519, m); add(518, m.crop(0, 27, 480, 163)); add(545, ls); add(748, cv)
    u_dac, u_data = usb_mode(True), usb_mode(False)
    add(775, u_dac); add(776, u_data); add(782, usb_dac())
    vol = cassette("vol", vol="+ VOL -", info=False)
    add(617, vol); add(625, cassette("vol", vol="- VOL +", info=False).crop(196, 128, 88, 20))

    # animations: 4 or 12 degrees per frame, 60 degrees in total
    jobs = [(n, k) for n, count in ((598, 15), (783, 15), (618, 5), (777, 5)) for k in range(count)]
    with multiprocessing.Pool() as pool:
        frames = dict(zip(jobs, pool.map(frame, jobs, 1)))
    for k in range(15):
        add(598 + k, frames[598, k])
        add(783 + k, frames[783, k])
    for k in range(5):
        add(618 + k, frames[618, k])
        c = frames[777, k]
        c.a[keymask(777 + k)] = KEY
        add(777 + k, c)

    # title bars with see-through holes for the status icons
    wide = play.crop(0, 0, 480, 27)
    wide.flat(0, 0, 479, 23, BAR); wide.a[24:27, :10] = wide.a[24:27, 10:11]; wide.a[24:27, 470:] = wide.a[24:27, 469:470]
    for i, src in ((613, play.crop(0, 0, 480, 27)), (614, wide), (615, play.crop(0, 0, 480, 27)), (616, wide.copy())):
        src.a[keymask(i)] = KEY
        add(i, src)

    # pieces used to erase text: cut from the same screens
    for i, src, x, y in ((474, play, 30, 37), (740, play, 325, 174), (801, play, 100, 130), (802, play, 226, 130),
                         (803, play, 362, 130), (799, play, 226, 130), (800, play, 226, 130), (736, cv, 410, 128),
                         (751, cv, 245, 36), (753, cv, 280, 70), (754, cv, 280, 98), (755, cv, 280, 127),
                         (752, v, 30, 31), (756, v, 82, 159), (757, v, 210, 159), (758, v, 336, 159),
                         (458, u_dac, 214, 39), (459, u_dac, 253, 39)):
        h, w = stock[i].shape[:2]
        add(i, src.crop(x, y, w, h))
    add(759, Art(203, 110, PANE))                                  # behind lyrics
    add(750, Art(21, 13, BODY)); add(749, vinyl(cv))
    for i in (597, 627, 629, 724):
        add(i, Art(*stock[i].shape[1::-1], BAR))

    # rows, dialogs, boxes
    for i, t, b in ((530, 0, 0), (531, 1, 0), (532, 0, 0), (533, 0, 1), (534, 1, 0), (535, 0, 0), (536, 0, 1)):
        add(i, row(*stock[i].shape[1::-1], t, b))
    add(537, Art(220, 47, SEL)); add(538, Art(124, 22, SEL))
    add(539, dialog()); add(472, dialog(True))
    for i, pinkleft in ((470, False), (471, True)):
        c = Art(188, 32, (74, 46, 100))
        for x, pink in ((31, pinkleft), (107, not pinkleft)):
            c.put(lambda p: p.poly(notch(x, 1, x + 54, 30, 7, "tl br")), MG if pink else WH)
        add(i, c)
    add(680, clock_set(m)); add(681, box40(True)); add(682, box40(False))
    for k in range(4):
        add(541 + k, progress(k))

    # small icons and digits
    kinds = {}
    for r, kind in (((476, 479), "body"), ((480, 484), "bar"), ((486, 487), "bar"), ((491, 495), "bar"), ((576, 595), "body"),
                    ((596, 596), "bar"), ((628, 630), "bar"), ((665, 669), "bar"), ((695, 704), "bar"), ((705, 717), "body"),
                    ((725, 726), "bar"), ((728, 731), "body"), ((733, 739), "body"), ((743, 747), "bar"),
                    ((760, 764), "eq"), ((765, 774), "win"), ((798, 798), "bar"), ((816, 819), "pane"),
                    ((804, 815), "pane"), ((626, 626), "help"), ((820, 820), "keys"), ((623, 624), "white"), ((653, 653), "white"),
                    ((727, 727), "white"), ((718, 719), "bar")):
        kinds.update({i: kind for i in range(r[0], r[1] + 1)})
    for a, b in ((500, 517), (520, 522), (527, 529), (546, 575), (631, 652), (654, 664), (670, 679), (720, 723), (741, 742)):
        for i in range(a, b + 1):
            kinds[i] = "sel" if border_level(stock[i]) > 50 else "pane"
    kinds[550], stock[550] = "sel", stock[570]     # the stock theme shows the unselected icon here by mistake
    for i, kind in kinds.items():
        if i in out:
            continue
        a = recolor(stock[i], kind)
        if 488 <= i <= 490:
            a[keymask(i)] = KEY
        if i == 816:                                               # balance: the black slot becomes a lit one
            slot = (slice(86, 98), slice(38, 215))
            a[slot] = recolor(stock[i], "eq")[slot]
            a[:, 250:] = a[2:4, :] = PANE
        add(i, a)
    for i in (488, 489, 490):                                      # A-B repeat: letters on a see-through ground
        a = recolor(stock[i], "body")
        a[keymask(i)] = KEY
        add(i, a)
    for i in (460, 461):                                           # list arrows
        a = stock[i].astype(np.float32)
        add(i, np.rint(a[..., :1] / 239 * np.array(MG, np.float32)).clip(0, 255).astype(np.uint8))
    check_flat(out)
    return stock, out


def check_flat(out):
    """Areas that the firmware fills with its own fixed colour must have exactly that colour."""
    def same(i, x0, y0, x1, y1, color):
        got = echofw.encode565(out[i][y0:y1 + 1, x0:x1 + 1])
        want = echofw.encode565(np.full((y1 - y0 + 1, x1 - x0 + 1, 3), color, np.uint8))
        assert got == want, f"image {i}: area {x0},{y0}-{x1},{y1} is not flat"
    for i in (*range(462, 470), 473, 519, 545, 617, 748, 775, 776, 782):
        same(i, 28, 6, 450, 22, BAR)                               # title and status icons
    same(545, 36, 33, 408, 155, BAR); same(545, 36, 135, 408, 159, BAR)       # full-width list
    for y in range(28, 144, 29):                                   # menu rows
        same(519, 38, y + 2, 180, y + 27, PANE); same(519, 202, y + 2, 441, y + 27, PANE)
    for i in (473, 462, 748):
        same(i, 165, 192, 320, 206, BODY)                          # play time
        same(i, 325, 174, 352, 192, BODY)                          # quality badge
    same(473, 30, 37, 452, 52, BODY); same(462, 30, 31, 449, 46, BODY)        # song title
    for i in (474, 740, 752, 756, 757, 758, 799, 800, 801, 802, 803):
        same(i, 0, 0, out[i].shape[1] - 1, out[i].shape[0] - 1, BODY)
    for i in (736, 751, 753, 754, 755, 759):
        same(i, 0, 0, out[i].shape[1] - 1, out[i].shape[0] - 1, PANE)


# "Cyberpunk" in each language; only characters that the player's own texts already use
NAMES = {"zh-CN": "赛博朋克", "zh-TW": "賽博朋克", "ja": "サイバーパンク", "ko": "사이버펑크", "ru": "Киберпанк",
         "el": "Cyberpunk", "th": "Cyberpunk", "he": "Cyberpunk", "ar": "Cyberpunk"}
THEME_NAME = 353


def main(fw, outdir):
    stock, out = build(fw)
    d = echofw.load(fw)
    used = set()
    for off, size in echofw.string_tables(d):
        for r in range(size // echofw.REC):
            used |= set(echofw.read_str(d[off + r * echofw.REC + echofw.REC_HDR: off + (r + 1) * echofw.REC]))
    strings = {}
    for lang in echofw.LANGS:
        name = NAMES.get(lang, "Cyberpunk")
        strings[lang] = {str(THEME_NAME): name if set(name) <= used else "Cyberpunk"}

    os.makedirs(os.path.join(outdir, "images"), exist_ok=True)
    files = {}
    for i, a in sorted(out.items()):
        stray = (echofw.encode565(a) != b"") and ((a[..., 0] >= 248) & (a[..., 1] < 4) & (a[..., 2] < 8)) & ~(a == KEY).all(-1)
        assert not stray.any(), f"image {i} contains the see-through colour by accident"
        key_now, key_was = (a == KEY).all(-1), (stock[i] == KEY).all(-1)
        assert not (key_now & ~key_was).any(), f"image {i}: new see-through pixels"
        p = f"images/{i:04d}_{a.shape[1]}x{a.shape[0]}.png"
        Image.fromarray(a).save(os.path.join(outdir, p))
        files[str(i)] = p
    with open(os.path.join(outdir, "theme.json"), "w", encoding="utf-8") as f:
        json.dump({"_about": "Generated by themes/cyberpunk/build.py", "strings": strings, "images": files}, f, ensure_ascii=False, indent=1)
    left = [i for i in range(456, 821) if i not in out]
    print(f"{len(out)} images written to {outdir}; left as they are: {left}")
    print("names:", sorted({v[str(THEME_NAME)] for v in strings.values()}))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
