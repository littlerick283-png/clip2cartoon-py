"""Layered sets: backgrounds drawn in depth layers, laid out for the canvas they're used in.

Each set is drawn as
    far   opaque back wall / sky, softly out of focus
    mid   furniture and props around the character, sharp
    near  an out-of-focus object at a frame edge, drawn OVER the character
    glow  small lights that twinkle or flicker (optional, on the mid plane)
plus the light it casts on the character (which side, what colour) and the colour
grade it suggests. Layers are drawn a little larger than the canvas (a margin on
every side) so the renderer can slide them for parallax without showing an edge.

Layouts are written per orientation: in a vertical frame the character covers the
middle and bottom, so a set's detail goes in the top band and the side columns.

    python tools/sets.py bedroom 1080x1920 -o preview.png     # flattened preview
"""
import json
import math
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

SS = 2              # supersampling while drawing
MARGIN = 0.035      # extra on every side, as a fraction of the canvas' long edge
VERSION = 2         # bump to rebuild cached sets

# depth factors the renderer uses for parallax (character plane = 1.0)
DEPTH = {"far": 0.55, "mid": 0.85, "near": 1.35}

# light each set casts on the character: lit side, key colour, rim colour, shadow tint, suggested grade.
# Every set is lit from the right, matching the rim light already drawn into the rigs.
LIGHT = {
    "bedroom":      dict(side="right", key=(255, 226, 180), rim=(255, 214, 160), shadow=(118, 104, 150), grade="warm"),
    "studio":       dict(side="right", key=(236, 240, 255), rim=(214, 226, 255), shadow=(96, 98, 128), grade="none"),
    "desert_base":  dict(side="right", key=(255, 238, 200), rim=(255, 230, 182), shadow=(132, 112, 104), grade="warm"),
    "night_street": dict(side="right", key=(255, 196, 124), rim=(255, 184, 110), shadow=(52, 62, 120), grade="night"),
    "classroom":    dict(side="right", key=(232, 242, 255), rim=(226, 236, 255), shadow=(104, 112, 134), grade="cool"),
}


def available() -> list[str]:
    return sorted(LIGHT)


def _rgb(v, default):
    if isinstance(v, str) and v.startswith("#") and len(v) == 7:
        return tuple(int(v[i:i + 2], 16) for i in (1, 3, 5))
    if isinstance(v, (list, tuple)) and len(v) >= 3:
        return tuple(int(c) for c in v[:3])
    return default


def _mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Painter:
    """Draws in design units: the canvas' short edge is 1080 units (1080x1920 vertical, 1920x1080 wide).
    (0, 0) is the canvas' top-left; the margin lies outside it, at negative coordinates and past DW/DH."""

    def __init__(self, W, H):
        self.W, self.H = W, H
        self.port = H > W
        self.ppu = min(W, H) / 1080                 # canvas px per design unit
        self.DW, self.DH = W / self.ppu, H / self.ppu
        self.m = round(MARGIN * max(W, H))          # margin, canvas px
        self.mu = self.m / self.ppu                 # margin, design units
        self.size = ((W + 2 * self.m) * SS, (H + 2 * self.m) * SS)
        self.k = self.ppu * SS
        self.layers = {}

    # coordinates
    def p(self, x, y):
        return ((x + self.mu) * self.k, (y + self.mu) * self.k)

    def b(self, x0, y0, x1, y1):
        return [*self.p(x0, y0), *self.p(x1, y1)]

    def pts(self, *v):
        return [self.p(v[i], v[i + 1]) for i in range(0, len(v), 2)]

    def lw(self, v):
        return max(1, int(v * self.k))

    # layers
    def layer(self, name, fill=None):
        if name not in self.layers:
            mode, col = ("RGB", fill) if name == "far" else ("RGBA", (0, 0, 0, 0))
            self.layers[name] = Image.new(mode, self.size, col or (0, 0, 0))
        return self.layers[name]

    def draw(self, name):
        return ImageDraw.Draw(self.layer(name))

    def vgrad(self, name, c1, c2, y0=None, y1=None):
        img = self.layer(name)
        d = ImageDraw.Draw(img)
        y0 = -self.mu if y0 is None else y0
        y1 = self.DH + self.mu if y1 is None else y1
        a, z = int(self.p(0, y0)[1]), int(self.p(0, y1)[1])
        for yy in range(max(0, a), min(img.height, z)):
            d.line([(0, yy), (img.width, yy)], fill=_mix(c1, c2, (yy - a) / max(1, z - a)))
        if a > 0:
            d.rectangle([0, 0, img.width, a], fill=c1)
        if z < img.height:
            d.rectangle([0, z, img.width, img.height], fill=c2)

    def glow_spot(self, name, cx, cy, rx, ry, col, alpha=110, blur=60):
        """Soft light pool (window light, lamp glow) composited onto a layer."""
        img = self.layer(name)
        m = Image.new("L", self.size, 0)
        ImageDraw.Draw(m).ellipse(self.b(cx - rx, cy - ry, cx + rx, cy + ry), fill=alpha)
        m = m.filter(ImageFilter.GaussianBlur(blur * self.k))
        if img.mode == "RGB":
            img.paste(Image.new("RGB", self.size, col), (0, 0), m)
        else:
            over = Image.new("RGBA", self.size, col + (0,))
            over.putalpha(m)
            img.alpha_composite(over)

    def finish(self):
        """Downsample to canvas size (+ margins) and apply depth of field."""
        out = {}
        w, h = self.size[0] // SS, self.size[1] // SS
        for name, img in self.layers.items():
            small = img.resize((w, h), Image.LANCZOS)
            blur = {"far": 1.6, "near": 7.0}.get(name.split("_")[0], 0)
            if blur:
                small = small.filter(ImageFilter.GaussianBlur(blur * self.ppu))
            out[name] = small
        return out


