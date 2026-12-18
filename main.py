#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Deny Everything: The Cat on the Keyboard.

Flat vector-style illustration rendered with the Python standard library
only: a supersampled pixel buffer, hand-written shape rasterizers, a tiny
5x7 bitmap font for the on-screen gibberish, and a hand-written PNG
encoder (struct + zlib). No third-party packages.

Scene (one frame, readable at thumbnail size): an orange cat sits squarely
ON a computer keyboard, one oversized paw still pressing glowing red keys,
the other paw raised in a "wasn't me" gesture. Its huge innocent eyes look
up and away from the monitor, where giant typed gibberish fills the screen
above a red alert box: UNAUTHORIZED USER.
"""

import math
import os
import struct
import zlib

SIZE = 1024          # final image is SIZE x SIZE
SS = 2               # supersampling factor for smooth edges
W = SIZE * SS
H = SIZE * SS

# ---------------------------------------------------------------- palette
CREAM_BG = (246, 235, 216)
HALO = (250, 222, 168)
INK = (43, 33, 24)            # warm near-black outline
CAT = (242, 140, 52)          # orange
CAT_DARK = (214, 104, 32)     # stripes
CAT_CREAM = (253, 231, 199)   # belly / muzzle / paws
PINK = (244, 143, 160)
CHARCOAL = (52, 56, 66)
KEY = (216, 220, 227)
KEY_DARK = (168, 175, 188)
SCREEN = (37, 99, 235)        # electric blue
SCREEN_DEEP = (29, 78, 216)
WHITE = (255, 255, 255)
YELLOW = (255, 214, 64)
ALERT = (220, 38, 38)
ALERT_DEEP = (185, 28, 28)
GLOW = (255, 92, 92)

buf = bytearray(W * H * 3)


def _fill_span(y, x0, x1, color):
    """Fill pixels [x0, x1) on row y (buffer coordinates)."""
    if y < 0 or y >= H:
        return
    x0 = max(0, x0)
    x1 = min(W, x1)
    if x1 <= x0:
        return
    start = (y * W + x0) * 3
    buf[start:start + (x1 - x0) * 3] = bytes(color) * (x1 - x0)


def fill_all(color):
    buf[:] = bytes(color) * (W * H)


def rect(x, y, w, h, color):
    """Axis-aligned rectangle in 1024-space."""
    x0, x1 = int(x * SS), int((x + w) * SS)
    for yy in range(int(y * SS), int((y + h) * SS)):
        _fill_span(yy, x0, x1, color)


def ellipse(cx, cy, rx, ry, color):
    """Filled ellipse in 1024-space, scanline by scanline."""
    cyb, ryb = cy * SS, ry * SS
    y0, y1 = int(cyb - ryb), int(cyb + ryb) + 1
    for yy in range(y0, y1):
        t = (yy + 0.5 - cyb) / ryb
        if -1.0 <= t <= 1.0:
            dx = rx * SS * math.sqrt(1.0 - t * t)
            _fill_span(yy, int(cx * SS - dx), int(cx * SS + dx), color)


def circle(cx, cy, r, color):
    ellipse(cx, cy, r, r, color)


def rrect(x, y, w, h, rad, color):
    """Rounded rectangle in 1024-space."""
    rad = min(rad, w / 2.0, h / 2.0)
    y0, y1 = int(y * SS), int((y + h) * SS)
    for yy in range(y0, y1):
        cy = (yy + 0.5) / SS
        if cy < y + rad:
            dy = (y + rad) - cy
            inset = rad - math.sqrt(max(0.0, rad * rad - dy * dy))
        elif cy > y + h - rad:
            dy = cy - (y + h - rad)
            inset = rad - math.sqrt(max(0.0, rad * rad - dy * dy))
        else:
            inset = 0.0
        _fill_span(yy, int((x + inset) * SS), int((x + w - inset) * SS), color)


def polygon(points, color):
    """Filled polygon (even-odd scanline) in 1024-space."""
    ys = [p[1] for p in points]
    y0, y1 = int(min(ys) * SS), int(max(ys) * SS) + 1
    n = len(points)
    for yy in range(y0, y1):
        cy = (yy + 0.5) / SS
        nodes = []
        for i in range(n):
            x1, yy1 = points[i]
            x2, yy2 = points[(i + 1) % n]
            if (yy1 <= cy < yy2) or (yy2 <= cy < yy1):
                nodes.append(x1 + (cy - yy1) / (yy2 - yy1) * (x2 - x1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            _fill_span(yy, int(nodes[i] * SS), int(nodes[i + 1] * SS), color)


def capsule(x1, y1, x2, y2, width, color):
    """Thick line with round caps (limbs, tail, whiskers)."""
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / length * width / 2.0, dx / length * width / 2.0
    polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
             (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color)
    circle(x1, y1, width / 2.0, color)
    circle(x2, y2, width / 2.0, color)


def outlined_ellipse(cx, cy, rx, ry, fill, outline=INK, ow=7):
    ellipse(cx, cy, rx + ow, ry + ow, outline)
    ellipse(cx, cy, rx, ry, fill)


def outlined_rrect(x, y, w, h, rad, fill, outline=INK, ow=7):
    rrect(x - ow, y - ow, w + 2 * ow, h + 2 * ow, rad + ow, outline)
    rrect(x, y, w, h, rad, fill)


def outlined_polygon(points, fill, outline=INK, ow=7):
    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)
    grown = []
    for px, py in points:
        d = math.hypot(px - cx, py - cy) or 1.0
        grown.append((px + (px - cx) / d * ow, py + (py - cy) / d * ow))
    polygon(grown, outline)
    polygon(points, fill)


def outlined_capsule(x1, y1, x2, y2, width, fill, outline=INK, ow=7):
    capsule(x1, y1, x2, y2, width + 2 * ow, outline)
    capsule(x1, y1, x2, y2, width, fill)


# ------------------------------------------------------------------- font
# Tiny 5x7 bitmap font, written for this entry. Only the glyphs the
# on-screen gibberish and the alert box need.
GLYPHS = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "C": [".####", "#....", "#....", "#....", "#....", "#....", ".####"],
    "D": ["####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "F": ["#####", "#....", "#....", "####.", "#....", "#....", "#...."],
    "G": [".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "I": [".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "J": ["..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."],
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "Q": [".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "V": ["#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"],
    "X": ["#...#", ".#.#.", "..#..", "..#..", "..#..", ".#.#.", "#...#"],
    "Y": ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
    "Z": ["#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"],
    ";": [".....", "..#..", "..#..", ".....", "..#..", "..#..", ".#..."],
    " ": ["....."] * 7,
}


def text_width(s, scale):
    return len(s) * 6 * scale - scale


def draw_text(s, x, y, scale, color):
    """Draw string s with top-left at (x, y); glyph cell is 5x7 * scale."""
    for i, ch in enumerate(s.upper()):
        glyph = GLYPHS.get(ch, GLYPHS[" "])
        gx = x + i * 6 * scale
        for row, line in enumerate(glyph):
            for col, cell in enumerate(line):
                if cell == "#":
                    rect(gx + col * scale, y + row * scale, scale, scale, color)


def paw_print(cx, cy, scale, color):
    """Paw-print icon: one pad plus four toe beans."""
    ellipse(cx, cy + 14 * scale, 17 * scale, 13 * scale, color)
    for dx, dy in ((-24, -6), (-9, -16), (9, -16), (24, -6)):
        ellipse(cx + dx * scale, cy + dy * scale, 7.5 * scale, 10 * scale, color)


# ------------------------------------------------------------------ scene
def draw_monitor():
    # Stand first (mostly hidden behind keyboard and cat).
    polygon([(745, 470), (800, 470), (820, 760), (725, 760)], CHARCOAL)
    rrect(660, 740, 225, 34, 14, CHARCOAL)
    # Frame and screen.
    outlined_rrect(550, 42, 442, 448, 26, CHARCOAL, ow=8)
    rrect(578, 70, 386, 392, 14, SCREEN)
    rrect(578, 70, 386, 60, 14, SCREEN_DEEP)          # title bar strip
    rect(578, 112, 386, 18, SCREEN_DEEP)
    for i, dot in enumerate((ALERT, YELLOW, (74, 222, 128))):
        circle(606 + i * 34, 100, 10, dot)
    # The evidence: two giant lines of keyboard gibberish.
    draw_text("asdfghjkl;;", 588, 148, 5.75, WHITE)
    draw_text("qwerty zxcv", 588, 208, 5.75, YELLOW)
    # Red alert box with paw icon: the twist.
    outlined_rrect(592, 282, 358, 158, 18, ALERT, outline=WHITE, ow=5)
    paw_print(646, 352, 1.15, WHITE)
    draw_text("UNAUTHORIZED", 694, 310, 3.55, WHITE)
    draw_text("USER", 694, 368, 3.55, YELLOW)


def draw_keyboard():
    # Perspective slab: narrower at the back, wider at the front.
    outlined_polygon([(95, 748), (929, 748), (994, 986), (30, 986)],
                     CHARCOAL, ow=8)
    rows = [(762, 44), (818, 50), (880, 56), (946, 34)]
    for r, (ry, rh) in enumerate(rows):
        spread = 26 + r * 16                          # perspective widening
        x = 108 - spread
        right = 916 + spread
        cols = 13
        kw = (right - x) / cols
        for c in range(cols):
            kx = x + c * kw + 5
            color = KEY if (r + c) % 5 else KEY_DARK
            if r == 3 and 4 <= c <= 8:
                continue                              # spacebar drawn below
            rrect(kx, ry, kw - 10, rh - 10, 8, color)
    rrect(360, 946, 305, 26, 9, KEY)                  # spacebar
    # Keys glowing red where the guilty paw is pressing them down.
    for kx, ky, kw2, kh in ((586, 818, 52, 40), (648, 818, 52, 40),
                            (592, 880, 56, 46), (658, 880, 56, 46),
                            (724, 880, 56, 46)):
        rrect(kx, ky + 5, kw2, kh, 8, ALERT_DEEP)     # sunk shadow
        rrect(kx, ky, kw2, kh, 8, GLOW)


def draw_cat():
    cx = 375
    # Tail curling around the right side onto the keyboard.
    tail = [(585, 760), (700, 800), (782, 872)]
    for (x1, y1), (x2, y2) in zip(tail, tail[1:]):
        outlined_capsule(x1, y1, x2, y2, 62, CAT, ow=7)
    capsule(719, 816, 755, 856, 15, CAT_DARK)

    # Haunches and body sitting squarely on the keyboard.
    outlined_ellipse(cx - 205, 795, 105, 95, CAT)
    outlined_ellipse(cx + 205, 795, 105, 95, CAT)
    outlined_ellipse(cx, 625, 238, 252, CAT, ow=8)
    ellipse(cx, 700, 148, 168, CAT_CREAM)             # belly
    for sx, sy in ((cx - 205, 560), (cx - 218, 640), (cx + 212, 600)):
        capsule(sx, sy - 34, sx + 14, sy + 34, 17, CAT_DARK)

    # Raised "wasn't me" paw on the left, clear of the head.
    outlined_capsule(cx - 150, 580, 148, 458, 84, CAT, ow=7)
    outlined_ellipse(128, 410, 64, 80, CAT_CREAM, ow=7)
    ellipse(128, 434, 30, 24, PINK)                   # main pad
    for tx, ty in ((82, 374), (114, 358), (148, 358), (176, 378)):
        ellipse(tx, ty, 13, 17, PINK)                 # toe beans

    # Head: oversized, ears up, caught mid-denial.
    outlined_polygon([(cx - 168, 268), (cx - 196, 96), (cx - 58, 168)], CAT, ow=8)
    outlined_polygon([(cx + 168, 268), (cx + 196, 96), (cx + 58, 168)], CAT, ow=8)
    polygon([(cx - 150, 238), (cx - 168, 140), (cx - 84, 182)], PINK)
    polygon([(cx + 150, 238), (cx + 168, 140), (cx + 84, 182)], PINK)
    outlined_ellipse(cx, 335, 208, 196, CAT, ow=8)
    for sx in (cx - 62, cx, cx + 62):                 # forehead stripes
        capsule(sx, 152, sx, 196, 16, CAT_DARK)
    ellipse(cx, 452, 118, 74, CAT_CREAM)              # muzzle

    # Huge innocent eyes looking up and AWAY from the screen (to the left).
    for ex in (cx - 84, cx + 84):
        outlined_ellipse(ex, 330, 56, 68, WHITE, ow=6)
        circle(ex - 28, 298, 21, INK)                 # pupil up-left, away
        circle(ex - 35, 290, 7, WHITE)                # highlight
    # One brow raised higher than the other: pure denial.
    capsule(cx - 140, 248, cx - 44, 232, 13, INK)
    capsule(cx + 44, 222, cx + 140, 240, 13, INK)
    # Tiny nose and small flat "who, me?" mouth.
    polygon([(cx - 20, 420), (cx + 20, 420), (cx, 444)], PINK)
    capsule(cx, 444, cx, 458, 7, INK)
    capsule(cx - 34, 466, cx, 458, 7, INK)
    capsule(cx, 458, cx + 34, 466, 7, INK)
    for side in (-1, 1):                              # whiskers
        for wy, tilt in ((428, -14), (452, 2), (476, 18)):
            capsule(cx + side * 92, wy, cx + side * 196, wy + tilt, 6, INK)

    # Guilty arm reaching down to the glowing keys.
    outlined_capsule(cx + 168, 640, 648, 800, 88, CAT, ow=7)
    # Oversized paw squashing several keys at once.
    outlined_ellipse(678, 838, 102, 66, CAT_CREAM, ow=7)
    for tx in (612, 660, 708, 752):                   # toe separations
        capsule(tx, 792, tx + 4, 824, 7, INK)
    for tx, ty in ((622, 856), (676, 868), (730, 856)):
        ellipse(tx, ty, 17, 12, PINK)                 # toe beans peeking out


def render():
    fill_all(CREAM_BG)
    circle(430, 500, 430, HALO)                       # soft backdrop halo
    draw_monitor()
    draw_keyboard()
    draw_cat()


# ------------------------------------------------------------- PNG output
def downsample():
    """Box-average the supersampled buffer down to SIZE x SIZE."""
    out = bytearray(SIZE * SIZE * 3)
    ss2 = SS * SS
    for y in range(SIZE):
        for x in range(SIZE):
            r = g = b = 0
            for dy in range(SS):
                base = ((y * SS + dy) * W + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    r += buf[i]
                    g += buf[i + 1]
                    b += buf[i + 2]
            o = (y * SIZE + x) * 3
            out[o] = r // ss2
            out[o + 1] = g // ss2
            out[o + 2] = b // ss2
    return bytes(out)


def png_bytes(rgb):
    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)                                 # filter: none
        raw.extend(rgb[y * stride:(y + 1) * stride])

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
            + chunk(b"IEND", b""))


def main():
    render()
    data = png_bytes(downsample())
    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    try:
        os.makedirs(outdir, exist_ok=True)
        path = os.path.join(outdir, "entry.png")
        with open(path, "wb") as fh:
            fh.write(data)
    except OSError:
        os.makedirs("output", exist_ok=True)
        path = os.path.join("output", "entry.png")
        with open(path, "wb") as fh:
            fh.write(data)
    print("wrote %s (%d bytes)" % (path, len(data)))


if __name__ == "__main__":
    main()