# ------------------------------------------------------------------ shared props

def _window(P, x0, y0, w, h, sky_top, sky_bot, frame=(238, 238, 242)):
    """Window with sky behind it, on the far wall."""
    d = P.draw("far")
    steps = 24
    for i in range(steps):
        d.rectangle(P.b(x0, y0 + h * i / steps, x0 + w, y0 + h * (i + 1) / steps + 1), fill=_mix(sky_top, sky_bot, i / steps))
    d.rectangle(P.b(x0 - 14, y0 - 14, x0 + w + 14, y0 + h + 14), outline=frame, width=P.lw(16))
    d.line(P.pts(x0 + w / 2, y0, x0 + w / 2, y0 + h), fill=frame, width=P.lw(10))
    d.line(P.pts(x0, y0 + h / 2, x0 + w, y0 + h / 2), fill=frame, width=P.lw(10))
    d.rectangle(P.b(x0 - 30, y0 + h + 10, x0 + w + 30, y0 + h + 34), fill=(222, 222, 228))  # sill


def _poster(P, layer, x, y, w, h, col, rng, tilt=0.0):
    d = P.draw(layer)
    cx, cy = x + w / 2, y + h / 2
    c, s = math.cos(tilt), math.sin(tilt)

    def rot(px, py):
        return (cx + (px - cx) * c - (py - cy) * s, cy + (px - cx) * s + (py - cy) * c)

    corners = [rot(x, y), rot(x + w, y), rot(x + w, y + h), rot(x, y + h)]
    d.polygon(P.pts(*[v + 8 for q in corners for v in q]), fill=(60, 56, 80))   # shadow
    d.polygon(P.pts(*[v for q in corners for v in q]), fill=(250, 250, 250))
    inner = [rot(x + 10, y + 10), rot(x + w - 10, y + 10), rot(x + w - 10, y + h - 10), rot(x + 10, y + h - 10)]
    d.polygon(P.pts(*[v for q in inner for v in q]), fill=col)
    # simple graphic: a big circle and two bars (no text, no logos)
    ox, oy = rot(cx, y + h * 0.4)
    r = w * 0.26
    d.ellipse(P.b(ox - r, oy - r, ox + r, oy + r), fill=_mix(col, (255, 255, 255), 0.45))
    for i, f in enumerate((0.72, 0.82)):
        a, z = rot(x + w * 0.2, y + h * f), rot(x + w * (0.8 - 0.2 * i), y + h * f)
        d.line(P.pts(*a, *z), fill=_mix(col, (20, 20, 30), 0.35), width=P.lw(12))


def _plant(P, layer, x, y, sc, col=(64, 128, 84), pot=(196, 110, 80)):
    d = P.draw(layer)
    rng = random.Random(int(x * 7 + y))
    for i in range(9):
        ang = -math.pi / 2 + (i - 4) * 0.32 + rng.uniform(-0.08, 0.08)
        L = sc * rng.uniform(150, 230)
        tx, ty = x + math.cos(ang) * L, y - 40 * sc + math.sin(ang) * L
        nx, ny = -math.sin(ang) * sc * 30, math.cos(ang) * sc * 30
        mx, my = (x + tx) / 2, (y - 40 * sc + ty) / 2
        d.polygon(P.pts(x, y - 40 * sc, mx + nx, my + ny, tx, ty, mx - nx, my - ny),
                  fill=_mix(col, (20, 40, 26), 0.25 * (i % 3) / 2))
    d.polygon(P.pts(x - 70 * sc, y - 50 * sc, x + 70 * sc, y - 50 * sc, x + 52 * sc, y + 70 * sc, x - 52 * sc, y + 70 * sc), fill=pot)
    d.rectangle(P.b(x - 76 * sc, y - 62 * sc, x + 76 * sc, y - 40 * sc), fill=_mix(pot, (255, 255, 255), 0.15))


def _string_lights(P, x0, x1, y, sag, n, layer="mid"):
    """Wire on the mid layer; bulbs split across two glow layers that twinkle out of step."""
    d = P.draw(layer)
    pts = [(x0 + (x1 - x0) * i / 40, y + sag * math.sin(i / 40 * math.pi)) for i in range(41)]
    d.line(P.pts(*[v for q in pts for v in q]), fill=(60, 56, 70), width=P.lw(3))
    cols = [(255, 214, 120), (255, 170, 150), (190, 230, 255), (255, 236, 170)]
    for i in range(n):
        t = (i + 0.5) / n
        bx, by = x0 + (x1 - x0) * t, y + sag * math.sin(t * math.pi) + 12
        g = P.draw(f"glow_{'ab'[i % 2]}")
        c = cols[i % len(cols)]
        g.ellipse(P.b(bx - 26, by - 26, bx + 26, by + 26), fill=c + (90,))
        g.ellipse(P.b(bx - 11, by - 13, bx + 11, by + 13), fill=c + (255,))


# ------------------------------------------------------------------ sets

def _bedroom(P, s, rng):
    DW, DH = P.DW, P.DH
    wall_a, wall_b = (204, 208, 232), (178, 182, 214)
    P.vgrad("far", wall_a, wall_b)
    far = P.draw("far")
    if P.port:
        wx, wy, ww, wh = 690, 130, 330, 400        # window top-right, light falls from the right
        posters = [(40, 160, 220, 290, (226, 96, 92), -0.05), (70, 520, 170, 230, (84, 146, 204), 0.04)]
        floor_y = 1500
    else:
        wx, wy, ww, wh = 1430, 140, 380, 400
        posters = [(110, 150, 230, 300, (226, 96, 92), -0.05), (390, 230, 180, 240, (84, 146, 204), 0.05)]
        floor_y = 820
    far.rectangle(P.b(-P.mu, floor_y, DW + P.mu, DH + P.mu), fill=(150, 118, 96))
    for i in range(int((DW + 2 * P.mu) / 120) + 2):   # floorboards
        x = -P.mu + i * 120
        far.line(P.pts(x, floor_y, x - 40, DH + P.mu), fill=(136, 106, 86), width=P.lw(3))
    _window(P, wx, wy, ww, wh, (150, 196, 238), (250, 224, 180))
    P.glow_spot("far", wx + ww * 0.3, wy + wh * 1.1, ww * 1.1, wh * 0.9, (255, 228, 176), alpha=90, blur=70)
    for x, y, w, h, c, t in posters:
        _poster(P, "far", x, y, w, h, c, rng, t)
    # mid: shelf + plant on the side away from the window, string lights across the top
    mid = P.draw("mid")
    if P.port:
        sx, sy, sw = -20, 860, 190
        _plant(P, "mid", 940, 1010, 0.7)
        _string_lights(P, 20, DW - 20, 50, 70, 16)
    else:
        sx, sy, sw = 70, 620, 330
        _plant(P, "mid", 1700, 880, 1.0)
        d2 = P.draw("mid")    # bed, low left
        d2.rounded_rectangle(P.b(-80, 760, 470, 1080), radius=int(30 * P.k), fill=(92, 112, 172), outline=(62, 76, 124), width=P.lw(6))
        _string_lights(P, 620, 1320, 60, 60, 18)
    mid.rectangle(P.b(sx, sy, sx + sw, sy + 22), fill=(126, 90, 64))      # shelf
    bx = sx + 14
    for i in range(int(sw / 34)):
        bh = rng.uniform(70, 110)
        bw = rng.uniform(22, 30)
        mid.rectangle(P.b(bx, sy - bh, bx + bw, sy), fill=rng.choice([(190, 70, 70), (70, 110, 170), (230, 190, 90), (90, 150, 110), (150, 100, 170)]))
        bx += bw + 4
        if bx > sx + sw - 30:
            break
    # near: out-of-focus leaves in the bottom corner, in front of the character
    if P.port:
        _plant(P, "near", -40, DH + 20, 1.6, col=(48, 96, 64), pot=(40, 40, 40))
    else:
        _plant(P, "near", -30, DH + 40, 1.5, col=(48, 96, 64), pot=(40, 40, 40))


def _studio(P, s, rng):
    DW, DH = P.DW, P.DH
    c1, c2 = _rgb(s.get("bg_color2"), (70, 90, 150)), _rgb(s.get("bg_color"), (30, 36, 70))
    P.vgrad("far", c1, c2)
    cy = DH * (0.33 if P.port else 0.4)
    P.glow_spot("far", DW / 2, cy, DW * 0.48, DH * 0.32, _mix(c1, (255, 255, 255), 0.35), alpha=150, blur=90)
    far = P.draw("far")
    floor_y = DH * (0.8 if P.port else 0.84)
    far.rectangle(P.b(-P.mu, floor_y, DW + P.mu, DH + P.mu), fill=_mix(c2, (0, 0, 0), 0.25))
    # mid: two softbox lights on stands, aimed in
    mid = P.draw("mid")
    xs = (70, DW - 70) if P.port else (230, DW - 230)
    top = DH * (0.16 if P.port else 0.2)
    for i, x in enumerate(xs):
        sgn = 1 if i == 0 else -1
        mid.line(P.pts(x, top + 120, x, floor_y + 20), fill=(30, 30, 36), width=P.lw(10))
        for a in (-1, 1):
            mid.line(P.pts(x, floor_y - 40, x + a * 70, floor_y + 30), fill=(30, 30, 36), width=P.lw(8))
        box = [x - 90 * sgn, top, x + 90 * sgn, top + 130]
        mid.polygon(P.pts(x - 40 * sgn, top + 10, x + 90 * sgn, top - 40, x + 90 * sgn, top + 170, x - 40 * sgn, top + 120), fill=(24, 24, 30))
        P.draw("glow_a").polygon(P.pts(x - 20 * sgn, top + 18, x + 78 * sgn, top - 22, x + 78 * sgn, top + 152, x - 20 * sgn, top + 112), fill=(250, 250, 255, 235))
        del box
    # near: a boom mic sneaking in from the top corner, out of focus
    near = P.draw("near")
    if P.port:
        near.line(P.pts(DW + 60, -40, DW - 210, 210), fill=(26, 26, 30), width=P.lw(22))
        near.rounded_rectangle(P.b(DW - 300, 170, DW - 170, 260), radius=int(40 * P.k), fill=(40, 40, 46))
    else:
        near.line(P.pts(DW + 60, -40, DW - 300, 180), fill=(26, 26, 30), width=P.lw(22))
        near.rounded_rectangle(P.b(DW - 400, 140, DW - 250, 240), radius=int(44 * P.k), fill=(40, 40, 46))


def _desert_base(P, s, rng):
    DW, DH = P.DW, P.DH
    hz = DH * (0.36 if P.port else 0.56)                 # horizon
    P.vgrad("far", (104, 160, 216), (236, 226, 204), None, hz)
    far = P.draw("far")
    P.glow_spot("far", DW * 0.78, hz - DH * 0.22, 160, 160, (255, 246, 214), alpha=200, blur=50)   # sun haze
    x = -P.mu
    while x < DW + P.mu:                                  # distant mesas
        w = rng.uniform(260, 460)
        h = rng.uniform(40, 110)
        far.polygon(P.pts(x, hz, x + w * 0.2, hz - h, x + w * 0.8, hz - h, x + w, hz), fill=(196, 170, 150))
        x += w * 0.8
    far.rectangle(P.b(-P.mu, hz, DW + P.mu, DH + P.mu), fill=(214, 188, 140))
    for _ in range(200):
        gx, gy = rng.uniform(-P.mu, DW + P.mu), rng.uniform(hz + 10, DH + P.mu)
        far.ellipse(P.b(gx - 12, gy - 3, gx + 12, gy + 3), fill=rng.choice([(200, 172, 124), (226, 202, 158)]))
    # mid: flat-roof buildings on both sides, a barrier
    mid = P.draw("mid")
    if P.port:
        blds = [(-60, 240, 250), (DW - 210, 280, 300)]
    else:
        blds = [(-40, 420, 300), (420, 280, 210), (1330, 300, 250), (1640, 340, 330)]
    for bx, bw, bh in blds:
        col = rng.choice([(206, 190, 160), (196, 178, 146), (214, 200, 172)])
        mid.rectangle(P.b(bx, hz - bh, bx + bw, hz + 14), fill=col, outline=_mix(col, (0, 0, 0), 0.2), width=P.lw(3))
        mid.rectangle(P.b(bx, hz - bh, bx + bw, hz - bh + 14), fill=_mix(col, (0, 0, 0), 0.12))
        for wx in range(int(bx + 30), int(bx + bw - 40), 90):
            mid.rectangle(P.b(wx, hz - bh + 50, wx + 40, hz - bh + 92), fill=_mix(col, (40, 30, 24), 0.55))
    by = hz + (90 if P.port else 120)
    for fx in ((90, DW - 90) if P.port else (280, DW - 280)):
        mid.polygon(P.pts(fx - 90, by + 80, fx + 90, by + 80, fx + 66, by, fx - 66, by), fill=(184, 178, 168), outline=(142, 136, 128), width=P.lw(3))
    # near: an out-of-focus chain-link fence post at the edge
    near = P.draw("near")
    px = DW - 30 if P.port else DW - 60
    near.rectangle(P.b(px - 22, -P.mu, px + 22, DH + P.mu), fill=(110, 112, 116))
    for yy in range(-40, int(DH) + 80, 60):
        near.line(P.pts(px, yy, DW + P.mu, yy + 60), fill=(130, 132, 136), width=P.lw(5))
        near.line(P.pts(px, yy + 60, DW + P.mu, yy), fill=(130, 132, 136), width=P.lw(5))


def _night_street(P, s, rng):
    DW, DH = P.DW, P.DH
    P.vgrad("far", (12, 16, 38), (44, 38, 78), None, DH * 0.7)
    far = P.draw("far")
    for _ in range(90):
        x, y = rng.uniform(-P.mu, DW + P.mu), rng.uniform(-P.mu, DH * 0.25)
        r = rng.choice((1.5, 2, 2.5))
        far.ellipse(P.b(x - r, y - r, x + r, y + r), fill=(230, 230, 250))
    base = DH * (0.62 if P.port else 0.74)
    x = -P.mu
    while x < DW + P.mu:                                     # distant skyline
        w, h = rng.uniform(80, 170), rng.uniform(160, 420)
        far.rectangle(P.b(x, base - h, x + w, base + 10), fill=(34, 34, 60))
        for wy in range(int(base - h + 20), int(base), 34):
            for wx in range(int(x + 12), int(x + w - 16), 26):
                if rng.random() < 0.3:
                    far.rectangle(P.b(wx, wy, wx + 10, wy + 14), fill=(120, 110, 90))
        x += w + rng.uniform(4, 16)
    far.rectangle(P.b(-P.mu, base, DW + P.mu, DH + P.mu), fill=(30, 30, 42))
    # mid: near buildings at the sides with lit windows (some flicker), a streetlight, a neon sign
    mid = P.draw("mid")
    side_w = 230 if P.port else 420
    for bx in (-P.mu, DW - side_w):
        top = DH * (0.06 if P.port else 0.12)
        mid.rectangle(P.b(bx, top, bx + side_w + P.mu, DH + P.mu), fill=(26, 26, 40))
        for wy in range(int(top + 40), int(base - 20), 80):
            for wx in range(int(bx + 30), int(bx + side_w - 30), 70):
                if rng.random() < 0.6:
                    c = rng.choice([(250, 210, 120), (240, 180, 90), (180, 200, 240)])
                    tgt = "mid" if rng.random() < 0.8 else f"glow_{rng.choice('ab')}"
                    a = (255,) if tgt != "mid" else ()
                    P.draw(tgt).rectangle(P.b(wx, wy, wx + 38, wy + 46), fill=c + a)
    lx = DW - side_w - 70
    ly = DH * (0.12 if P.port else 0.18)
    mid.line(P.pts(lx, ly, lx, DH + P.mu), fill=(50, 52, 64), width=P.lw(14))
    mid.line(P.pts(lx, ly, lx - 90, ly), fill=(50, 52, 64), width=P.lw(12))
    mid.rectangle(P.b(lx - 130, ly - 6, lx - 60, ly + 18), fill=(70, 70, 80))
    P.glow_spot("mid", lx - 95, ly + 60, 170, 120, (255, 190, 110), alpha=120, blur=50)
    P.draw("mid").ellipse(P.b(lx - 112, ly + 6, lx - 78, ly + 30), fill=(255, 230, 170, 255))
    nx, ny = (24, DH * 0.27) if P.port else (60, DH * 0.38)   # neon sign on the left building: a heart, no words
    g = P.draw("glow_a")
    hc = (255, 80, 170)
    for w, a in ((22, 70), (8, 255)):
        g.arc(P.b(nx + 20, ny, nx + 100, ny + 80), 140, 360, fill=hc + (a,), width=P.lw(w))
        g.arc(P.b(nx + 90, ny, nx + 170, ny + 80), 180, 40, fill=hc + (a,), width=P.lw(w))
        g.line(P.pts(nx + 28, ny + 60, nx + 95, ny + 130, nx + 162, ny + 60), fill=hc + (a,), width=P.lw(w))
    # near: an out-of-focus pole and sign edge in front
    near = P.draw("near")
    px = 24 if P.port else 70
    near.rectangle(P.b(px - 26, -P.mu, px + 26, DH + P.mu), fill=(20, 22, 30))


def _classroom(P, s, rng):
    DW, DH = P.DW, P.DH
    P.vgrad("far", (214, 222, 206), (190, 200, 186))
    far = P.draw("far")
    if P.port:
        bx0, by0, bx1, by1 = 40, 90, DW - 40, 420
        wx, wy, ww, wh = DW - 200, 520, 180, 420
        clock = (120, 620)
    else:
        bx0, by0, bx1, by1 = 300, 110, 1620, 520
        wx, wy, ww, wh = 1680, 160, 220, 520
        clock = (170, 210)
    far.rectangle(P.b(bx0 - 18, by0 - 18, bx1 + 18, by1 + 18), fill=(150, 112, 74))       # chalkboard
    far.rectangle(P.b(bx0, by0, bx1, by1), fill=(46, 82, 66))
    chalk = (226, 232, 226)
    for i in range(3):                                                                    # scribbles: not words
        y = by0 + 60 + i * 80
        x = bx0 + 60
        while x < bx1 - 160 and x < bx0 + 60 + rng.uniform(380, 900):
            w = rng.uniform(30, 90)
            far.line(P.pts(x, y + rng.uniform(-6, 6), x + w, y + rng.uniform(-6, 6)), fill=chalk, width=P.lw(5))
            x += w + rng.uniform(16, 30)
    far.ellipse(P.b(bx1 - 260, by0 + 70, bx1 - 120, by0 + 210), outline=chalk, width=P.lw(5))
    far.line(P.pts(bx1 - 190, by0 + 70, bx1 - 190, by0 + 210), fill=chalk, width=P.lw(4))
    far.rectangle(P.b(bx0, by1 + 18, bx1, by1 + 34), fill=(130, 96, 64))                  # chalk tray
    _window(P, wx, wy, ww, wh, (160, 204, 240), (226, 238, 250), frame=(240, 240, 236))
    P.glow_spot("far", wx, wy + wh * 0.6, ww * 1.6, wh * 0.9, (236, 244, 255), alpha=70, blur=80)
    cx, cy = clock
    far.ellipse(P.b(cx - 56, cy - 56, cx + 56, cy + 56), fill=(250, 250, 248), outline=(60, 60, 64), width=P.lw(8))
    far.line(P.pts(cx, cy, cx, cy - 38), fill=(40, 40, 44), width=P.lw(6))
    far.line(P.pts(cx, cy, cx + 28, cy + 8), fill=(40, 40, 44), width=P.lw(6))
    # mid: a bookcase low on the left, a globe on top
    mid = P.draw("mid")
    if P.port:
        kx, ky, kw, kh = -30, 820, 200, 300
    else:
        kx, ky, kw, kh = 60, 640, 340, 440
    mid.rectangle(P.b(kx, ky, kx + kw, ky + kh), fill=(136, 98, 66), outline=(100, 72, 48), width=P.lw(5))
    for r in range(3):
        sy = ky + 20 + r * (kh - 20) / 3
        bx = kx + 16
        while bx < kx + kw - 30:
            bw, bh = rng.uniform(18, 28), rng.uniform(60, (kh - 20) / 3 - 12)
            mid.rectangle(P.b(bx, sy + (kh - 20) / 3 - 10 - bh, bx + bw, sy + (kh - 20) / 3 - 10),
                          fill=rng.choice([(170, 60, 60), (60, 100, 160), (210, 170, 80), (80, 140, 100)]))
            bx += bw + 3
    gx, gy = kx + kw * 0.55, ky - 70
    mid.ellipse(P.b(gx - 60, gy - 60, gx + 60, gy + 60), fill=(90, 150, 200), outline=(60, 60, 64), width=P.lw(4))
    mid.ellipse(P.b(gx - 30, gy - 40, gx + 20, gy + 10), fill=(110, 170, 100))
    mid.line(P.pts(gx, gy + 60, gx, gy + 70), fill=(80, 80, 84), width=P.lw(8))
    mid.rectangle(P.b(gx - 40, gy + 66, gx + 40, gy + 76), fill=(80, 80, 84))
    # near: out-of-focus desk corner at the bottom right
    near = P.draw("near")
    near.polygon(P.pts(DW - 260, DH + P.mu, DW - 120, DH - 150, DW + P.mu, DH - 170, DW + P.mu, DH + P.mu), fill=(168, 124, 82))
    near.line(P.pts(DW - 120, DH - 150, DW + P.mu, DH - 170), fill=(196, 152, 104), width=P.lw(14))


DRAW = {"bedroom": _bedroom, "studio": _studio, "desert_base": _desert_base,
        "night_street": _night_street, "classroom": _classroom}


def draw_set(kind: str, W: int, H: int, spec: dict | None = None) -> dict | None:
    """{layer name: PIL image} for a layered set, or None if `kind` has no layered version."""
    if kind not in DRAW:
        return None
    P = Painter(W, H)
    P.layer("far", (0, 0, 0))
    P.layer("mid")
    DRAW[kind](P, spec or {}, random.Random(sum(map(ord, kind))))
    return P.finish()


def build_set(spec: dict, W: int, H: int, out: Path) -> dict | None:
    """Write set layers into `out` (far.png, mid.png, near.png, glow_*.png, set.json). Returns set.json."""
    kind = spec.get("background")
    layers = draw_set(kind, W, H, spec)
    if layers is None:
        return None
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.png"):
        old.unlink()
    for name, img in layers.items():
        img.save(out / f"{name}.png")
    meta = {"version": VERSION, "kind": kind, "size": [W, H], "margin": round(MARGIN * max(W, H)),
            "layers": sorted(layers), "depth": DEPTH, "light": LIGHT[kind],
            "colors": [spec.get("bg_color"), spec.get("bg_color2")]}
    (out / "set.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return meta


def flatten(layers: dict, W: int, H: int) -> Image.Image:
    """Preview: all layers stacked at rest, cropped to the canvas."""
    img = layers["far"].convert("RGBA")
    for name in ["mid"] + sorted(n for n in layers if n.startswith("glow")):
        img.alpha_composite(layers[name])
    if "near" in layers:
        img.alpha_composite(layers["near"])
    m = (img.width - W) // 2
    return img.crop((m, m, m + W, m + H)).convert("RGB")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=available())
    ap.add_argument("canvas", nargs="?", default="1080x1920")
    ap.add_argument("-o", "--output", default="set_preview.png")
    a = ap.parse_args()
    W, H = (int(v) for v in a.canvas.lower().split("x"))
    flatten(draw_set(a.kind, W, H), W, H).save(a.output)
    print(a.output)
    sys.exit(0)
