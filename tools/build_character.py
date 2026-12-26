"""Character builder: turn a short JSON description into a complete puppet rig.

    python tools/build_character.py --preset alien_cowboy
    python tools/build_character.py --spec my_guy.json [--out assets/characters/my_guy]
    python tools/build_character.py --list

Writes body/eyes/brows/mouths, expressions/<mood>/ (happy, angry, surprised, sad)
and background.png. Every key in DEFAULTS can be set in the spec; see
characters/README.md for the full option list.
"""
import argparse
import json
import math
import random
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
PRESETS = ROOT / "characters"

DEFAULTS = {
    "name": "character",
    "canvas": "1920x1080",
    "head": "round",            # round | alien | robot
    "face": "round",            # round | oval | square | long | wide | heart | jowly | peanut (face shape, round heads)
    "skin": "#ffd6aa",
    "ears": "auto",             # auto | none | human | small | round | pointy | floppy
    "nose": "auto",             # auto | none | human | button | slits
    "snout": False,             # lighter muzzle patch (animals)
    "snout_color": None,
    "cheeks": False,            # always-on cheek patches; off by default (a blush shows only when happy)
    "blush": True,              # soft blush that appears with the happy mood
    "cheek_color": None,        # default: pink for round heads, shade for others
    "eyes": "auto",             # auto | round | alien | robot | dot
    "eye_color": "#3a2a20",     # iris (round), glow (robot)
    "eye_shape": "round",       # round | narrow | wide | sleepy (round eyes)
    "eye_size": 1.0,            # eye size, e.g. 0.85 small, 1.2 big
    "brow_shape": "straight",   # straight | arched | unibrow
    "teeth": "normal",          # normal | gap | gold | missing | braces | buck
    "rest_mouth": "smile",      # smile | smirk | flat | frown (closed-mouth shape)
    "lips": "thin",             # thin | full
    "lip_color": None,          # full lips colour (default: a darker shade of the skin)
    "mouth_size": 1.0,          # mouth width, e.g. 1.2 wide
    "neutral_brows": "auto",    # show brows when not emoting
    "brow_color": None,
    "brow_size": 1.0,           # eyebrow thickness, e.g. 1.5 for bushy
    "wrinkles": False,          # forehead lines, eye bags, smile lines
    "hair": "none",             # none | short | spiky | long | bun | curly | afro | swept | balding | powdered (18th-century wig) | locs | braids | buzz | mohawk | ponytail
    "hair_color": "#5a3723",
    "facial_hair": "none",      # none | mustache | thin_mustache | stubble | goatee | van_dyke | chinstrap | boxed | beard | full
    "hat": "none",              # none | cowboy | cap | tophat | beanie | crown | wizard | chef | bandana | helmet
    "hat_color": "#e8d6ac",
    "hat_accent": "#785537",
    "glasses": "none",          # none | round | shades
    "mask": "none",             # none | luchador (full head mask with a face panel and mouth hole) | balaclava (knit ski mask: eye holes, mouth hole)
    "mask_color": "#c8302c",
    "mask_accent": "#2f4fae",
    "mask_holes": "dark",       # balaclava holes: dark | skin (the face shows through)
    "glasses_color": "#222222",
    "outfit": "tshirt",         # suit | tshirt | hoodie | army | robe (open, sequined, bare chest) | singlet | dress_shirt (no jacket, loosened tie) | polo | shirtless | colonial (brocade coat + lace cravat)
    "outfit_color": "#4682dc",
    "outfit_pattern": "none",   # none | tiedye | plaid | rainbow | argyle | stripes | pinstripe | polka | confetti (on the outfit colour areas)
    "jacket": "none",           # none | open (an open jacket over the outfit)
    "jacket_color": "#2a2a30",
    "robe_inner": None,         # robe outfit: colour of a T-shirt under the robe (None = bare chest)
    "lashes": False,            # eyelashes on round eyes
    "wavy": False,              # wavy edges on long hair
    "sidelocks": False,         # long curls hanging in front of the ears
    "hat_pattern": "none",      # none | zebra (stripes on the hat)
    "shirt_color": "#e1e8f0",
    "tie": False,
    "tie_color": "#be232d",
    "tie_stripes": True,        # false: a plain solid tie
    "vest": None,               # suit only: waistcoat colour for a three-piece (None = no vest)
    "pin": False,
    "pattern_colors": [],       # colours for tiedye/rainbow, e.g. ["#a8cce8", "#f4f8fc", "#7ab0dc"] (empty = built-in palette)
    "sleeve_color": None,       # arm colour override (useful with patterned outfits)
    "prop": "none",             # none | mic | cup | bag | phone (held in the right hand) | belt (over the shoulder)
    "prop_color": None,
    "camo": True,               # camo pattern on the army shirt
    "chain": False,             # gold neck chain
    "chain_color": "#d4af37",
    "pendant": "",              # letter(s) on the chain pendant, e.g. "E"
    "pendant_shape": "letter",  # letter | tag (rectangular dog tag) | none
    "badge": "",                # ID badge on a lanyard, header text e.g. "PRESS" or "STAFF"
    "badge_color": "#2a64b0",
    "podium": False,            # podium in front of the character
    "podium_style": "rally",    # rally (white with bunting) | press (dark, cluster of news mics) | briefing (wood, two thin mics, plain emblem) | table (long metal table across the frame)
    "build": 1.0,               # body width: 1.0 normal, 1.25 burly, 0.85 slim
    "beard_size": 1.0,          # bigger/fuller beard, e.g. 1.35
    "beard_color": None,        # facial hair colour when it differs from the hair (None = hair_color)
    "hat_text": "",             # text printed on the front of the hat
    "hat_text_color": "#f2f2f2",
    "pompom": True,             # beanie pompom
    "podium_color": "#f2f2f2",
    "extras": [],               # freeform add-ons pinned to landmarks (tattoos, scars, patches...), see characters/README.md
    "rim_light": "auto",        # auto (colour picked from the backdrop) | none | a colour like "#8a6aff"
    "rim_strength": 0.6,        # 0..1
    "style": "shaded",          # shaded (soft cel shading, heavy outer line) | flat (the original look)
    "background": "studio",     # ranch | studio | city | office | space | jungle | rally | field | rooftop | checkpoint | ring | curtain | briefing | interrogation | classroom | hotel_room | riverbank | trading | promo | elevator | suburb | suburb_night | coin_store | desert_base | war_room | backstage | dawn_field | corner_store | kitchen | gym | bar | car_interior | bedroom | stage | night_street | park | night_office | hospital | plain | gradient | <path to image>
    "bg_color": "#1e1e23",
    "bg_color2": "#3a3f58",
}

OUTLINE = (35, 38, 40)
TEETH, TONGUE, MOUTH_IN, WHITE = (248, 248, 240), (215, 95, 110), (70, 22, 34), (255, 255, 255)
SS = 2  # supersampling


def rgb(v, default=(0, 0, 0)):
    if v is None:
        return default
    if isinstance(v, (list, tuple)):
        return tuple(int(x) for x in v[:3])
    # "#ffd6aa", "#222", "ffd6aa", or a CSS name like "navy" / "gold"
    v = str(v).strip()
    if not v.startswith("#") and len(v) in (3, 6) and all(c in "0123456789abcdefABCDEF" for c in v):
        v = "#" + v
    return ImageColor.getrgb(v)[:3]


def shade(c, f):
    return tuple(max(0, min(255, int(x * f))) for x in c)


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# face shapes: cheek width, jaw corner (x, y), chin (half-width, y), dome height; all x hw from
# the head centre (y measured down from the eye line)
FACES = {
    "round":  (1.00, 0.84, 0.60, 0.36, 0.97, 1.00),
    "oval":   (0.94, 0.70, 0.74, 0.28, 1.10, 1.04),
    "square": (1.00, 0.96, 0.76, 0.56, 0.99, 0.98),
    "long":   (0.90, 0.80, 0.94, 0.38, 1.22, 1.06),
    "wide":   (1.12, 1.02, 0.62, 0.50, 0.92, 0.96),
    "heart":  (1.04, 0.70, 0.62, 0.14, 1.06, 1.00),
    "jowly":  (1.04, 1.09, 0.76, 0.60, 1.01, 0.98),
    "peanut": (0.98, 0.80, 0.70, 0.40, 1.30, 1.00),   # two lobes with a pinched waist (drawn specially)
}


def _catmull(points, closed=True, steps=8):
    """Smooth closed curve through the given (x, y) points."""
    out, n = [], len(points)
    for i in range(n if closed else n - 1):
        p0, p1, p2, p3 = points[i - 1], points[i], points[(i + 1) % n], points[(i + 2) % n]
        for k in range(steps):
            t = k / steps
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * ((2 * p1[j]) + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2
                                    + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in (0, 1)))
    return out


MOOD_LIST = ("happy", "angry", "surprised", "sad", "smug", "scared", "confused", "disgusted", "sleepy", "laugh")

# ------------------------------------------------------------------ style helpers

def s_blush(ch) -> bool:
    return bool(ch.s.get("blush", True)) and ch.s.get("mask", "none") == "none" and ch.head != "robot"


def _shift(a, dx, dy):
    out = Image.new("L", a.size, 0)
    out.paste(a, (dx, dy))
    return out


def cel_shade(layer, px, mask=None, shadow_tint=(196, 186, 214), highlight=0.22, soft=0.35):
    """Soft cel shading, light from the top-left: a tinted shadow band along the
    bottom-right edges of the shape and a faint highlight along the top-left.
    px = band width in pixels; mask limits the effect to one shape (e.g. the head)."""
    a = mask if mask is not None else layer.getchannel("A")
    blur = ImageFilter.GaussianBlur(max(1, px * soft))
    sh = ImageChops.subtract(a, _shift(a, -px, -px)).filter(blur)
    sh = ImageChops.multiply(sh, a)
    hi = ImageChops.subtract(a, _shift(a, px // 2, px // 2)).filter(blur)
    hi = ImageChops.multiply(hi, a).point(lambda v: int(v * highlight))
    rgb_ = layer.convert("RGB")
    dark = ImageChops.multiply(rgb_, Image.new("RGB", layer.size, shadow_tint))
    light = ImageChops.screen(rgb_, Image.new("RGB", layer.size, (255, 246, 228)))
    out = Image.composite(dark, rgb_, sh)
    out = Image.composite(light, out, hi)
    out.putalpha(layer.getchannel("A"))
    return out


def outer_line(layer, px, color=(30, 32, 36)):
    """Heavier outline around the whole silhouette (thin lines stay inside). The line is a
    little thicker along the bottom edges, like hand inking."""
    a = layer.getchannel("A")
    size = max(3, px * 2 + 1) | 1
    grown = a.filter(ImageFilter.MaxFilter(size))
    grown = ImageChops.lighter(grown, _shift(grown, 0, max(1, px // 2 + 1)))
    base = Image.new("RGBA", layer.size, color + (0,))
    base.putalpha(grown)
    base.alpha_composite(layer)
    return base


def rim_light(layer, px, color, strength=0.6, mask=None):
    """Coloured edge light along the right and top edges (light from behind the character)."""
    a = mask if mask is not None else layer.getchannel("A")
    band = ImageChops.subtract(a, _shift(a, -px, px // 2)).filter(ImageFilter.GaussianBlur(max(1, px * 0.45)))
    band = ImageChops.multiply(band, a).point(lambda v: int(v * strength))
    rgb_ = layer.convert("RGB")
    lit = ImageChops.screen(rgb_, Image.new("RGB", layer.size, color))
    out = Image.composite(lit, rgb_, band)
    out.putalpha(layer.getchannel("A"))
    return out


def sheen(layer, strength=0.42):
    """Glossy highlight streak across the upper-left of a shape (hair, hats)."""
    bb = layer.getbbox()
    if not bb:
        return layer
    x0, y0, x1, y1 = bb
    w, h = x1 - x0, y1 - y0
    m = Image.new("L", layer.size, 0)
    ImageDraw.Draw(m).arc([x0 + w * 0.12, y0 + h * 0.08, x1 - w * 0.12, y1 + h * 0.9], 200, 265,
                          fill=255, width=max(2, int(min(w, h) * 0.1)))
    m = m.filter(ImageFilter.GaussianBlur(max(1, min(w, h) * 0.035)))
    m = ImageChops.multiply(m, layer.getchannel("A")).point(lambda v: int(v * strength))
    rgb_ = layer.convert("RGB")
    out = Image.composite(ImageChops.screen(rgb_, Image.new("RGB", layer.size, (255, 250, 240))), rgb_, m)
    out.putalpha(layer.getchannel("A"))
    return out


# ------------------------------------------------------------------ geometry

class Painter:
    """Maps a 1920x1080 design space (character centred at x=960, standing on
    y=1080) onto any canvas, anchored bottom-centre, supersampled."""

    def __init__(self, W, H):
        self.W, self.H = W * SS, H * SS
        self.k = min(H / 1080, W / 620) * SS  # tall canvases: fill the width (shoulders may crop, like phone video)

    def x(self, v):
        return self.W / 2 + (v - 960) * self.k

    def y(self, v):
        return self.H - (1080 - v) * self.k

    def p(self, x, y):
        return (self.x(x), self.y(y))

    def pts(self, *xy):
        return [self.p(xy[i], xy[i + 1]) for i in range(0, len(xy), 2)]

    def box(self, x0, y0, x1, y1):
        return [self.x(x0), self.y(y0), self.x(x1), self.y(y1)]

    def l(self, v):
        return max(1, int(round(v * self.k)))

    def new(self):
        return Image.new("RGBA", (int(self.W), int(self.H)), (0, 0, 0, 0))


HEADS = {
    #           head top, half-width, eye y, eye dx, eye rx, eye ry, mouth y, mouth half-w, neck top
    "round": dict(top=250, hw=190, eye_y=440, eye_dx=72, erx=40, ery=48, mouth_y=548, mouth_w=58, neck=600),
    "alien": dict(top=300, hw=190, eye_y=455, eye_dx=88, erx=72, ery=42, mouth_y=600, mouth_w=48, neck=640),
    "robot": dict(top=270, hw=180, eye_y=430, eye_dx=78, erx=52, ery=34, mouth_y=545, mouth_w=62, neck=610),
}


class Character:
    def __init__(self, spec: dict):
        s = {**DEFAULTS, **spec}
        self.s = s
        self.W, self.H = (int(v) for v in str(s["canvas"]).lower().split("x"))
        if self.W % 2 or self.H % 2:
            raise ValueError("canvas width and height must be even")
        self.P = Painter(self.W, self.H)
        self.head = s["head"] if s["head"] in HEADS else "round"
        self.g = dict(HEADS[self.head])
        es, ms = float(s.get("eye_size") or 1.0), float(s.get("mouth_size") or 1.0)
        self.g["erx"] *= es
        self.g["ery"] *= es
        self.g["mouth_w"] *= ms
        if s.get("eye_shape") == "narrow":
            self.g["ery"] *= 0.72
        elif s.get("eye_shape") == "wide":
            self.g["erx"] *= 1.08
            self.g["ery"] *= 1.12
        self.skin = rgb(s["skin"])
        self.lw = 5
        auto = lambda k, m: s[k] if s[k] != "auto" else m[self.head]
        self.ears = auto("ears", {"round": "human", "alien": "none", "robot": "none"})
        self.nose = auto("nose", {"round": "human", "alien": "slits", "robot": "none"})
        self.eye_style = auto("eyes", {"round": "round", "alien": "alien", "robot": "robot"})
        nb = s["neutral_brows"]
        self.neutral_brows = (self.eye_style in ("round", "dot", "robot")) if nb == "auto" else bool(nb)
        self.hair_c = rgb(s["hair_color"])
        self.beard_c = rgb(s["beard_color"]) if s.get("beard_color") else self.hair_c
        self.brow_c = rgb(s["brow_color"], shade(self.hair_c, 0.55) if s["hair"] != "none" else shade(self.skin, 0.55))
        if self.eye_style == "robot":
            self.brow_c = rgb(s["brow_color"], rgb(s["eye_color"]))
        self.lip = shade(self.skin, 0.62)
        self.face = FACES.get(s.get("face", "round"), FACES["round"]) if self.head == "round" else FACES["round"]
        self.lip_fill = rgb(s.get("lip_color"), shade(self.skin, 0.72))
        self.face_c = rgb(s["mask_accent"]) if s["mask"] == "luchador" else rgb(s["mask_color"]) if s["mask"] == "balaclava" else self.skin

    # ---- small helpers
    def L(self, v):
        return self.P.l(v)

    def stroke(self):
        return self.L(self.lw)

    def save(self, img, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        img.resize((self.W, self.H), Image.LANCZOS).save(path)

    # ------------------------------------------------------------- body layer
    def body(self):
        """Everything except the face parts, flattened (used for previews)."""
        self.chain_layer = None
        back, torso, head = self.body_parts()
        out = self.P.new()
        for layer in (back, torso, self.chain_layer, head):
            if layer is not None:
                out.alpha_composite(layer)
        return out

    # Arm poses in design coords: x relative to centre (+ = our right), y absolute.
    # (elbow, hand, hand_style, hand_scale). Rest = arm hanging down out of frame.
    ARM_POSES = {
        "point":   {"R": ((380, 1010), (250, 760), "point", 1.0)},
        "point_l": {"L": ((380, 1010), (250, 760), "point", 1.0)},
        "fist":    {"R": ((390, 1000), (330, 715), "fist", 1.0)},
        "open":    {"R": ((410, 1020), (440, 860), "open", 1.0), "L": ((410, 1020), (440, 860), "open", 1.0)},
        "shrug":   {"R": ((440, 960), (380, 820), "open", 0.95), "L": ((440, 960), (380, 820), "open", 0.95)},
        "wave":    {"R": ((430, 900), (450, 600), "open", 1.05)},
        "punch":   {"R": ((260, 930), (110, 800), "fist", 1.55)},
        "cross":   {"R": ((330, 990), (-170, 900), "fist", 0.9), "L": ((330, 1010), (-170, 935), "fist", 0.9)},
        "hold":    {"R": ((380, 1010), (210, 790), "fist", 1.0)},   # resting grip on a prop
        # ---- pose pack 2
        "thumbs_up":   {"R": ((400, 1000), (330, 760), "thumb", 1.0)},
        "finger_wag":  {"R": ((390, 960), (300, 650), "point", 1.0)},
        "facepalm":    {"R": ((260, 900), (40, 470), "open", 1.0)},
        "phone_ear":   {"R": ((430, 900), (215, 455), "fist", 1.0)},
        "steeple":     {"R": ((340, 1030), (45, 860), "open", 0.9), "L": ((340, 1030), (45, 860), "open", 0.9)},
        "hips":        {"R": ((480, 930), (330, 990), "fist", 0.95), "L": ((480, 930), (330, 990), "fist", 0.95)},
        "salute":      {"R": ((430, 790), (150, 400), "open", 1.0)},
        "clap":        {"R": ((360, 1010), (40, 830), "open", 1.0), "L": ((360, 1010), (40, 830), "open", 1.0)},
        "count":       {"R": ((420, 990), (380, 720), "open", 1.0), "L": ((380, 1000), (200, 800), "point", 0.95)},
        "head_scratch": {"R": ((440, 760), (170, 300), "fist", 1.0)},
        "celebrate":   {"R": ((440, 790), (390, 520), "fist", 1.05), "L": ((440, 790), (390, 520), "fist", 1.05)},
        "chin":        {"R": ((330, 1000), (55, 650), "fist", 1.0)},
        "hands_up":    {"R": ((440, 820), (440, 590), "open", 1.0), "L": ((440, 820), (440, 590), "open", 1.0)},
        "rest":        {},   # both arms hanging at the sides (shown whenever no gesture is playing)
    }
    # poses whose hand goes over the face: drawn in front of the head instead of behind it
    FRONT_POSES = ("facepalm", "salute", "chin", "head_scratch")
    HAND_PROPS = ("mic", "cup", "bag", "phone", "handset")
    ARM_REST = ((300, 1000), (292, 1195))   # hanging at the sides; x scales with build
    ARM_STEPS = {"s1": 0.3, "s2": 0.62, "s3": 0.9, "s4": 1.07}   # rise in-betweens (s4 = overshoot)

    def arm_pose(self, pose, frac=1.0):
        """One arm pose image (frac < 1: part-way up from rest, > 1: overshoot)."""
        P, s = self.P, self.s
        img = P.new()
        d = ImageDraw.Draw(img)
        bw = float(s["build"])
        bare = s["outfit"] in ("shirtless", "singlet") or (s["outfit"] == "robe" and not s.get("robe_inner"))
        sleeve = self.skin if bare else rgb(s["outfit_color"])
        if s["outfit"] == "dress_shirt":
            sleeve = rgb(s["shirt_color"])
        if s.get("jacket") == "open":
            sleeve = rgb(s.get("jacket_color"), (42, 42, 48))
        if s.get("sleeve_color"):
            sleeve = rgb(s["sleeve_color"])
        hand_k = min(1.35, 0.85 + 0.35 * bw)
        thick = 96 * min(1.25, bw)
        (rel, rhd) = self.ARM_REST
        sides = ("L", "R")
        for side in sides:  # L first so a crossing R arm lies on top
            if side in self.ARM_POSES[pose]:
                elbow, hand, style, hscale = self.ARM_POSES[pose][side]
                f_ = frac
            else:  # this arm isn't part of the gesture: it hangs at the side
                elbow, hand, style, hscale, f_ = rel, rhd, "fist", 1.0, 0.0
            sg = 1 if side == "R" else -1
            lerp = lambda a, b: a + (b - a) * f_
            el = (960 + sg * lerp(rel[0] * bw, elbow[0] * bw), lerp(rel[1], elbow[1]))
            hd = (960 + sg * lerp(rhd[0] * bw, hand[0]), lerp(rhd[1], hand[1]))
            sh = (960 + sg * 300 * bw, 800)
            if f_ < 0.8:
                style = "fist"
            hs = hand_k * (1 + (hscale - 1) * min(1.0, f_))
            pts = P.pts(sh[0], sh[1], el[0], el[1], hd[0], hd[1])
            for width_, col in ((thick + 12, OUTLINE), (thick, sleeve)):
                d.line(pts, fill=col, width=P.l(width_), joint="curve")
                r = P.l(width_) / 2
                for q in (pts if col == OUTLINE else pts[:2]):
                    d.ellipse([q[0] - r, q[1] - r, q[0] + r, q[1] + r], fill=col)
            hx, hy = hd
            R = 60 * hs
            if style == "thumb":   # fist with the thumb up
                d.rounded_rectangle(P.box(hx - 0.55 * R, hy - 1.75 * R, hx - 0.05 * R, hy - 0.4 * R), radius=P.l(18 * hs),
                                    fill=self.skin, outline=OUTLINE, width=self.stroke())
            if style == "point":   # fist with the index finger up
                d.rounded_rectangle(P.box(hx - 16 * hs, hy - 2.1 * R, hx + 16 * hs, hy - 0.5 * R), radius=P.l(16 * hs),
                                    fill=self.skin, outline=OUTLINE, width=self.stroke())
            if style == "open":    # open palm with spread fingers and a thumb
                up = -90 if hy < 900 or pose == "wave" else -80
                for k_ in range(4):
                    a = math.radians(up + (k_ - 1.5) * 20 * sg)
                    fx, fy = hx + math.cos(a) * 1.75 * R, hy + math.sin(a) * 1.75 * R
                    d.line(P.pts(hx, hy, fx, fy), fill=OUTLINE, width=P.l(32 * hs))
                    d.line(P.pts(hx, hy, fx, fy), fill=self.skin, width=P.l(21 * hs))
                d.line(P.pts(hx, hy, hx - sg * 1.5 * R, hy - 0.25 * R), fill=OUTLINE, width=P.l(32 * hs))
                d.line(P.pts(hx, hy, hx - sg * 1.5 * R, hy - 0.25 * R), fill=self.skin, width=P.l(21 * hs))
            if side == "R" and s["prop"] in self.HAND_PROPS and f_ >= 0.6:
                self._prop(d, hx, hy, R, sg, behind=True)
            d.ellipse(P.box(hx - R, hy - R, hx + R, hy + R), fill=self.skin, outline=OUTLINE, width=self.stroke())
            if side == "R" and s["prop"] in self.HAND_PROPS and f_ >= 0.6:
                self._prop(d, hx, hy, R, sg, behind=False)
            if style in ("fist", "point", "thumb"):  # knuckle lines
                for k_ in range(3):
                    d.arc(P.box(hx - 0.6 * R + k_ * 0.38 * R, hy - 0.5 * R, hx - 0.18 * R + k_ * 0.38 * R, hy - 0.05 * R),
                          180, 360, fill=shade(self.skin, 0.6), width=P.l(3))
        if s["style"] != "flat":  # shade only the area around the arms (much faster than the whole canvas)
            box = img.getbbox()
            if box:
                pad = self.L(60)
                box = (max(0, box[0] - pad), max(0, box[1] - pad), min(img.width, box[2] + pad), min(img.height, box[3] + pad))
                part = cel_shade(img.crop(box), self.L(18))
                if self.rim():  # same edge light as the torso
                    part = rim_light(part, self.L(22), *self.rim())
                img = P.new()
                img.paste(part, box[:2])
        return img

    def _prop(self, d, hx, hy, R, sg, behind):
        """Hand props. behind=True: the parts the hand wraps around; False: parts in front."""
        P, s = self.P, self.s
        kind = s["prop"]
        sw = self.stroke()
        if kind == "mic":
            tip = (hx - sg * 0.45 * R, hy - 2.1 * R)
            if behind:
                d.line(P.pts(hx, hy + 0.6 * R, tip[0], tip[1]), fill=OUTLINE, width=P.l(0.55 * R))
                d.line(P.pts(hx, hy + 0.6 * R, tip[0], tip[1]), fill=(52, 54, 60), width=P.l(0.4 * R))
            else:
                mc = rgb(s["prop_color"], (60, 62, 68))
                d.ellipse(P.box(tip[0] - 0.62 * R, tip[1] - 0.62 * R, tip[0] + 0.62 * R, tip[1] + 0.62 * R), fill=mc, outline=OUTLINE, width=sw)
                for k in (-0.3, 0, 0.3):
                    d.line(P.pts(tip[0] - 0.5 * R, tip[1] + k * R, tip[0] + 0.5 * R, tip[1] + k * R), fill=shade(mc, 1.6), width=P.l(3))
                d.ellipse(P.box(tip[0] - 0.3 * R, tip[1] - 0.45 * R, tip[0] - 0.05 * R, tip[1] - 0.2 * R), fill=(200, 200, 205))
        elif kind == "cup" and behind:
            cc = rgb(s["prop_color"], (246, 242, 232))
            d.polygon(P.pts(hx - 0.75 * R, hy - 1.9 * R, hx + 0.75 * R, hy - 1.9 * R, hx + 0.58 * R, hy + 0.5 * R, hx - 0.58 * R, hy + 0.5 * R),
                      fill=cc, outline=OUTLINE, width=sw)
            d.rectangle(P.box(hx - 0.72 * R, hy - 1.15 * R, hx + 0.72 * R, hy - 0.55 * R), fill=(150, 104, 66))
            d.rounded_rectangle(P.box(hx - 0.85 * R, hy - 2.15 * R, hx + 0.85 * R, hy - 1.85 * R), radius=P.l(8), fill=(40, 40, 42))
        elif kind == "bag" and behind:
            bc = rgb(s["prop_color"], (90, 50, 130))
            d.line(P.pts(hx, hy, hx, hy + 0.9 * R), fill=(210, 180, 90), width=P.l(6))
            d.ellipse(P.box(hx - 1.0 * R, hy + 0.6 * R, hx + 1.0 * R, hy + 2.5 * R), fill=bc, outline=OUTLINE, width=sw)
            d.polygon(P.pts(hx - 0.45 * R, hy + 0.75 * R, hx + 0.45 * R, hy + 0.75 * R, hx + 0.2 * R, hy + 0.35 * R, hx - 0.2 * R, hy + 0.35 * R),
                      fill=bc, outline=OUTLINE, width=sw)
            d.text(P.p(hx, hy + 1.6 * R), "$", fill=(230, 200, 90), anchor="mm",
                   font=__import__("pipeline.captions", fromlist=["load_font"]).load_font(P.l(0.9 * R)))
        elif kind == "handset" and behind:
            hc = rgb(s["prop_color"], (236, 226, 200))
            # curved receiver: earpiece up toward the head, mouthpiece below the hand
            top_, bot = (hx - sg * 0.55 * R, hy - 2.3 * R), (hx + sg * 0.15 * R, hy + 1.1 * R)
            d.line(P.pts(top_[0], top_[1], hx - sg * 0.1 * R, hy - 0.6 * R, bot[0], bot[1]), fill=OUTLINE, width=P.l(0.7 * R), joint="curve")
            d.line(P.pts(top_[0], top_[1], hx - sg * 0.1 * R, hy - 0.6 * R, bot[0], bot[1]), fill=hc, width=P.l(0.52 * R), joint="curve")
            for (cx_, cy_) in (top_, bot):
                d.ellipse(P.box(cx_ - 0.55 * R, cy_ - 0.42 * R, cx_ + 0.55 * R, cy_ + 0.42 * R), fill=hc, outline=OUTLINE, width=sw)
            for k in range(4):  # coiled cord hanging down
                d.arc(P.box(bot[0] - 0.3 * R, bot[1] + 0.3 * R + k * 0.35 * R, bot[0] + 0.3 * R, bot[1] + 0.65 * R + k * 0.35 * R), 0, 300, fill=shade(hc, 0.75), width=P.l(4))
        elif kind == "phone" and behind:
            d.rounded_rectangle(P.box(hx - 0.5 * R, hy - 2.0 * R, hx + 0.5 * R, hy + 0.1 * R), radius=P.l(10), fill=(28, 28, 32), outline=OUTLINE, width=sw)
            d.rectangle(P.box(hx - 0.38 * R, hy - 1.85 * R, hx + 0.38 * R, hy - 0.2 * R), fill=(110, 170, 230))

    def head_pivot(self):
        """Neck point the head turns around, in final canvas pixels."""
        P, g = self.P, self.g
        return (P.x(960) / SS, P.y(g["neck"] + 18) / SS)

    def chain_pivot(self):
        """Where the chain hangs from (back of the neck), in canvas pixels."""
        return (self.P.x(960) / SS, self.P.y(700) / SS)

    def body_parts(self):
        """(hair_behind or None, torso, head): separate layers so the head can move on its own."""
        P, s, g = self.P, self.s, self.g
        sw = self.stroke()
        shaded = s["style"] != "flat"
        band = self.L(26)

        back = None
        if s["hair"] == "long" and self.head == "round":
            back = P.new()
            d = ImageDraw.Draw(back)
            if s["wavy"]:
                hw_ = g["hw"]
                pts_ = [960 - hw_ * 0.9, g["top"] + 60]
                for i in range(13):  # wavy left edge down to the chest
                    y = g["top"] + 80 + i * 45
                    pts_ += [960 - hw_ * (1.18 + 0.1 * math.sin(i * 1.4)) - i * 4, y]
                pts_ += [960 - hw_ * 1.0, 860, 960 - hw_ * 0.55, 800]
                pts_ += [960 + hw_ * 0.55, 800, 960 + hw_ * 1.0, 860]
                for i in range(12, -1, -1):
                    y = g["top"] + 80 + i * 45
                    pts_ += [960 + hw_ * (1.18 + 0.1 * math.sin(i * 1.4 + 1)) + i * 4, y]
                pts_ += [960 + hw_ * 0.9, g["top"] + 60]
                d.polygon(P.pts(*pts_), fill=self.hair_c, outline=OUTLINE, width=sw)
            else:
                d.rounded_rectangle(P.box(960 - g["hw"] * 1.12, g["top"] + 40, 960 + g["hw"] * 1.12, 740),
                                    radius=P.l(120), fill=self.hair_c, outline=OUTLINE, width=sw)
            if shaded:
                back = outer_line(cel_shade(back, self.L(18)), self.L(4))
        elif s["hair"] in ("locs", "braids", "ponytail") and self.head == "round":
            back = P.new()
            d = ImageDraw.Draw(back)
            hw_, top_ = g["hw"], g["top"]
            if s["hair"] == "ponytail":  # gathered at the back, hanging over one shoulder
                d.ellipse(P.box(960 + hw_ * 0.55, top_ + 40, 960 + hw_ * 1.25, top_ + 140), fill=self.hair_c, outline=OUTLINE, width=sw)
                pts_ = [960 + hw_ * 1.0, top_ + 110]
                for i in range(9):
                    y = top_ + 140 + i * 50
                    pts_ += [960 + hw_ * (1.2 + 0.08 * math.sin(i)), y]
                pts_ += [960 + hw_ * 1.02, top_ + 590]
                for i in range(8, -1, -1):
                    y = top_ + 140 + i * 50
                    pts_ += [960 + hw_ * (0.95 + 0.06 * math.sin(i + 1)), y]
                d.polygon(P.pts(*pts_), fill=self.hair_c, outline=OUTLINE, width=sw)
            else:
                n_ = 16 if s["hair"] == "locs" else 2
                for k in range(n_):
                    t = k / max(1, n_ - 1)
                    x0 = 960 - hw_ * 1.05 + t * hw_ * 2.1
                    length = 470 + 60 * math.sin(k * 2.3) if s["hair"] == "locs" else 520
                    self._strand(d, x0, top_ + 120, x0 + (x0 - 960) * 0.18, top_ + 120 + length,
                                 30 if s["hair"] == "locs" else 44, braided=s["hair"] == "braids")
            if shaded:
                back = cel_shade(back, self.L(18))
                if self.rim():
                    back = rim_light(back, self.L(25), *self.rim())
                back = outer_line(back, self.L(4))

        torso = P.new()
        self._outfit(ImageDraw.Draw(torso), torso)
        if s.get("jacket") == "open":
            torso = self._jacket(torso)
        bw = float(s["build"])
        if abs(bw - 1) > 0.01:  # widen/narrow the torso about the centre line
            st = torso.resize((int(torso.width * bw), torso.height), Image.LANCZOS)
            torso = P.new()
            torso.paste(st, (int(P.x(960) * (1 - bw)), 0), st)
        if s["outfit_pattern"] != "none":
            torso = self._pattern(torso, rgb(s["outfit_color"]), s["outfit_pattern"])
        if s["prop"] == "belt":  # title belt slung over the left shoulder
            db = ImageDraw.Draw(torso)
            db.line(P.pts(960 - 230 * bw, 715, 960 + 120 * bw, 1100), fill=OUTLINE, width=P.l(92))
            db.line(P.pts(960 - 230 * bw, 715, 960 + 120 * bw, 1100), fill=(26, 26, 28), width=P.l(80))
            cx_, cy_ = 960 - 70 * bw, 900
            gold, red = rgb(s["prop_color"], (214, 176, 70)), (190, 40, 50)
            db.ellipse(P.box(cx_ - 115, cy_ - 95, cx_ + 115, cy_ + 95), fill=gold, outline=OUTLINE, width=sw)
            db.ellipse(P.box(cx_ - 70, cy_ - 55, cx_ + 70, cy_ + 55), fill=red, outline=shade(gold, 0.6), width=P.l(6))
            db.regular_polygon((P.x(cx_), P.y(cy_), P.l(36)), 5, fill=gold)
            for side_ in (-1, 1):
                db.ellipse(P.box(cx_ + side_ * 150 - 38, cy_ + side_ * 110 - 38, cx_ + side_ * 150 + 38, cy_ + side_ * 110 + 38),
                           fill=gold, outline=OUTLINE, width=max(1, sw // 2))
        self._extras(torso, "torso")
        chain = getattr(self, "chain_layer", None)
        if chain is not None and chain.getbbox():
            # faint shadow the chain casts on the shirt (stays put; the chain only swings a little)
            sh = Image.new("RGBA", chain.size, (20, 16, 24, 0))
            sh.putalpha(chain.getchannel("A").point(lambda v: v * 90 // 255).filter(ImageFilter.GaussianBlur(self.L(5))))
            sh = ImageChops.offset(sh, 0, self.L(7))
            sh.putalpha(ImageChops.multiply(sh.getchannel("A"), torso.getchannel("A")))
            torso.alpha_composite(sh)
            if shaded:
                self.chain_layer = cel_shade(chain, band)
        if shaded:
            torso = self._contact_shadow(torso)
            torso = cel_shade(torso, band)
            if self.rim():
                torso = rim_light(torso, self.L(29), *self.rim())
            torso = outer_line(torso, self.L(4))

        head = P.new()
        d = ImageDraw.Draw(head)
        self._ears(d, back=True)
        self._head(d)
        if shaded:  # shade just the head shape
            head = cel_shade(head, band, mask=self.head_mask())
            d = ImageDraw.Draw(head)
        self._ears(d, back=False)
        self._face_details(d)
        self._cheeks(head, soft=shaded)
        if s["mask"] in ("luchador", "balaclava"):
            self._mask(d)
        if s["facial_hair"] in self.JAW_HAIR:
            head = self._facial_hair(head)
            d = ImageDraw.Draw(head)
        if s["sidelocks"]:
            self._sidelocks(d)
        self._extras(head, "head")   # tattoos/scars sit on top of skin and beard, under hair and hat
        for draw_fn in (self._hair, self._hat):  # each on its own layer so it gets its own shading
            part = P.new()
            draw_fn(ImageDraw.Draw(part))
            if draw_fn == self._hat and s["hat_pattern"] == "zebra" and part.getbbox():
                part = self._pattern(part, rgb(s["hat_color"]), "zebra")
            if part.getbbox():
                if shaded:
                    part = cel_shade(part, self.L(18))
                    if draw_fn == self._hat or s["hair"] not in ("buzz", "none", "locs", "braids", "afro", "curly"):
                        part = sheen(part, 0.38 if draw_fn == self._hat else 0.45)
                head.alpha_composite(part)
        self._extras(head, "head", layer="top")
        if shaded:
            if self.rim():
                head = rim_light(head, self.L(25), *self.rim())
            head = outer_line(head, self.L(4))
        return back, torso, head

    def _pattern(self, layer, base_col, kind):
        """Paint a pattern onto the pixels of `layer` that are (close to) base_col."""
        import numpy as np
        arr = np.asarray(layer.convert("RGBA")).astype(np.int16)
        near = (np.abs(arr[..., :3] - np.array(base_col)).sum(-1) < 40) & (arr[..., 3] > 0)
        mask = Image.fromarray((near * 255).astype(np.uint8), "L")
        pat = self.P.new()
        dp = ImageDraw.Draw(pat)
        P = self.P
        rng = random.Random(9)
        if kind == "zebra":
            for i in range(-12, 13):
                x0 = 960 + i * 30
                pts_ = []
                for j in range(12):
                    y = 100 + j * 50
                    pts_ += [x0 + 14 * math.sin(j * 1.3 + i), y]
                dp.line(P.pts(*pts_), fill=(20, 20, 22), width=P.l(10), joint="curve")
        elif kind == "rainbow":
            cols = [rgb(c, (200, 200, 200)) for c in self.s.get("pattern_colors") or []] or \
                [(220, 50, 50), (245, 140, 40), (245, 210, 50), (70, 170, 80), (50, 110, 210), (130, 70, 180)]
            for i in range(-30, 40):
                x0 = 600 + i * 40
                dp.polygon(P.pts(x0, 650, x0 + 40, 650, x0 + 40 - 260, 1100, x0 - 260, 1100), fill=cols[i % len(cols)])
            rng2 = random.Random(5)
            for _ in range(500):  # sequin sparkle
                x, y = rng2.uniform(600, 1320), rng2.uniform(690, 1100)
                dp.ellipse(P.box(x - 3, y - 3, x + 3, y + 3), fill=(255, 255, 255, 140))
        elif kind == "plaid":
            dark, light = shade(base_col, 0.6), mix(base_col, WHITE, 0.35)
            for i in range(-20, 21):
                x0 = 960 + i * 60
                dp.rectangle(P.box(x0, 0, x0 + 22, 1100), fill=dark + (150,))
                dp.line(P.pts(x0 + 36, 0, x0 + 36, 1100), fill=light + (170,), width=P.l(3))
            for j in range(0, 20):
                y0 = 600 + j * 60
                dp.rectangle(P.box(0, y0, 1920, y0 + 22), fill=dark + (150,))
                dp.line(P.pts(0, y0 + 36, 1920, y0 + 36), fill=light + (170,), width=P.l(3))
        elif kind in ("argyle", "stripes", "pinstripe", "polka"):
            pc = [rgb(c, (200, 200, 200)) for c in self.s.get("pattern_colors") or []]
            c1 = pc[0] if pc else mix(base_col, (232, 190, 70), 0.75)          # main accent
            c2 = pc[1] if len(pc) > 1 else shade(base_col, 0.62)               # second accent / lines
            if kind == "argyle":
                dw, dh = 120, 150
                for row in range(-1, 9):
                    for col in range(-1, 18):
                        x0, y0 = col * dw + (dw / 2 if row % 2 else 0), 600 + row * dh
                        if (row + col) % 2 == 0:
                            dp.polygon(P.pts(x0, y0 - dh / 2, x0 + dw / 2, y0, x0, y0 + dh / 2, x0 - dw / 2, y0), fill=c1)
                for k in range(-20, 30):  # thin diagonal overcheck lines
                    x0 = k * dw
                    dp.line(P.pts(x0, 600 - dh / 2, x0 + 6 * dw, 600 - dh / 2 + 6 * dh * 2), fill=c2, width=P.l(3))
                    dp.line(P.pts(x0, 600 - dh / 2, x0 - 6 * dw, 600 - dh / 2 + 6 * dh * 2), fill=c2, width=P.l(3))
            elif kind == "stripes":
                for j in range(0, 14):
                    y0 = 690 + j * 64
                    dp.rectangle(P.box(0, y0, 1920, y0 + 28), fill=c1)
            elif kind == "pinstripe":
                for i in range(-40, 41):
                    x0 = 960 + i * 34
                    dp.line(P.pts(x0, 0, x0, 1300), fill=c2 if not pc else c1, width=P.l(3))
            else:  # polka
                for row in range(0, 12):
                    for col in range(0, 30):
                        x0, y0 = col * 70 + (35 if row % 2 else 0), 680 + row * 60
                        dp.ellipse(P.box(x0 - 15, y0 - 15, x0 + 15, y0 + 15), fill=c1)
        elif kind == "confetti":   # loud party jacket: dense multicolour dots of mixed sizes
            cols = [rgb(c, (200, 200, 200)) for c in self.s.get("pattern_colors") or []] or \
                [(232, 62, 70), (250, 196, 40), (60, 160, 230), (70, 190, 110), (240, 120, 40), (150, 90, 200), (250, 250, 250)]
            rng = random.Random(7)
            for _ in range(1500):
                x0, y0 = rng.uniform(0, 1920), rng.uniform(600, 1300)
                r_ = rng.choice((9, 12, 15, 19))
                dp.ellipse(P.box(x0 - r_, y0 - r_, x0 + r_, y0 + r_), fill=rng.choice(cols))
        elif kind == "tiedye":
            cols = [rgb(c, (200, 200, 200)) for c in self.s.get("pattern_colors") or []] or \
                [(240, 200, 40), (230, 60, 50), (250, 140, 40), (250, 230, 120), (220, 40, 90)]
            cx_, cy_ = 960, 900
            for r in range(700, 0, -26):  # concentric swirled rings
                pts_ = []
                for a in range(0, 361, 6):
                    t = math.radians(a)
                    rr = r + 22 * math.sin(t * 5 + r / 60)
                    pts_ += [cx_ + math.cos(t) * rr, cy_ + math.sin(t) * rr * 0.8]
                dp.polygon(P.pts(*pts_), fill=cols[(r // 26) % len(cols)])
        pat.putalpha(ImageChops.multiply(pat.getchannel("A"), mask))
        out = layer.copy()
        out.alpha_composite(pat)
        return out

    def _cheeks(self, img, soft=True):
        P, g, s = self.P, self.g, self.s
        if not s["cheeks"]:
            return
        cc = rgb(s["cheek_color"], (255, 170, 160) if self.head == "round" else shade(self.skin, 0.86))
        layer = P.new()
        dc = ImageDraw.Draw(layer)
        cy = g["eye_y"] + (80 if self.head != "alien" else 85)
        for side in (-1, 1):
            cx = 960 + side * (g["eye_dx"] + (40 if self.head != "alien" else 35))
            dc.ellipse(P.box(cx - 30, cy - 18, cx + 30, cy + 18), fill=cc + (200 if soft else 255,))
        if soft:  # blur only the edge (alpha); blurring RGBA directly muddies the colour
            a = layer.getchannel("A").filter(ImageFilter.GaussianBlur(self.L(9)))
            layer = Image.new("RGBA", layer.size, cc + (0,))
            layer.putalpha(a)
        img.alpha_composite(layer)

    def _outfit(self, d, img):
        P, s, g = self.P, self.s, self.g
        sw = self.stroke()
        oc, sc = rgb(s["outfit_color"]), rgb(s["shirt_color"])
        neck_c = shade(self.skin, 0.88)
        nk = 0.85 + 0.3 * min(1.5, float(s["build"]))          # neck follows the build
        top_w, bot_w = 44 * nk, 74 * nk

        def draw_neck():
            d.polygon(P.pts(960 - top_w, g["neck"] - 20, 960 + top_w, g["neck"] - 20, 960 + bot_w, 722, 960 - bot_w, 722),
                      fill=neck_c, outline=OUTLINE, width=sw)
            for side in (-1, 1):  # neck muscle line
                d.line(P.pts(960 + side * top_w * 0.55, g["neck"] + 15, 960 + side * bot_w * 0.35, 712), fill=shade(neck_c, 0.85), width=P.l(4))

        if s["outfit"] == "hoodie":
            # the hood bunches up BEHIND the neck: a soft roll around the back and both sides,
            # so draw it first and the neck over it
            hood = shade(oc, 0.78)
            d.chord(P.box(960 - bot_w - 120, 600, 960 + bot_w + 120, 800), 180, 360, fill=hood, outline=OUTLINE, width=sw)
            d.arc(P.box(960 - bot_w - 80, 625, 960 + bot_w + 80, 790), 200, 340, fill=shade(oc, 0.62), width=P.l(6))
        draw_neck()
        if s["outfit"] == "suit":
            d.polygon(P.pts(630, 1090, 660, 800, 840, 700, 1080, 700, 1260, 800, 1290, 1090), fill=oc, outline=OUTLINE, width=sw)
            d.polygon(P.pts(865, 700, 960, 900, 1055, 700), fill=sc, outline=OUTLINE)
            dark = shade(oc, 0.72)
            d.polygon(P.pts(840, 700, 940, 930, 810, 820), fill=dark, outline=OUTLINE, width=max(1, sw // 2))
            d.polygon(P.pts(1080, 700, 980, 930, 1110, 820), fill=dark, outline=OUTLINE, width=max(1, sw // 2))
            d.polygon(P.pts(900, 700, 960, 735, 925, 760), fill=sc, outline=OUTLINE, width=max(1, sw // 2))
            d.polygon(P.pts(1020, 700, 960, 735, 995, 760), fill=sc, outline=OUTLINE, width=max(1, sw // 2))
            if s.get("vest"):  # waistcoat filling the lower V, with a small shirt V above it
                vc = rgb(s["vest"])
                d.polygon(P.pts(892, 765, 1028, 765, 960, 902), fill=vc, outline=OUTLINE, width=max(1, sw // 2))
                d.polygon(P.pts(922, 765, 998, 765, 960, 830), fill=sc, outline=OUTLINE, width=max(1, sw // 2))
                for yy in (845, 875):
                    d.ellipse(P.box(953, yy - 6, 967, yy + 6), fill=shade(vc, 0.6))
            if s["tie"]:
                tc = rgb(s["tie_color"])
                d.polygon(P.pts(942, 735, 978, 735, 990, 900, 960, 940, 930, 900), fill=tc, outline=OUTLINE)
                if s.get("tie_stripes", True):
                    for yy in range(755, 920, 30):
                        d.line(P.pts(935, yy + 10, 985, yy - 6), fill=mix(tc, WHITE, 0.85), width=P.l(4))
                d.polygon(P.pts(944, 722, 976, 722, 978, 745, 942, 745), fill=tc, outline=OUTLINE)
        elif s["outfit"] == "hoodie":
            d.rounded_rectangle(P.box(620, 705, 1300, 1300), radius=P.l(170), fill=oc, outline=OUTLINE, width=sw)
            # V-ish neckline: the neck goes INTO the hoodie, edged by the ribbed collar
            d.chord(P.box(960 - bot_w - 6, 650, 960 + bot_w + 6, 770), 0, 180, fill=neck_c, outline=OUTLINE, width=sw)
            d.arc(P.box(960 - bot_w - 16, 640, 960 + bot_w + 16, 782), 0, 180, fill=shade(oc, 0.8), width=P.l(10))
            for xx in (935, 985):
                d.line(P.pts(xx, 740, xx, 860), fill=sc, width=P.l(7))
                d.ellipse(P.box(xx - 7, 855, xx + 7, 869), fill=sc)
            d.rounded_rectangle(P.box(820, 960, 1100, 1100), radius=P.l(30), outline=shade(oc, 0.7), width=sw)
        elif s["outfit"] == "army":
            torso = P.pts(630, 1090, 660, 800, 845, 700, 1075, 700, 1260, 800, 1290, 1090)
            d.polygon(torso, fill=oc, outline=OUTLINE, width=sw)
            if s["camo"]:
                layer = P.new()
                dl = ImageDraw.Draw(layer)
                rng = random.Random(11)
                cols = [shade(oc, 0.7), shade(oc, 1.22), mix(oc, (95, 72, 45), 0.55)]
                for _ in range(80):
                    x, y = rng.uniform(620, 1300), rng.uniform(690, 1095)
                    rx, ry = rng.uniform(22, 58), rng.uniform(14, 34)
                    dl.ellipse(P.box(x - rx, y - ry, x + rx, y + ry), fill=rng.choice(cols))
                mask = P.new()
                ImageDraw.Draw(mask).polygon(torso, fill=(255, 255, 255, 255))
                layer.putalpha(Image.composite(layer.getchannel("A"), Image.new("L", layer.size, 0), mask.getchannel("A")))
                img.alpha_composite(layer)
                d.polygon(torso, outline=OUTLINE, width=sw)
            dark = shade(oc, 0.8)
            d.polygon(P.pts(895, 700, 960, 805, 1025, 700), fill=neck_c, outline=OUTLINE, width=max(1, sw // 2))
            d.polygon(P.pts(845, 700, 905, 700, 955, 805, 875, 790), fill=dark, outline=OUTLINE, width=max(1, sw // 2))
            d.polygon(P.pts(1075, 700, 1015, 700, 965, 805, 1045, 790), fill=dark, outline=OUTLINE, width=max(1, sw // 2))
            d.line(P.pts(960, 805, 960, 1090), fill=OUTLINE, width=P.l(3))
            for yy in (860, 950, 1040):
                d.ellipse(P.box(951, yy - 9, 969, yy + 9), fill=shade(oc, 0.6), outline=OUTLINE, width=max(1, sw // 3))
            for px in (825, 1095):
                d.rectangle(P.box(px - 62, 870, px + 62, 990), outline=shade(oc, 0.5), width=P.l(4))
                d.polygon(P.pts(px - 66, 862, px + 66, 862, px + 66, 902, px, 914, px - 66, 902), fill=dark, outline=OUTLINE, width=max(1, sw // 2))
        elif s["outfit"] == "polo":
            d.rounded_rectangle(P.box(620, 705, 1300, 1300), radius=P.l(170), fill=oc, outline=OUTLINE, width=sw)
            fold = shade(oc, 0.85)
            for side in (-1, 1):
                d.line(P.pts(960 + side * 215, 735, 960 + side * 240, 860, 960 + side * 232, 990), fill=fold, width=P.l(5), joint="curve")
            d.polygon(P.pts(925, 705, 960, 790, 995, 705), fill=neck_c)
            d.rectangle(P.box(946, 760, 974, 880), fill=shade(oc, 0.93), outline=fold, width=P.l(2))  # placket
            for yy in (790, 830, 865):
                d.ellipse(P.box(954, yy - 6, 966, yy + 6), fill=mix(oc, WHITE, 0.6))
            d.polygon(P.pts(880, 695, 935, 700, 950, 765, 900, 755), fill=oc, outline=OUTLINE, width=max(1, sw // 2))
            d.polygon(P.pts(1040, 695, 985, 700, 970, 765, 1020, 755), fill=oc, outline=OUTLINE, width=max(1, sw // 2))
        elif s["outfit"] == "dress_shirt":
            d.rounded_rectangle(P.box(620, 705, 1300, 1300), radius=P.l(170), fill=sc, outline=OUTLINE, width=sw)
            fold = shade(sc, 0.86)
            for side in (-1, 1):
                d.line(P.pts(960 + side * 215, 735, 960 + side * 240, 860, 960 + side * 232, 990), fill=fold, width=P.l(5), joint="curve")
            d.polygon(P.pts(915, 700, 960, 790, 1005, 700), fill=neck_c, outline=OUTLINE, width=max(1, sw // 2))  # open collar
            d.polygon(P.pts(885, 695, 930, 700, 950, 775, 905, 760), fill=sc, outline=OUTLINE, width=max(1, sw // 2))
            d.polygon(P.pts(1035, 695, 990, 700, 970, 775, 1015, 760), fill=sc, outline=OUTLINE, width=max(1, sw // 2))
            d.line(P.pts(960, 790, 960, 1090), fill=fold, width=P.l(3))
            for yy in (850, 930, 1010):
                d.ellipse(P.box(954, yy - 6, 966, yy + 6), fill=fold)
            if s["tie"]:  # loosened: knot sits low, a little crooked
                tc = rgb(s["tie_color"])
                d.polygon(P.pts(948, 790, 978, 792, 974, 812, 950, 810), fill=tc, outline=OUTLINE)
                d.polygon(P.pts(950, 810, 974, 812, 990, 960, 968, 995, 945, 958), fill=tc, outline=OUTLINE)
                for yy in range(830, 960, 28):
                    d.line(P.pts(950, yy + 8, 982, yy - 4), fill=mix(tc, WHITE, 0.35), width=P.l(3))
        elif s["outfit"] == "colonial":
            coat = P.pts(630, 1095, 660, 800, 845, 700, 1075, 700, 1260, 800, 1290, 1095)
            d.polygon(coat, fill=oc, outline=OUTLINE, width=sw)
            rng2 = random.Random(12)
            fl = P.new()
            df = ImageDraw.Draw(fl)
            for _ in range(260):  # brocade flecks, clipped to the coat
                x, y = rng2.uniform(640, 1280), rng2.uniform(720, 1090)
                r = rng2.uniform(4, 10)
                df.ellipse(P.box(x - r, y - r * 0.6, x + r, y + r * 0.6), fill=rng2.choice([mix(oc, (230, 200, 120), 0.5), shade(oc, 0.7)]))
            cm = P.new()
            ImageDraw.Draw(cm).polygon(coat, fill=(255, 255, 255, 255))
            fl.putalpha(ImageChops.multiply(fl.getchannel("A"), cm.getchannel("A")))
            img.alpha_composite(fl)
            d.polygon(coat, outline=OUTLINE, width=sw)
            d.polygon(P.pts(880, 700, 1040, 700, 1000, 1095, 920, 1095), fill=sc, outline=OUTLINE, width=max(1, sw // 2))  # waistcoat gap
            lace = (246, 244, 236)
            for j in range(5):  # cravat ruffles
                y = 720 + j * 38
                w_ = 70 - j * 6
                d.ellipse(P.box(960 - w_, y - 20, 960 + w_, y + 24), fill=lace, outline=(190, 188, 180), width=P.l(3))
            for yy in (930, 990, 1050):
                d.ellipse(P.box(952, yy - 8, 968, yy + 8), fill=(212, 175, 70))
        elif s["outfit"] == "shirtless":
            d.polygon(P.pts(905, g["neck"] - 10, 1015, g["neck"] - 10, 1050, 725, 870, 725), fill=self.skin, outline=OUTLINE, width=sw)
            d.rounded_rectangle(P.box(620, 705, 1300, 1300), radius=P.l(170), fill=self.skin, outline=OUTLINE, width=sw)
            line_c = shade(self.skin, 0.75)
            d.arc(P.box(770, 790, 960, 930), 15, 165, fill=line_c, width=P.l(5))
            d.arc(P.box(960, 790, 1150, 930), 15, 165, fill=line_c, width=P.l(5))
            d.ellipse(P.box(948, 1030, 972, 1050), fill=line_c)  # belly button
            d.arc(P.box(760, 900, 1160, 1120), 200, 340, fill=line_c, width=P.l(4))
        elif s["outfit"] == "singlet":
            d.polygon(P.pts(905, g["neck"] - 10, 1015, g["neck"] - 10, 1050, 725, 870, 725), fill=self.skin, outline=OUTLINE, width=sw)
            chest = P.pts(640, 1090, 665, 800, 845, 700, 1075, 700, 1255, 800, 1280, 1090)
            d.polygon(chest, fill=self.skin, outline=OUTLINE, width=sw)
            line_c = shade(self.skin, 0.72)
            d.arc(P.box(790, 780, 965, 900), 20, 160, fill=line_c, width=P.l(5))
            d.arc(P.box(955, 780, 1130, 900), 20, 160, fill=line_c, width=P.l(5))
            # singlet: straps over the shoulders down into a deep scoop, body below
            pts = []
            for i in range(21):
                a = math.pi * i / 20
                pts += [960 - math.cos(a) * 150, 930 + math.sin(a) * 70]
            body = [655, 1095, 668, 860, 760, 705, 830, 705, 810, 930] + pts + [1110, 930, 1090, 705, 1160, 705, 1252, 860, 1265, 1095]
            d.polygon(P.pts(*body), fill=oc, outline=OUTLINE, width=sw)
        elif s["outfit"] == "robe" and s["robe_inner"]:
            # robe/jacket open over a T-shirt
            d.polygon(P.pts(905, g["neck"] - 10, 1015, g["neck"] - 10, 1050, 725, 870, 725), fill=self.skin, outline=OUTLINE, width=sw)
            inner = rgb(s["robe_inner"])
            d.polygon(P.pts(640, 1090, 665, 800, 845, 700, 1075, 700, 1255, 800, 1280, 1090), fill=inner, outline=OUTLINE, width=sw)
            d.chord(P.box(895, 660, 1025, 760), 0, 180, fill=neck_c, outline=OUTLINE, width=sw)
            panels = [P.pts(630, 1095, 660, 800, 845, 700, 905, 700, 865, 820, 790, 1095),
                      P.pts(1290, 1095, 1260, 800, 1075, 700, 1015, 700, 1055, 820, 1130, 1095)]
            for pg in panels:
                d.polygon(pg, fill=oc, outline=OUTLINE, width=sw)
            lap = shade(oc, 0.8)
            d.line(P.pts(905, 700, 865, 820, 790, 1095), fill=lap, width=P.l(14))
            d.line(P.pts(1015, 700, 1055, 820, 1130, 1095), fill=lap, width=P.l(14))
        elif s["outfit"] == "robe":
            # thick neck, then bare chest
            d.polygon(P.pts(905, g["neck"] - 10, 1015, g["neck"] - 10, 1050, 725, 870, 725), fill=self.skin, outline=OUTLINE, width=sw)
            chest = P.pts(640, 1090, 665, 800, 845, 700, 1075, 700, 1255, 800, 1280, 1090)
            d.polygon(chest, fill=self.skin, outline=OUTLINE, width=sw)
            line_c = shade(self.skin, 0.72)
            d.arc(P.box(790, 780, 965, 900), 20, 160, fill=line_c, width=P.l(5))   # pecs
            d.arc(P.box(955, 780, 1130, 900), 20, 160, fill=line_c, width=P.l(5))
            d.line(P.pts(960, 830, 960, 1080), fill=line_c, width=P.l(4))
            for yy in (950, 1015):
                d.line(P.pts(915, yy, 950, yy + 4), fill=line_c, width=P.l(3))
                d.line(P.pts(970, yy + 4, 1005, yy), fill=line_c, width=P.l(3))
            hair_c = rgb(s["hair_color"])
            rng = random.Random(3)
            for _ in range(40):  # chest hair
                x, y = rng.uniform(880, 1040), rng.uniform(800, 900)
                d.line(P.pts(x, y, x + rng.uniform(-6, 6), y + 12), fill=hair_c, width=P.l(2))
            # robe panels with sequins, open in a wide V
            panels = [P.pts(630, 1095, 660, 800, 845, 700, 905, 700, 865, 820, 790, 1095),
                      P.pts(1290, 1095, 1260, 800, 1075, 700, 1015, 700, 1055, 820, 1130, 1095)]
            robe = P.new()
            dr = ImageDraw.Draw(robe)
            for pg in panels:
                dr.polygon(pg, fill=oc)
            sp = P.new()
            ds = ImageDraw.Draw(sp)
            cols = [mix(oc, WHITE, 0.6), shade(oc, 0.7), mix(oc, (255, 240, 180), 0.5), shade(oc, 1.15)]
            for _ in range(900):
                x, y, r = rng.uniform(620, 1300), rng.uniform(690, 1100), rng.uniform(3, 6)
                ds.ellipse(P.box(x - r, y - r, x + r, y + r), fill=rng.choice(cols))
            sp.putalpha(Image.composite(sp.getchannel("A"), Image.new("L", sp.size, 0), robe.getchannel("A")))
            robe.alpha_composite(sp)
            img.alpha_composite(robe)
            for pg in panels:
                d.polygon(pg, outline=OUTLINE, width=sw)
            lap = shade(oc, 0.8)  # lapels along the opening
            d.line(P.pts(905, 700, 865, 820, 790, 1095), fill=lap, width=P.l(18))
            d.line(P.pts(1015, 700, 1055, 820, 1130, 1095), fill=lap, width=P.l(18))
        else:  # tshirt
            d.rounded_rectangle(P.box(620, 705, 1300, 1300), radius=P.l(170), fill=oc, outline=OUTLINE, width=sw)
            fold = shade(oc, 0.88)
            for side in (-1, 1):  # sleeve seams + side shading
                d.line(P.pts(960 + side * 215, 735, 960 + side * 240, 860, 960 + side * 232, 990), fill=fold, width=P.l(5), joint="curve")
                d.line(P.pts(960 + side * 300, 1000, 960 + side * 285, 1090), fill=fold, width=P.l(4))
            d.chord(P.box(895, 660, 1025, 760), 0, 180, fill=neck_c, outline=OUTLINE, width=sw)
            d.arc(P.box(885, 650, 1035, 772), 0, 180, fill=shade(oc, 0.8), width=P.l(9))  # collar band
        if s["pin"]:
            d.rectangle(P.box(1135, 830, 1165, 850), fill=(200, 40, 50))
            d.rectangle(P.box(1135, 830, 1148, 840), fill=(40, 60, 140))
        if s["badge"]:
            # lanyard + ID card (generic: header text, photo box, a few lines)
            bx, by = 1010, 960
            d.line(P.pts(930, 700, 975, 860, bx - 8, by - 62), fill=(25, 25, 28), width=P.l(6), joint="curve")
            d.line(P.pts(990, 700, 1000, 860, bx + 8, by - 62), fill=(25, 25, 28), width=P.l(6), joint="curve")
            d.rectangle(P.box(bx - 10, by - 68, bx + 10, by - 52), fill=(160, 160, 165))
            d.rounded_rectangle(P.box(bx - 52, by - 52, bx + 52, by + 82), radius=P.l(6), fill=(250, 250, 250), outline=OUTLINE, width=max(1, sw // 2))
            hc = rgb(s["badge_color"])
            d.rectangle(P.box(bx - 50, by - 50, bx + 50, by - 22), fill=hc)
            from pipeline.captions import load_font
            d.text(P.p(bx, by - 36), str(s["badge"])[:8], font=load_font(P.l(22)), anchor="mm", fill=WHITE)
            d.rectangle(P.box(bx - 40, by - 14, bx - 4, by + 30), fill=(200, 205, 212))
            d.ellipse(P.box(bx - 30, by - 8, bx - 14, by + 8), fill=(150, 155, 165))
            d.chord(P.box(bx - 36, by + 8, bx - 8, by + 44), 180, 360, fill=(150, 155, 165))
            for ly in (by - 8, by + 4, by + 16):
                d.line(P.pts(bx + 4, ly, bx + 42, ly), fill=(150, 150, 158), width=P.l(3))
            d.rectangle(P.box(bx - 50, by + 50, bx + 50, by + 72), fill=hc)
        if s["chain"]:
            # own layer (chain.png), so the renderer can let it swing; drawn over the torso
            self.chain_layer = P.new()
            d = ImageDraw.Draw(self.chain_layer)
            cc = rgb(s["chain_color"])
            py = 850
            d.line(P.pts(918, 700, 935, 790, 960, py - 34, 985, 790, 1002, 700), fill=shade(cc, 0.7), width=P.l(9), joint="curve")
            d.line(P.pts(918, 700, 935, 790, 960, py - 34, 985, 790, 1002, 700), fill=cc, width=P.l(5), joint="curve")
            if s["pendant_shape"] == "tag":
                d.rounded_rectangle(P.box(940, py - 38, 980, py + 26), radius=P.l(8), fill=cc, outline=shade(cc, 0.55), width=P.l(3))
                d.rounded_rectangle(P.box(948, py - 28, 972, py + 16), radius=P.l(5), outline=shade(cc, 0.75), width=P.l(2))
            elif s["pendant"] and s["pendant_shape"] != "none":
                from pipeline.captions import load_font
                font = load_font(P.l(46))
                d.text(P.p(960, py + 2), str(s["pendant"]), font=font, fill=cc, anchor="mm",
                       stroke_width=P.l(3), stroke_fill=shade(cc, 0.55))

    def _jacket(self, torso):
        """Open jacket over the outfit. Its outline IS the outfit's outline (taken from the drawn
        torso), so the shirt underneath can never stick out past the jacket at the shoulders or
        sides: the jacket covers the whole body except a V opening down the middle."""
        P, s = self.P, self.s
        jc = rgb(s.get("jacket_color"), (42, 42, 48))
        dark = shade(jc, 0.72)
        # the jacket is the outfit's shape grown ~2% all round, so it fully hides the shirt's own
        # outline (no thin shirt line peeking out at the shoulders or by the neck)
        a = torso.getchannel("A").filter(ImageFilter.MaxFilter(self.L(14) | 1))
        body = P.new()   # everything from the collar line down, except the neck itself
        db = ImageDraw.Draw(body)
        db.rectangle(P.box(0, 696, 1920, 1300), fill=WHITE)
        nk = 0.85 + 0.3 * min(1.5, float(s["build"]))
        db.polygon(P.pts(960 - 44 * nk, 600, 960 + 44 * nk, 600, 960 + 74 * nk, 716, 960 - 74 * nk, 716), fill=(0, 0, 0, 0))
        body_a = ImageChops.multiply(a, body.getchannel("A"))
        opening = P.new()  # V-shaped opening, narrow at the collar, wider at the waist
        ImageDraw.Draw(opening).polygon(P.pts(925, 700, 995, 700, 1050, 1300, 870, 1300), fill=WHITE)
        jac_a = ImageChops.subtract(body_a, opening.getchannel("A"))
        jac = Image.new("RGBA", torso.size, jc + (0,))
        jac.putalpha(jac_a)
        d = ImageDraw.Draw(jac)
        lap = P.new()   # lapels: darker bands folded back along the opening
        dl = ImageDraw.Draw(lap)
        for side in (-1, 1):
            m = lambda x: 960 + side * (x - 960)
            dl.polygon(P.pts(m(995), 704, m(1075), 706, m(1090), 820, m(1020), 880), fill=dark + (255,))
        lap.putalpha(ImageChops.multiply(lap.getchannel("A"), jac_a))
        jac.alpha_composite(lap)
        for side in (-1, 1):  # side seams
            d.line(P.pts(960 + side * 255, 780, 960 + side * 270, 920, 960 + side * 262, 1060), fill=shade(jc, 0.8), width=P.l(5), joint="curve")
        # outline only where the jacket meets the shirt (the outer edge already has one)
        edge = ImageChops.subtract(opening.getchannel("A").filter(ImageFilter.MaxFilter(self.L(5) | 1)), opening.getchannel("A"))
        edge = ImageChops.multiply(edge, jac_a)
        ol = Image.new("RGBA", torso.size, OUTLINE + (0,))
        ol.putalpha(edge)
        jac.alpha_composite(ol)
        out = torso.copy()
        out.alpha_composite(jac)
        return out

    def _head(self, d):
        P, g = self.P, self.g
        sw = self.stroke()
        if self.head == "alien":
            shapes = [P.box(770, 300, 1150, 600), P.box(855, 430, 1065, 665)]
            for b in shapes:
                d.ellipse([b[0] - sw, b[1] - sw, b[2] + sw, b[3] + sw], fill=OUTLINE)
            for b in shapes:
                d.ellipse(b, fill=self.skin)
        elif self.head == "robot":
            d.rounded_rectangle(P.box(780, 270, 1140, 620), radius=P.l(55), fill=self.skin, outline=OUTLINE, width=sw)
            d.rounded_rectangle(P.box(805, 295, 1115, 595), radius=P.l(40), outline=shade(self.skin, 0.85), width=P.l(4))
            for xx in (800, 1120):  # bolts
                d.ellipse(P.box(xx - 9, 435, xx + 9, 453), fill=shade(self.skin, 0.7), outline=OUTLINE, width=max(1, sw // 2))
        else:
            if self.s.get("face", "round") == "round":   # the original circle
                d.ellipse(P.box(960 - g["hw"], g["top"], 960 + g["hw"], g["top"] + 2 * g["hw"]), fill=self.skin, outline=OUTLINE, width=sw)
            else:
                d.polygon(P.pts(*[v for p_ in self.face_outline() for v in p_]), fill=self.skin, outline=OUTLINE, width=sw)

    def rim(self):
        """(colour, strength) of the rim light, or None. Auto picks the most vivid bright colour
        of the backdrop (stage lights, neon, sky), or a soft cool white for plain/no backdrops."""
        if getattr(self, "_rim", 0) != 0:
            return self._rim
        s = self.s
        mode, k = s.get("rim_light", "auto"), float(s.get("rim_strength", 0.6))
        self._rim = None
        if mode in (None, "none", False) or s["style"] == "flat" or k <= 0:
            return None
        if mode != "auto":
            self._rim = (rgb(mode, (220, 230, 255)), min(0.95, k * 1.5))
            return self._rim
        col, kk = (205, 218, 255), k * 0.55
        try:
            import numpy as np
            bg = background(s, 192, 108)
            if bg is not None:
                a = np.asarray(bg.convert("RGB")).reshape(-1, 3).astype(np.float32) / 255
                mx, mn = a.max(1), a.min(1)
                score = (mx - mn) * mx + 0.35 * mx
                top = a[score >= np.quantile(score, 0.92)]
                c = top.mean(0)
                sat = float((c.max() - c.min()) / max(1e-3, c.max()))
                c = c / max(1e-3, c.max())                     # full brightness
                col = mix(tuple(int(v * 255) for v in c), WHITE, 0.25)
                kk = k * (0.55 + 0.45 * min(1.0, sat * 1.6))
        except Exception:
            pass
        self._rim = (col, min(0.95, kk * 1.5))
        return self._rim

    def _contact_shadow(self, torso):
        """Soft shadow the chin casts on the neck and collar."""
        P, g = self.P, self.g
        if self.head == "robot":
            return torso
        cy = self.chin_y() if self.head == "round" else 665
        sh = P.new()
        ImageDraw.Draw(sh).ellipse(P.box(960 - 95, cy - 30, 960 + 95, cy + 42), fill=(40, 26, 30, 120))
        sh = sh.filter(ImageFilter.GaussianBlur(self.L(14)))
        sh.putalpha(ImageChops.multiply(sh.getchannel("A"), torso.getchannel("A")))
        out = torso.copy()
        out.alpha_composite(sh)
        return out

    def face_outline(self):
        """Head outline (design units) for round heads: a dome on top and the chosen jaw below."""
        g = self.g
        if self.s.get("face") == "peanut":
            return self._peanut_outline()
        cw, jx, jy, chx, chy, tk = self.face
        hw, cx = g["hw"], 960
        cy = g["top"] + hw
        pts = [(cx + math.cos(a) * hw * cw, cy + math.sin(a) * hw * tk)
               for a in [math.pi + math.pi * i / 8 for i in range(0, 9)]]          # dome, left to right
        pts += [(cx + hw * cw * 0.995, cy + hw * 0.18), (cx + hw * jx, cy + hw * jy),
                (cx + hw * chx, cy + hw * chy), (cx - hw * chx, cy + hw * chy), (cx - hw * jx, cy + hw * jy), (cx - hw * cw * 0.995, cy + hw * 0.18)]
        return _catmull(pts)

    def _peanut_outline(self):
        """Peanut shell: a rounder upper lobe (eyes) and a wider lower lobe (mouth), joined by a
        pinched waist just under the eyes."""
        g = self.g
        hw, cx = g["hw"], 960
        top = g["top"] - 10
        c1, r1x, r1y = top + hw * 0.80, hw * 0.92, hw * 0.82      # upper lobe
        c2, r2x, r2y = top + hw * 1.78, hw * 1.00, hw * 0.74      # lower lobe
        bottom = c2 + r2y
        ys = [top + (bottom - top) * i / 60 for i in range(61)]

        def half(y):
            w = 0.0
            for c, rx, ry in ((c1, r1x, r1y), (c2, r2x, r2y)):
                q = 1 - ((y - c) / ry) ** 2
                if q > 0:
                    w = max(w, rx * math.sqrt(q))
            waist = (c1 + c2) / 2 + hw * 0.08
            return max(w, hw * 0.78) if abs(y - waist) < hw * 0.18 and w < hw * 0.78 else w
        right = [(cx + half(y), y) for y in ys]
        left = [(cx - half(y), y) for y in reversed(ys)]
        return right + left

    def chin_y(self):
        if self.head == "round" and self.s.get("face") == "peanut":
            return self.g["top"] - 10 + self.g["hw"] * (1.78 + 0.74)
        if self.head != "round" or self.s.get("face", "round") == "round":
            return self.g["top"] + 2 * self.g["hw"]
        return self.g["top"] + self.g["hw"] * (1 + self.face[4])

    def _ears(self, d, back):
        P, g, sw = self.P, self.g, self.stroke()
        e = self.ears
        if e in ("none",) or self.head == "robot":
            if self.head == "robot" and back and self.s["hat"] == "none":
                d.line(P.pts(960, 270, 960, 200), fill=OUTLINE, width=P.l(8))
                d.ellipse(P.box(944, 180, 976, 212), fill=rgb(self.s["eye_color"]), outline=OUTLINE, width=sw)
            return
        cy = g["eye_y"] + 10
        hw = g["hw"] * self.face[0]
        for side in (-1, 1):
            if e == "human" and not back:
                d.ellipse(P.box(960 + side * hw * 1.0 - 24, cy - 40, 960 + side * hw * 1.0 + 24, cy + 45), fill=self.skin, outline=OUTLINE, width=sw)
            elif e == "small" and not back:  # tucked in close to the head
                ex = 960 + side * hw * 0.97
                d.ellipse(P.box(ex - 16, cy - 26, ex + 16, cy + 30), fill=self.skin, outline=OUTLINE, width=sw)
            elif e == "round" and back:
                ex, ey = 960 + side * hw * 0.78, g["top"] + 25
                d.ellipse(P.box(ex - 62, ey - 62, ex + 62, ey + 62), fill=self.skin, outline=OUTLINE, width=sw)
                d.ellipse(P.box(ex - 34, ey - 34, ex + 34, ey + 34), fill=mix(self.skin, (255, 170, 170), 0.4))
            elif e == "pointy" and back:
                bx = 960 + side * hw * 0.62
                tri = P.pts(bx - side * 70, g["top"] + 60, bx + side * 55, g["top"] - 95, bx + side * 105, g["top"] + 110)
                d.polygon(tri, fill=self.skin, outline=OUTLINE, width=sw)
                inner = P.pts(bx - side * 25, g["top"] + 60, bx + side * 52, g["top"] - 50, bx + side * 78, g["top"] + 85)
                d.polygon(inner, fill=mix(self.skin, (255, 170, 170), 0.45))
            elif e == "floppy" and not back:
                ex = 960 + side * hw * 0.98
                d.ellipse(P.box(ex - 50, g["top"] + 60, ex + 50, g["top"] + 300), fill=shade(self.skin, 0.75), outline=OUTLINE, width=sw)

    def _face_details(self, d):
        P, g, s, sw = self.P, self.g, self.s, self.stroke()
        if s["snout"]:
            sc = rgb(s["snout_color"], mix(self.skin, WHITE, 0.45))
            d.ellipse(P.box(960 - g["mouth_w"] * 1.9, g["mouth_y"] - 75, 960 + g["mouth_w"] * 1.9, g["mouth_y"] + 55), fill=sc)
        if s["wrinkles"] and self.head != "robot":
            wc = shade(self.skin, 0.72)
            for i, yy in enumerate((g["top"] + 75, g["top"] + 92)):  # forehead
                d.arc(P.box(960 - 85 + i * 10, yy - 12, 960 + 85 - i * 10, yy + 12), 200, 340, fill=wc, width=P.l(4))
            for side in (-1, 1):
                ex = 960 + side * g["eye_dx"]
                d.arc(P.box(ex - 34, g["eye_y"] + g["ery"] * 0.75, ex + 34, g["eye_y"] + g["ery"] * 0.75 + 26), 20, 160, fill=wc, width=P.l(4))
                mx = 960 + side * g["mouth_w"] * 1.35
                d.line(P.pts(960 + side * 32, g["mouth_y"] - 62, mx, g["mouth_y"] - 5, mx - side * 4, g["mouth_y"] + 22),
                       fill=wc, width=P.l(4), joint="curve")
        if self.head == "round" and s.get("face") == "jowly" and s["facial_hair"] not in self.JAW_HAIR:
            cy_ = self.chin_y()
            d.arc(P.box(960 - g["hw"] * 0.42, cy_ - 46, 960 + g["hw"] * 0.42, cy_ - 6), 25, 155, fill=shade(self.skin, 0.72), width=P.l(4))
        ny = (g["eye_y"] + g["mouth_y"]) / 2 + 5
        if self.nose == "slits":
            d.ellipse(P.box(948, ny - 6, 956, ny + 6), fill=OUTLINE)
            d.ellipse(P.box(964, ny - 6, 972, ny + 6), fill=OUTLINE)
        elif self.nose == "human":
            d.arc(P.box(945, ny - 22, 975, ny + 8), 20, 160, fill=shade(self.skin, 0.6), width=P.l(5))
        elif self.nose == "button":
            d.ellipse(P.box(938, ny - 20, 982, ny + 10), fill=(45, 35, 35))
            d.ellipse(P.box(948, ny - 14, 960, ny - 6), fill=(140, 130, 130))
        if self.head == "robot":
            d.rounded_rectangle(P.box(960 - g["mouth_w"] * 1.35, g["mouth_y"] - 45, 960 + g["mouth_w"] * 1.35, g["mouth_y"] + 45),
                                radius=P.l(14), fill=shade(self.skin, 0.55), outline=OUTLINE, width=sw)

    def _mask(self, d):
        """Full-head wrestling mask: base colour, a face panel around eyes and nose,
        white trim round the eye holes, and an open mouth hole showing skin.
        balaclava: a knit ski mask over the whole head: ribbed knit, two dark eye holes and a
        dark mouth hole (the eyes and mouth show inside them)."""
        P, g, s, sw = self.P, self.g, self.s, self.stroke()
        mc, ac = rgb(s["mask_color"]), rgb(s["mask_accent"])
        if s["mask"] == "balaclava":
            pts = [v for p_ in self.face_outline() for v in p_] if self.head == "round" and s.get("face", "round") != "round" else None
            if pts:
                d.polygon(P.pts(*pts), fill=mc, outline=OUTLINE, width=sw)
            else:
                d.ellipse(P.box(960 - g["hw"], g["top"], 960 + g["hw"], g["top"] + 2 * g["hw"]), fill=mc, outline=OUTLINE, width=sw)
            rib = shade(mc, 0.86)
            ribs = P.new()
            dr = ImageDraw.Draw(ribs)
            for k in range(-8, 9):  # knit ribs, fanning round the head, clipped to it below
                x = 960 + k * g["hw"] * 0.12
                dr.line(P.pts(x - k * 4, g["top"] - 20, x + k * 6, self.chin_y() + 20), fill=rib, width=P.l(4))
            shape = P.new()
            if pts:
                ImageDraw.Draw(shape).polygon(P.pts(*pts), fill=WHITE)
            else:
                ImageDraw.Draw(shape).ellipse(P.box(960 - g["hw"] + 8, g["top"] + 8, 960 + g["hw"] - 8, g["top"] + 2 * g["hw"] - 8), fill=WHITE)
            ribs.putalpha(ImageChops.multiply(ribs.getchannel("A"), shape.getchannel("A").filter(ImageFilter.MinFilter(9))))
            d._image.alpha_composite(ribs) if d._image.mode == "RGBA" else None
            ey, dx, rx, ry = g["eye_y"], g["eye_dx"], g["erx"], g["ery"]
            hole = self.skin if s.get("mask_holes") == "skin" else (26, 24, 30)
            for side in (-1, 1):  # eye holes: one wide slot per eye, rolled knit edge
                ex = 960 + side * dx
                d.ellipse(P.box(ex - rx * 1.45, ey - ry * 1.15, ex + rx * 1.45, ey + ry * 1.05), fill=hole, outline=shade(mc, 0.7), width=P.l(9))
            mw = g["mouth_w"]
            d.ellipse(P.box(960 - mw * 1.45, g["mouth_y"] - mw * 0.95, 960 + mw * 1.45, g["mouth_y"] + mw * 1.05),
                      fill=hole, outline=shade(mc, 0.7), width=P.l(9))
            return
        if self.head == "round":
            d.ellipse(P.box(960 - g["hw"], g["top"], 960 + g["hw"], g["top"] + 2 * g["hw"]), fill=mc, outline=OUTLINE, width=sw)
        ey, dx, rx, ry = g["eye_y"], g["eye_dx"], g["erx"], g["ery"]
        panel = P.pts(960, ey - ry - 70, 960 + dx + rx * 1.6, ey - ry * 1.4, 960 + dx + rx * 1.7, ey + ry * 0.9,
                      960 + 40, g["mouth_y"] - 45, 960 - 40, g["mouth_y"] - 45,
                      960 - dx - rx * 1.7, ey + ry * 0.9, 960 - dx - rx * 1.6, ey - ry * 1.4)
        d.polygon(panel, fill=ac, outline=OUTLINE, width=max(1, sw // 2))
        for side in (-1, 1):
            ex = 960 + side * dx
            d.ellipse(P.box(ex - rx * 1.22, ey - ry * 1.22, ex + rx * 1.22, ey + ry * 1.22), fill=WHITE, outline=OUTLINE, width=max(1, sw // 2))
        mw = g["mouth_w"]
        d.ellipse(P.box(960 - mw * 1.25, g["mouth_y"] - mw * 0.9, 960 + mw * 1.25, g["mouth_y"] + mw * 0.95),
                  fill=self.skin, outline=WHITE, width=P.l(6))
        d.line(P.pts(960, g["top"] + 4, 960, ey - ry - 70), fill=shade(mc, 0.7), width=P.l(4))  # centre seam

    def anchors(self):
        """Named landmark points (design coords) that extras can be pinned to."""
        g, bw = self.g, float(self.s["build"])
        ey, dx, ery = g["eye_y"], g["eye_dx"], g["ery"]
        return {
            # head (moves with the head)
            "eye_left": (960 - dx, ey), "eye_right": (960 + dx, ey),
            "forehead": (960, ey - ery - 28), "head_top": (960, g["top"] + 10),
            "nose": (960, (ey + g["mouth_y"]) / 2), "mouth": (960, g["mouth_y"]),
            "chin": (960, g["mouth_y"] + 60),
            "cheek_left": (960 - dx - 35, ey + 80), "cheek_right": (960 + dx + 35, ey + 80),
            "ear_left": (960 - g["hw"], ey + 10), "ear_right": (960 + g["hw"], ey + 10),
            # torso (stays with the body)
            "neck": (960, g["neck"] + 40), "chest": (960, 860), "belly": (960, 1010),
            "chest_left": (960 - 160 * bw, 860), "chest_right": (960 + 160 * bw, 860),
            "shoulder_left": (960 - 290 * bw, 820), "shoulder_right": (960 + 290 * bw, 820),
            "arm_left": (960 - 330 * bw, 960), "arm_right": (960 + 330 * bw, 960),
        }

    HEAD_ANCHORS = {"eye_left", "eye_right", "forehead", "head_top", "nose", "mouth", "chin",
                    "cheek_left", "cheek_right", "ear_left", "ear_right"}

    def _extras(self, img, part, layer="normal"):
        """Draw the spec's freeform extras that belong to this part ("head" or "torso").
        Each extra: {"shape": circle|ellipse|box|line|polygon|star|text, "anchor": <landmark>,
        "offset": [dx, dy], "size": [w, h], "points": [[x, y], ...] (polygon/line, relative to the
        anchor), "color": ..., "outline": true|false|<color>, "width": n, "text": "...",
        "layer": "normal" | "top" (head only: over hair and hat)}"""
        P = self.P
        anchors = self.anchors()
        d = ImageDraw.Draw(img)
        for ex in self.s.get("extras") or []:
            a = ex.get("anchor", "chest")
            if a not in anchors:
                continue
            if (a in self.HEAD_ANCHORS) != (part == "head") or ex.get("layer", "normal") != layer:
                continue
            ax, ay = anchors[a]
            ox, oy = ex.get("offset", [0, 0])
            cx, cy = ax + ox, ay + oy
            w, h = (ex.get("size") or [40, 40]) + [None] * 0
            col = rgb(ex.get("color"), OUTLINE)
            ol = ex.get("outline", True)
            olc = OUTLINE if ol is True else (rgb(ol) if ol else None)
            lw_ = P.l(float(ex.get("width", 5)))
            shape = ex.get("shape", "circle")
            box = P.box(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
            if shape in ("circle", "ellipse"):
                d.ellipse(box, fill=col, outline=olc, width=lw_ if olc else 0)
            elif shape == "box":
                d.rounded_rectangle(box, radius=P.l(float(ex.get("radius", 0))), fill=col, outline=olc, width=lw_ if olc else 0)
            elif shape in ("polygon", "line"):
                pts = []
                for qx, qy in ex.get("points", []):
                    pts += [cx + qx, cy + qy]
                if shape == "polygon" and len(pts) >= 6:
                    d.polygon(P.pts(*pts), fill=col, outline=olc, width=lw_ if olc else 0)
                elif len(pts) >= 4:
                    d.line(P.pts(*pts), fill=col, width=lw_, joint="curve")
            elif shape == "star":
                d.regular_polygon((P.x(cx), P.y(cy), P.l(w / 2)), int(ex.get("points_n", 5)), fill=col, outline=olc)
            elif shape == "text":
                from pipeline.captions import load_font
                d.text(P.p(cx, cy), str(ex.get("text", "")), font=load_font(P.l(h)), anchor="mm", fill=col,
                       stroke_width=P.l(2) if olc else 0, stroke_fill=olc)

    def _sidelocks(self, d):
        P, g, sw = self.P, self.g, self.stroke()
        for side in (-1, 1):
            x0, y0 = 960 + side * g["hw"] * 0.93, g["eye_y"] - 10
            for k in range(5):  # a spiral of overlapping curls hanging down
                cx_ = x0 + side * 8 * math.sin(k * 1.7)
                cy_ = y0 + k * 34
                d.ellipse(P.box(cx_ - 20, cy_ - 22, cx_ + 20, cy_ + 22), fill=self.hair_c, outline=OUTLINE, width=max(1, sw // 2))

    def _beard(self, d):
        P, g, sw = self.P, self.g, self.stroke()
        bs = float(self.s["beard_size"])
        cy, my = g["eye_y"], g["mouth_y"]
        hw = g["hw"] * (0.6 if self.head == "alien" else 0.92) * (1 + (bs - 1) * 0.35)
        if self.head == "round":
            hw *= max(0.85, (self.face[1] + 0.1) / 0.94)
        ry = 125 * bs + 45 + (self.face[4] - 0.97) * g["hw"] * (1 if self.head == "round" else 0)
        pts = []
        for i in range(41):  # lower outline: half-ellipse under the chin
            a = math.pi * i / 40
            pts += [960 + math.cos(a) * hw, my - 45 + math.sin(a) * ry]
        if bs > 1.1 and self.head == "round":
            # full beard climbs the cheeks up to the ears
            side_top = cy + 15
            pts += [960 - g["hw"] * 0.97, side_top, 960 - g["hw"] * 0.82, side_top,
                    960 - hw * 0.55, my - 50, 960, my - 42, 960 + hw * 0.55, my - 50,
                    960 + g["hw"] * 0.82, side_top, 960 + g["hw"] * 0.97, side_top]
        d.polygon(P.pts(*pts), fill=self.hair_c, outline=OUTLINE, width=sw)

    def _strand(self, d, x0, y0, x1, y1, w, braided=False):
        """One rope of hair (a loc or a braid) from (x0, y0) to (x1, y1)."""
        P, sw = self.P, self.stroke()
        hl = mix(self.hair_c, WHITE, 0.25) if sum(self.hair_c) < 500 else shade(self.hair_c, 0.8)
        n = 9
        pts = [(x0 + (x1 - x0) * i / n + 5 * math.sin(i * 1.9 + x0), y0 + (y1 - y0) * i / n) for i in range(n + 1)]
        flat = [v for p_ in pts for v in p_]
        d.line(P.pts(*flat), fill=OUTLINE, width=P.l(w + 2 * self.lw), joint="curve")
        d.line(P.pts(*flat), fill=self.hair_c, width=P.l(w), joint="curve")
        for i in range(1, n):  # segments: braid chevrons or loc ridges
            x, y = pts[i]
            if braided:
                d.line(P.pts(x - w * 0.45, y - 10, x, y + 4, x + w * 0.45, y - 10), fill=shade(self.hair_c, 0.7), width=P.l(4))
            else:
                d.arc(P.box(x - w * 0.42, y - 8, x + w * 0.42, y + 8), 20, 160, fill=hl, width=P.l(3))
        d.ellipse(P.box(x1 - w * 0.55, y1 - w * 0.5, x1 + w * 0.55, y1 + w * 0.5), fill=self.hair_c, outline=OUTLINE, width=max(1, sw // 2))

    def _hair(self, d):
        P, g, s, sw = self.P, self.g, self.s, self.stroke()
        h = s["hair"]
        if h == "none" or self.head == "robot":
            return
        hw, top = g["hw"], g["top"]
        cap = P.box(960 - hw * 1.03, top - 15, 960 + hw * 1.03, top + hw * 1.25)
        if h == "buzz":  # close crop: hugs the skull, stubble texture
            col = mix(self.hair_c, self.skin, 0.35)
            d.chord(P.box(960 - hw * 1.0, top - 4, 960 + hw * 1.0, top + hw * 1.08), 180, 360, fill=col)
            rng = random.Random(6)
            for _ in range(260):
                x, y = 960 + rng.uniform(-hw * 0.95, hw * 0.95), top + rng.uniform(2, hw * 0.52)
                if ((x - 960) / (hw * 0.98)) ** 2 + ((y - top - hw * 0.54) / (hw * 0.56)) ** 2 < 1:
                    d.ellipse(P.box(x - 2.5, y - 2.5, x + 2.5, y + 2.5), fill=shade(col, 0.75))
        elif h == "mohawk":
            pts = [960 - 46, top + 40]
            for i in range(7):
                t = i / 6
                ang = math.pi * (1.15 + 0.7 * t)
                r = hw * (1.55 if i % 2 == 0 else 1.25)
                pts += [960 + math.cos(ang) * 70, top + hw * 0.6 + math.sin(ang) * r]
            pts += [960 + 46, top + 40]
            d.polygon(P.pts(*pts), fill=self.hair_c, outline=OUTLINE, width=sw)
            for side in (-1, 1):  # shaved sides
                d.chord(P.box(960 - hw * 0.98, top + 4, 960 + hw * 0.98, top + hw * 1.1), 200 if side < 0 else 290, 250 if side < 0 else 340,
                        fill=mix(self.hair_c, self.skin, 0.7))
        elif h in ("locs", "braids", "ponytail"):
            d.chord(cap, 180, 360, fill=self.hair_c, outline=OUTLINE, width=sw)
            if h == "braids":  # cornrows front to back
                for i in range(-3, 4):
                    x = 960 + i * hw * 0.26
                    d.line(P.pts(x, top - 6, x * 1.0 + (x - 960) * 0.35, top + hw * 0.6), fill=shade(self.hair_c, 0.65), width=P.l(4))
            elif h == "ponytail":
                d.arc(P.box(960 - hw * 0.8, top + 5, 960 + hw * 0.8, top + 140), 200, 340, fill=shade(self.hair_c, 0.8), width=P.l(4))
            else:  # locs falling around the face
                for side in (-1, 1):
                    for j in range(3):
                        x0 = 960 + side * hw * (0.98 - j * 0.16)
                        self._strand(d, x0 + side * 6, top + 60 + j * 10, x0 + side * (20 + j * 4), g["eye_y"] + 210 - j * 55, 24)
                for j in range(4):  # a short fringe over the forehead, clear of the eyes
                    x0 = 960 + (j - 1.5) * hw * 0.36
                    self._strand(d, x0, top + 10, x0 + (j - 1.5) * 8, top + 95 + 15 * (j % 2), 24)
        elif h in ("short", "long", "bun"):
            d.chord(cap, 180, 360, fill=self.hair_c, outline=OUTLINE, width=sw)
            if h == "bun":
                d.ellipse(P.box(905, top - 95, 1015, top + 10), fill=self.hair_c, outline=OUTLINE, width=sw)
        elif h == "spiky":
            pts = []
            n = 9
            for i in range(n + 1):
                t = i / n
                ang = math.pi + t * math.pi
                r_out = hw * (1.22 if i % 2 else 1.0)
                pts += [960 + math.cos(ang) * r_out, top + hw * 0.78 + math.sin(ang) * r_out * 0.95]
            d.polygon(P.pts(*pts), fill=self.hair_c, outline=OUTLINE, width=sw)
        elif h == "powdered":
            # powdered wig: smooth top swept back, two rolled curls over each ear, ribbon at the back
            d.chord(P.box(960 - hw * 1.04, top - 18, 960 + hw * 1.04, top + hw * 1.05), 180, 360, fill=self.hair_c, outline=OUTLINE, width=sw)
            for side in (-1, 1):
                for j in range(2):
                    cx_, cy_ = 960 + side * hw * 1.02, g["eye_y"] - 40 + j * 52
                    d.ellipse(P.box(cx_ - 34, cy_ - 24, cx_ + 34, cy_ + 24), fill=self.hair_c, outline=OUTLINE, width=sw)
                    d.arc(P.box(cx_ - 20, cy_ - 12, cx_ + 20, cy_ + 12), 200, 520, fill=shade(self.hair_c, 0.8), width=P.l(3))
            for i in range(4):  # combed lines
                d.arc(P.box(960 - hw * 0.8 + i * 20, top + 5, 960 + hw * 0.8 - i * 20, top + 120), 200, 340,
                      fill=shade(self.hair_c, 0.85), width=P.l(3))
        elif h == "balding":
            # bald crown with a fringe of hair over the ears, and a little shine on top
            for side in (-1, 1):
                d.polygon(P.pts(960 + side * hw * 0.78, top + 70, 960 + side * hw * 1.04, top + 110,
                                960 + side * hw * 1.06, g["eye_y"] + 20, 960 + side * hw * 0.93, g["eye_y"] + 5,
                                960 + side * hw * 0.86, top + 120), fill=self.hair_c, outline=OUTLINE, width=sw)
            d.ellipse(P.box(960 - hw * 0.45, top + 22, 960 - hw * 0.1, top + 48), fill=mix(self.skin, WHITE, 0.45))
        elif h == "swept":
            # swept-back hair with volume on top and wings over the ears
            hl = mix(self.hair_c, WHITE, 0.35) if sum(self.hair_c) < 600 else shade(self.hair_c, 0.85)
            for side in (-1, 1):
                d.polygon(P.pts(960 + side * hw * 0.85, top + 50, 960 + side * hw * 1.1, top + 90,
                                960 + side * hw * 1.12, g["eye_y"] + 5, 960 + side * hw * 0.96, g["eye_y"] - 10,
                                960 + side * hw * 0.92, top + 110), fill=self.hair_c, outline=OUTLINE, width=sw)
            # dome of hair over the crown, with a curved (slightly receding) hairline
            pts = []
            cy0, rx, ry = top + 55, hw * 1.06, hw * 0.48 + 62
            for i in range(31):
                a = math.pi + math.pi * i / 30
                pts += [960 + math.cos(a) * rx, cy0 + math.sin(a) * ry]
            pts += [960 + hw * 1.0, top + 85, 960 + hw * 0.55, top + 48, 960, top + 36,
                    960 - hw * 0.55, top + 48, 960 - hw * 1.0, top + 85]
            d.polygon(P.pts(*pts), fill=self.hair_c, outline=OUTLINE, width=sw)
            for i in range(5):  # strands sweeping back
                x0 = 960 - hw * 0.6 + i * hw * 0.3
                d.arc(P.box(x0 - 70, top - 40, x0 + 70, top + 70), 200, 300, fill=hl, width=P.l(4))
        elif h == "afro":
            # big puff sitting on the head: bumpy rim, then a smooth core to hide inner outlines
            cx0, cy0, rx, ry = 960, top - hw * 0.1, hw * 1.18, hw * 0.62
            bumps = []
            for i in range(17):
                ang = math.radians(160 + i * (220 / 16))
                bumps.append((cx0 + math.cos(ang) * rx, cy0 + math.sin(ang) * ry * 1.05))
            bumps += [(960 - hw * 0.98, top + hw * 0.42), (960 + hw * 0.98, top + hw * 0.42)]
            for bx, by in bumps:
                d.ellipse(P.box(bx - 50, by - 50, bx + 50, by + 50), fill=self.hair_c, outline=OUTLINE, width=sw)
            for bx, by in bumps:
                d.ellipse(P.box(bx - 50 + sw, by - 50 + sw, bx + 50 - sw, by + 50 - sw), fill=self.hair_c)
            d.ellipse(P.box(cx0 - rx, cy0 - ry, cx0 + rx, cy0 + ry), fill=self.hair_c)
            d.polygon(P.pts(960 - hw * 1.02, top + hw * 0.4, 960 - hw * 0.6, top + hw * 0.2, 960, top + hw * 0.28,
                            960 + hw * 0.6, top + hw * 0.2, 960 + hw * 1.02, top + hw * 0.4, 960, cy0), fill=self.hair_c)
            rng = random.Random(4)
            curl = mix(self.hair_c, WHITE, 0.18)
            for _ in range(45):  # curl texture
                x = cx0 + rng.uniform(-rx * 0.95, rx * 0.95)
                y = cy0 + rng.uniform(-ry * 0.95, ry * 0.7)
                if ((x - cx0) / rx) ** 2 + ((y - cy0) / ry) ** 2 < 0.85:
                    d.arc(P.box(x - 16, y - 12, x + 16, y + 12), rng.randint(0, 180), rng.randint(200, 340), fill=curl, width=P.l(3))
        elif h == "curly":
            for i in range(9):
                ang = math.pi + (i + 0.5) / 9 * math.pi
                cx, cy = 960 + math.cos(ang) * hw * 0.9, top + hw * 0.8 + math.sin(ang) * hw * 0.85
                d.ellipse(P.box(cx - 52, cy - 52, cx + 52, cy + 52), fill=self.hair_c, outline=OUTLINE, width=sw)

    def _hat(self, d):
        P, g, s, sw = self.P, self.g, self.s, self.stroke()
        hat = s["hat"]
        if hat == "none":
            return
        c, acc = rgb(s["hat_color"]), rgb(s["hat_accent"])
        hw, top = g["hw"], g["top"]
        if hat == "cowboy":
            d.rounded_rectangle(P.box(960 - hw * 0.87, top - 125, 960 + hw * 0.87, top + 45), radius=P.l(70), fill=c, outline=OUTLINE, width=sw)
            d.rectangle(P.box(960 - hw * 0.86, top, 960 + hw * 0.86, top + 30), fill=acc, outline=OUTLINE, width=max(1, sw // 2))
            d.arc(P.box(900, top - 140, 1020, top - 60), 20, 160, fill=OUTLINE, width=sw)
            tp, bt = [], []
            for i in range(41):
                t = i / 20 - 1
                xx = 960 + t * hw * 1.58
                tp.append(P.p(xx, top + 38 - 70 * t ** 4))
                bt.append(P.p(xx, top + 72 - 62 * t ** 4))
            d.polygon(tp + bt[::-1], fill=c, outline=OUTLINE, width=sw)
            d.polygon(tp[6:35] + [(x, y - P.l(10)) for x, y in tp[6:35]][::-1], fill=shade(c, 0.88))
        elif hat == "cap":
            # keep the bill above the eyes, whatever the head shape
            bill_bot = min(top + hw * 0.78, g["eye_y"] - g["ery"] * 1.25 - 16)
            bill_top = bill_bot - hw * 0.28
            dome_bot = bill_bot - hw * 0.1
            d.chord(P.box(960 - hw * 1.04, top - 25, 960 + hw * 1.04, 2 * dome_bot - (top - 25)), 180, 360, fill=c, outline=OUTLINE, width=sw)
            d.ellipse(P.box(960 - hw * 1.12, bill_top, 960 + hw * 1.12, bill_bot), fill=acc, outline=OUTLINE, width=sw)
            d.ellipse(P.box(948, top - 37, 972, top - 13), fill=acc, outline=OUTLINE, width=max(1, sw // 2))
        elif hat == "tophat":
            d.rectangle(P.box(960 - hw * 0.72, top - 230, 960 + hw * 0.72, top + 40), fill=c, outline=OUTLINE, width=sw)
            d.rectangle(P.box(960 - hw * 0.72, top - 10, 960 + hw * 0.72, top + 25), fill=acc, outline=OUTLINE, width=max(1, sw // 2))
            d.ellipse(P.box(960 - hw * 1.2, top + 22, 960 + hw * 1.2, top + 62), fill=c, outline=OUTLINE, width=sw)
        elif hat == "beanie":
            cuff_bot = min(top + hw * 0.78, g["eye_y"] - g["ery"] - 8)
            cuff_top = cuff_bot - hw * 0.28
            flat = cuff_top + 10
            d.chord(P.box(960 - hw * 1.04, top - 40, 960 + hw * 1.04, 2 * flat - (top - 40)), 180, 360, fill=c, outline=OUTLINE, width=sw)
            d.rounded_rectangle(P.box(960 - hw * 1.06, cuff_top, 960 + hw * 1.06, cuff_bot), radius=P.l(14), fill=acc, outline=OUTLINE, width=sw)
            for xx in range(int(960 - hw), int(960 + hw), 22):  # rib knit on the cuff
                d.line(P.pts(xx, cuff_top + 6, xx, cuff_bot - 6), fill=shade(acc, 0.8) if sum(acc) > 120 else mix(acc, WHITE, 0.08), width=P.l(3))
            if s["pompom"]:
                d.ellipse(P.box(925, top - 80, 995, top - 10), fill=acc, outline=OUTLINE, width=sw)
        elif hat == "helmet":
            # combat helmet: wide dome with a short rim, camo blotches, chin strap
            rim = min(top + hw * 0.72, g["eye_y"] - g["ery"] - 12)
            d.chord(P.box(960 - hw * 1.16, top - 70, 960 + hw * 1.16, 2 * rim - (top - 70)), 180, 360, fill=c, outline=OUTLINE, width=sw)
            d.rounded_rectangle(P.box(960 - hw * 1.2, rim - 16, 960 + hw * 1.2, rim + 10), radius=P.l(10), fill=shade(c, 0.85), outline=OUTLINE, width=sw)
            rng_ = random.Random(3)
            for _ in range(14):
                x = 960 + rng_.uniform(-hw * 0.9, hw * 0.9)
                y = rng_.uniform(top - 40, rim - 30)
                if ((x - 960) / (hw * 1.1)) ** 2 + ((y - rim) / (rim - top + 60)) ** 2 < 0.85:
                    r_ = rng_.uniform(16, 30)
                    d.ellipse(P.box(x - r_, y - r_ * 0.6, x + r_, y + r_ * 0.6), fill=rng_.choice([shade(c, 0.78), mix(c, (110, 84, 52), 0.5)]))
            for side in (-1, 1):
                d.line(P.pts(960 + side * hw * 1.0, rim, 960 + side * hw * 0.75, g["mouth_y"] + 40), fill=(60, 50, 36), width=P.l(7))
        elif hat == "bandana":
            # tied head wrap: snug dome down to just above the eyes, knot and tails at the back-right
            low = min(top + hw * 0.72, g["eye_y"] - g["ery"] - 22)
            d.chord(P.box(960 - hw * 1.03, top - 20, 960 + hw * 1.03, 2 * low - (top - 20)), 180, 360, fill=c, outline=OUTLINE, width=sw)
            kx, ky = 960 + hw * 0.95, low - 25
            d.ellipse(P.box(kx - 26, ky - 22, kx + 26, ky + 22), fill=c, outline=OUTLINE, width=sw)
            d.polygon(P.pts(kx + 10, ky, kx + 70, ky + 70, kx + 40, ky + 85, kx - 5, ky + 15), fill=c, outline=OUTLINE, width=sw)
            d.polygon(P.pts(kx + 15, ky - 5, kx + 85, ky + 25, kx + 70, ky + 48, kx, ky + 10), fill=c, outline=OUTLINE, width=sw)
        elif hat == "fedora":
            # wide flat brim, rounded crown with a dent and a band
            d.rounded_rectangle(P.box(960 - hw * 0.8, top - 120, 960 + hw * 0.8, top + 40), radius=P.l(46), fill=c, outline=OUTLINE, width=sw)
            d.arc(P.box(910, top - 135, 1010, top - 75), 20, 160, fill=shade(c, 1.8) if sum(c) < 120 else shade(c, 0.7), width=P.l(4))
            d.rectangle(P.box(960 - hw * 0.79, top - 5, 960 + hw * 0.79, top + 25), fill=acc, outline=OUTLINE, width=max(1, sw // 2))
            d.ellipse(P.box(960 - hw * 1.45, top + 18, 960 + hw * 1.45, top + 66), fill=c, outline=OUTLINE, width=sw)
        elif hat == "crown":
            base = top + 35
            pts = [960 - hw * 0.8, base]
            for i in range(5):
                xx = 960 - hw * 0.8 + i * hw * 0.4
                pts += [xx, base - 120, xx + hw * 0.2, base - 55]
            pts += [960 + hw * 0.8, base - 120, 960 + hw * 0.8, base]
            d.polygon(P.pts(*pts), fill=c, outline=OUTLINE, width=sw)
            for i in range(3):
                xx = 960 - hw * 0.4 + i * hw * 0.4
                d.ellipse(P.box(xx - 14, base - 40, xx + 14, base - 12), fill=acc, outline=OUTLINE, width=max(1, sw // 2))
        elif hat == "wizard":
            d.polygon(P.pts(960 - hw * 0.95, top + 45, 1010, top - 330, 960 + hw * 0.95, top + 45), fill=c, outline=OUTLINE, width=sw)
            d.ellipse(P.box(960 - hw * 1.35, top + 20, 960 + hw * 1.35, top + 75), fill=c, outline=OUTLINE, width=sw)
            for xx, yy in ((935, top - 60), (985, top - 170), (960, top - 10)):
                d.regular_polygon((P.x(xx), P.y(yy), P.l(16)), 5, fill=acc)
        elif hat == "chef":
            d.rectangle(P.box(960 - hw * 0.75, top - 70, 960 + hw * 0.75, top + 45), fill=c, outline=OUTLINE, width=sw)
            for xx, yy, r in ((870, top - 100, 75), (1050, top - 100, 75), (960, top - 150, 90)):
                d.ellipse(P.box(xx - r, yy - r, xx + r, yy + r), fill=c, outline=OUTLINE, width=sw)
            d.rectangle(P.box(960 - hw * 0.74, top - 60, 960 + hw * 0.74, top + 44), fill=c)
            d.line(P.pts(960 - hw * 0.75, top + 45, 960 + hw * 0.75, top + 45), fill=OUTLINE, width=sw)

        if s["hat_text"] and hat != "none":
            from pipeline.captions import load_font
            text = str(s["hat_text"])
            lines = text.split("\n") if "\n" in text else [text]
            size = P.l(54 if len(lines) == 1 else 44)
            font = load_font(size)
            ty = {"beanie": top + hw * 0.05, "cap": top + hw * 0.15, "tophat": top - 110,
                  "cowboy": top - 50, "chef": top - 20}.get(hat, top)
            for i, line in enumerate(lines):
                d.text(P.p(960, ty + (i - (len(lines) - 1) / 2) * 50), line, font=font, anchor="mm",
                       fill=rgb(s["hat_text_color"]), stroke_width=P.l(2), stroke_fill=shade(c, 0.6))

    # ------------------------------------------------------------- eyes
    def eyes(self, blink=False, scale=1.0, squint=False, gaze=0):
        """gaze: -1 looks to the viewer's left, +1 to the right (pupils and shines shift)."""
        P, g = self.P, self.g
        img = P.new()
        d = ImageDraw.Draw(img)
        sw = self.stroke()
        rx, ry = g["erx"] * scale, g["ery"] * scale
        for side in (-1, 1):
            ex, ey = 960 + side * g["eye_dx"], g["eye_y"]
            st = self.eye_style
            if squint and st != "robot":  # laughing: eyes squeezed shut, curved up
                k = 0.75 if st != "alien" else 0.9
                d.arc(P.box(ex - rx * k, ey - ry * 0.35, ex + rx * k, ey + ry * 0.75), 200, 340, fill=OUTLINE, width=P.l(9))
                for t in (-1, 1):  # little crease at the outer corner
                    if t == side:
                        x0 = ex + side * rx * k * 0.92
                        d.line(P.pts(x0, ey + ry * 0.05, x0 + side * 16, ey + ry * 0.3), fill=OUTLINE, width=P.l(5))
                continue
            if st == "alien":
                if blink:
                    self._almond(img, ex, ey, rx * 0.97, ry * 0.52, side * 28, shade(self.skin, 0.85))
                else:
                    self._almond(img, ex, ey, rx, ry, side * 28, (15, 15, 20))
                    if self.s["style"] != "flat":  # glassy depth: faint lower reflection
                        self._almond(img, ex + side * 6, ey + ry * 0.35, rx * 0.62, ry * 0.32, side * 28, (44, 46, 60), outline=False)
                    sx = ex - 21 + side * 10 + gaze * rx * 0.45
                    d.ellipse(P.box(sx - 9, ey - 22, sx + 9, ey - 6), fill=WHITE)
                    if self.s["style"] != "flat":
                        d.ellipse(P.box(ex + 14 + side * 6, ey + 6, ex + 22 + side * 6, ey + 13), fill=(200, 205, 215))
            elif st == "robot":
                if blink:
                    d.line(P.pts(ex - rx, ey, ex + rx, ey), fill=rgb(self.s["eye_color"]), width=P.l(8))
                else:
                    d.rounded_rectangle(P.box(ex - rx, ey - ry, ex + rx, ey + ry), radius=P.l(12), fill=(20, 25, 30), outline=OUTLINE, width=sw)
                    glow = rgb(self.s["eye_color"])
                    d.rounded_rectangle(P.box(ex - rx * 0.7, ey - ry * 0.55, ex + rx * 0.7, ey + ry * 0.55), radius=P.l(8), fill=glow)
            elif st == "dot":
                if blink:
                    d.arc(P.box(ex - rx * 0.6, ey - ry * 0.4, ex + rx * 0.6, ey + ry * 0.4), 10, 170, fill=OUTLINE, width=P.l(7))
                else:
                    gx_ = gaze * rx * 0.25
                    d.ellipse(P.box(ex + gx_ - rx * 0.42, ey - ry * 0.55, ex + gx_ + rx * 0.42, ey + ry * 0.55), fill=(20, 20, 25))
                    d.ellipse(P.box(ex + gx_ - rx * 0.2, ey - ry * 0.4, ex + gx_, ey - ry * 0.15), fill=WHITE)
            else:  # round
                if blink:
                    d.arc(P.box(ex - rx, ey - ry * 0.55, ex + rx, ey + ry * 0.55), 10, 170, fill=OUTLINE, width=P.l(8))
                else:
                    d.ellipse(P.box(ex - rx, ey - ry, ex + rx, ey + ry), fill=WHITE, outline=OUTLINE, width=sw)
                    ic = rgb(self.s["eye_color"])
                    ex0, ex = ex, ex + gaze * rx * 0.34   # pupils follow the gaze; whites stay put
                    d.ellipse(P.box(ex - rx * 0.55, ey - ry * 0.48, ex + rx * 0.55, ey + ry * 0.48), fill=ic)
                    d.ellipse(P.box(ex - rx * 0.3, ey - ry * 0.26, ex + rx * 0.3, ey + ry * 0.26), fill=(15, 15, 20))
                    if self.s["lashes"]:
                        for k_ in range(3):
                            a = math.radians(205 + k_ * 22) if side < 0 else math.radians(335 - k_ * 22)
                            x1_, y1_ = ex0 + math.cos(a) * rx, ey + math.sin(a) * ry
                            d.line(P.pts(x1_, y1_, x1_ + math.cos(a) * 18, y1_ + math.sin(a) * 18 - 4), fill=OUTLINE, width=P.l(5))
                    if self.s["style"] != "flat":
                        d.ellipse(P.box(ex - rx * 0.55, ey - ry * 0.48, ex + rx * 0.55, ey + ry * 0.48), outline=shade(ic, 0.6), width=P.l(3))
                    d.ellipse(P.box(ex - rx * 0.28, ey - ry * 0.38, ex - rx * 0.02, ey - ry * 0.12), fill=WHITE)
                    if self.s["style"] != "flat":
                        d.ellipse(P.box(ex + rx * 0.12, ey + ry * 0.1, ex + rx * 0.26, ey + ry * 0.24), fill=WHITE)
                    ex = ex0
                    if self.s.get("eye_shape") == "sleepy":  # heavy upper lid, always
                        lid = P.new()
                        dl_ = ImageDraw.Draw(lid)
                        dl_.rectangle(P.box(ex - rx - 6, ey - ry - 6, ex + rx + 6, ey - ry * 0.02), fill=self.face_c)
                        clip = P.new()
                        ImageDraw.Draw(clip).ellipse(P.box(ex - rx - 2, ey - ry - 2, ex + rx + 2, ey + ry + 2), fill=WHITE)
                        lid.putalpha(ImageChops.multiply(lid.getchannel("A"), clip.getchannel("A")))
                        img.alpha_composite(lid)
                        d.arc(P.box(ex - rx, ey - ry, ex + rx, ey + ry), 180, 360, fill=OUTLINE, width=sw)
                        d.line(P.pts(ex - rx * 0.99, ey - ry * 0.02, ex + rx * 0.99, ey - ry * 0.02), fill=OUTLINE, width=sw)
        return img

    def _almond(self, img, ex, ey, rx, ry, angle, fill, outline=True):
        P = self.P
        prx, pry = rx * P.k, ry * P.k
        pad = int(max(prx, pry) * 1.4)
        tile = Image.new("RGBA", (pad * 2, pad * 2), (0, 0, 0, 0))
        ImageDraw.Draw(tile).ellipse([pad - prx, pad - pry, pad + prx, pad + pry], fill=fill,
                                     outline=OUTLINE if outline else None, width=self.stroke() if outline else 0)
        tile = tile.rotate(angle, resample=Image.BICUBIC)
        img.alpha_composite(tile, (int(P.x(ex) - pad), int(P.y(ey) - pad)))

    # ------------------------------------------------------------- brows / lids / glasses
    def head_mask(self):
        """Alpha mask of the bare head, used to keep eyelids inside the face."""
        img = self.P.new()
        saved, self.skin = self.skin, (255, 255, 255)
        self._head(ImageDraw.Draw(img))
        self.skin = saved
        return img.getchannel("A")

    def brows(self, mood):
        P, g = self.P, self.g
        img = P.new()
        lids = P.new()
        dl = ImageDraw.Draw(lids)
        d = ImageDraw.Draw(img)
        rx, ry = g["erx"], g["ery"]
        lid_ok = self.eye_style in ("round", "alien", "dot") and self.s["glasses"] != "shades"
        for side in (-1, 1):
            ex, ey = 960 + side * g["eye_dx"], g["eye_y"]
            inner, outer = ex - side * rx * 1.25, ex + side * rx * 1.25
            if lid_ok and mood in ("sleepy", "smug"):  # heavy flat lids, half closed
                yl = ey - ry * (0.05 if mood == "sleepy" else 0.3)
                dl.rectangle(P.box(min(inner, outer), ey - ry * 1.6, max(inner, outer), yl), fill=self.face_c)
                dl.line(P.pts(inner, yl, outer, yl), fill=OUTLINE, width=self.stroke())
            if lid_ok and mood == "disgusted":  # squint from below
                b = P.box(ex - rx * 1.15, ey + ry * 0.15, ex + rx * 1.15, ey + ry * 2.0)
                dl.ellipse(b, fill=self.face_c)
                dl.arc(b, 205, 335, fill=OUTLINE, width=self.stroke())
            if lid_ok and mood in ("angry", "sad"):
                hi_inner = mood == "sad"
                yi = ey - ry * (0.95 if hi_inner else 0.1)
                yo = ey - ry * (0.1 if hi_inner else 0.95)
                dl.polygon(P.pts(inner, ey - ry * 1.6, outer, ey - ry * 1.6, outer, yo, inner, yi), fill=self.face_c)
                dl.line(P.pts(inner, yi, outer, yo), fill=OUTLINE, width=self.stroke())
            if lid_ok and mood == "happy":
                b = P.box(ex - rx * 1.15, ey + ry * 0.3, ex + rx * 1.15, ey + ry * 2.1)
                dl.ellipse(b, fill=self.face_c)
                dl.arc(b, 205, 335, fill=OUTLINE, width=self.stroke())

            if mood in ("neutral", "sleepy") and not self.neutral_brows:
                continue
            by = ey - ry - (22 if self.eye_style == "round" else 30 if self.eye_style == "alien" else 26)
            yi, yo = {
                "neutral": (by, by - 4), "happy": (by - 10, by - 6), "surprised": (by - 24, by - 20),
                "angry": (by + 26, by - 10), "sad": (by - 20, by + 10),
                "scared": (by - 30, by - 14), "sleepy": (by + 6, by + 8), "disgusted": (by + 16, by - 2),
                "laugh": (by - 18, by - 8),
                # one-sided moods: (this side's inner, outer) depends on the side
                "smug": (by - 28, by - 34) if side > 0 else (by + 8, by + 6),
                "confused": (by - 38, by - 30) if side > 0 else (by + 20, by + 10),
            }[mood]
            bi, bo = ex - side * rx * 0.15, ex + side * rx * 1.05
            w = P.l((12 if self.eye_style != "alien" else 11) * float(self.s["brow_size"]))
            arched = self.s.get("brow_shape") == "arched" and mood not in ("angry", "disgusted")
            if (arched or mood in ("happy", "surprised", "scared", "smug", "confused", "laugh")) and not (mood not in ("happy", "surprised", "laugh") and yi > by and not arched):
                mid = (yi + yo) / 2 - 14
                pts = []
                for t in [i / 8 for i in range(9)]:
                    xx = bi + (bo - bi) * t
                    yy = (1 - t) ** 2 * yi + 2 * (1 - t) * t * mid + t ** 2 * yo
                    pts.append(P.p(xx, yy))
                d.line(pts, fill=self.brow_c, width=w, joint="curve")
                ends = (pts[0], pts[-1])
            else:
                ends = (P.p(bi, yi), P.p(bo, yo))
                d.line(list(ends), fill=self.brow_c, width=w)
            for (px, py) in ends:
                d.ellipse([px - w / 2, py - w / 2, px + w / 2, py + w / 2], fill=self.brow_c)
            if side > 0:
                inner_ends = ends
            else:
                inner_ends_l = ends
        if self.s.get("brow_shape") == "unibrow" and img.getbbox():
            # join the two inner ends with a slightly sagging bridge
            (lx, ly), (rx_, ry_) = inner_ends_l[0], inner_ends[0]
            w = P.l(12 * float(self.s["brow_size"]))
            mid = ((lx + rx_) / 2, (ly + ry_) / 2 + w * 0.6)
            d.line([(lx, ly), mid, (rx_, ry_)], fill=self.brow_c, width=int(w * 0.8), joint="curve")
        if mood == "laugh" and self.eye_style != "robot":
            # happy tears at the outer corners
            for side in (-1, 1):
                ex, ey = 960 + side * g["eye_dx"], g["eye_y"]
                tx, ty = ex + side * rx * 1.05, ey + ry * 0.55
                d.polygon(P.pts(tx, ty - 16, tx - 11, ty + 6, tx + 11, ty + 6), fill=(150, 205, 245))
                d.ellipse(P.box(tx - 11, ty - 4, tx + 11, ty + 17), fill=(150, 205, 245), outline=(80, 140, 200), width=P.l(3))
                d.ellipse(P.box(tx - 5, ty + 1, tx + 1, ty + 7), fill=WHITE)
        if self.s["hat"] != "none" and img.getbbox():
            # brows go under a hat brim, not on top of it
            hat = P.new()
            self._hat(ImageDraw.Draw(hat))
            keep = Image.eval(hat.getchannel("A"), lambda v: 255 - v)
            img.putalpha(Image.composite(img.getchannel("A"), Image.new("L", img.size, 0), keep))
        if lids.getbbox():
            # Clip lids to the area around each eye, inside the head, so they never
            # cover snouts, cheeks, hair or background.
            zone = Image.new("L", lids.size, 0)
            dz = ImageDraw.Draw(zone)
            zx, zy = {"dot": (0.62, 0.85), "alien": (1.3, 1.9)}.get(self.eye_style, (1.25, 1.3))
            for side in (-1, 1):
                ex, ey = 960 + side * g["eye_dx"], g["eye_y"]
                dz.ellipse(P.box(ex - rx * zx, ey - ry * zy, ex + rx * zx, ey + ry * zy), fill=255)
            zone = Image.composite(zone, Image.new("L", zone.size, 0), self.head_mask())
            a = lids.getchannel("A")
            lids.putalpha(Image.composite(a, Image.new("L", a.size, 0), zone))
            lids.alpha_composite(img)
            img = lids
        if mood in ("happy", "laugh") and s_blush(self):
            # emotion-driven blush: soft pink on the cheeks, only in this mood
            bl = P.new()
            db = ImageDraw.Draw(bl)
            cy = g["eye_y"] + (80 if self.head != "alien" else 85)
            for side in (-1, 1):
                cx = 960 + side * (g["eye_dx"] + (40 if self.head != "alien" else 35))
                db.ellipse(P.box(cx - 34, cy - 20, cx + 34, cy + 20), fill=255)
            a = bl.getchannel("A") if False else bl.split()[0]
            a = a.filter(ImageFilter.GaussianBlur(self.L(10))).point(lambda v: int(v * (0.55 if self.head == "alien" else 0.7)))
            a = ImageChops.multiply(a, self.head_mask())
            pink = Image.new("RGBA", bl.size, (255, 135, 140, 0))
            pink.putalpha(a)
            pink.alpha_composite(img)
            img = pink
        self._glasses(ImageDraw.Draw(img))
        return img

    def _glasses(self, d):
        P, g, s = self.P, self.g, self.s
        if s["glasses"] == "none":
            return
        c = rgb(s["glasses_color"])
        rx, ry = g["erx"] * 1.35, max(g["ery"], g["erx"] * 0.8) * 1.25
        for side in (-1, 1):
            ex, ey = 960 + side * g["eye_dx"], g["eye_y"]
            box = P.box(ex - rx, ey - ry, ex + rx, ey + ry)
            if s["glasses"] == "shades":
                d.rounded_rectangle(box, radius=P.l(22), fill=(25, 25, 30), outline=c, width=P.l(6))
                d.line(P.pts(ex - rx * 0.5, ey - ry * 0.5, ex - rx * 0.1, ey - ry * 0.1), fill=(90, 90, 100), width=P.l(5))
            else:
                d.ellipse(box, outline=c, width=P.l(7))
            if s["style"] != "flat":  # glint
                d.line(P.pts(ex - rx * 0.55, ey - ry * 0.15, ex - rx * 0.15, ey - ry * 0.55), fill=(255, 255, 255, 170), width=P.l(7))
                d.line(P.pts(ex - rx * 0.25, ey + ry * 0.05, ex + rx * 0.05, ey - ry * 0.25), fill=(255, 255, 255, 120), width=P.l(4))
        d.line(P.pts(960 - g["eye_dx"] + rx, g["eye_y"] - 5, 960 + g["eye_dx"] - rx, g["eye_y"] - 5), fill=c, width=P.l(7))

    # ------------------------------------------------------------- mouths
    def _teeth_style(self, d, x0, x1, y0, y1, top=True):
        """Tooth details on a band of teeth (x0..x1, y0..y1) in design units."""
        P, st = self.P, self.s.get("teeth", "normal")
        if y1 - y0 < 5 or st == "normal":
            return
        cx, tw = (x0 + x1) / 2, max(8.0, (x1 - x0) / 7)
        if top and st == "gap":
            d.rectangle(P.box(cx - tw * 0.16, y0, cx + tw * 0.16, y1), fill=MOUTH_IN)
        elif top and st == "gold":
            d.rectangle(P.box(cx + tw * 0.6, y0, cx + tw * 1.55, y1), fill=(232, 190, 60))
            d.line(P.pts(cx + tw * 0.75, y0 + 2, cx + tw * 0.75, y1 - 1), fill=(255, 240, 170), width=P.l(3))
        elif top and st == "missing":
            d.rectangle(P.box(cx - tw * 1.5, y0, cx - tw * 0.55, y1), fill=MOUTH_IN)
        elif st == "braces":
            ym = (y0 + y1) / 2
            d.line(P.pts(x0 + 3, ym, x1 - 3, ym), fill=(150, 155, 165), width=P.l(4))
            n = 5
            for i in range(n):
                bx = x0 + (x1 - x0) * (i + 0.5) / n
                d.rectangle(P.box(bx - 4, ym - 4, bx + 4, ym + 4), fill=(185, 190, 200))
        elif top and st == "buck":
            d.rectangle(P.box(cx - tw * 0.95, y0, cx + tw * 0.95, y1 + 9), fill=TEETH, outline=OUTLINE, width=P.l(3))
            d.line(P.pts(cx, y0, cx, y1 + 9), fill=OUTLINE, width=P.l(3))

    def _closed_mouth(self, d, cx, my, hw):
        """Closed mouth line in the chosen rest shape (A and X)."""
        P, st = self.P, self.s.get("rest_mouth", "smile")
        w = P.l(7)
        if st == "flat":
            d.line(P.pts(cx - hw * 0.9, my - 4, cx + hw * 0.9, my - 4), fill=OUTLINE, width=w)
        elif st == "frown":
            d.arc(P.box(cx - hw, my - 4, cx + hw, my + 30), 200, 340, fill=OUTLINE, width=w)
        elif st == "smirk":
            pts = []
            for i in range(11):
                t = i / 10
                x = cx - hw * 0.85 + hw * 1.95 * t
                y = my - 4 + 6 * math.sin(math.pi * t) - 20 * t ** 2.2
                pts += [x, y]
            d.line(P.pts(*pts), fill=OUTLINE, width=w, joint="curve")
            d.line(P.pts(cx + hw * 1.1, my - 24, cx + hw * 1.22, my - 12), fill=OUTLINE, width=P.l(5))  # dimple
        else:
            d.arc(P.box(cx - hw, my - 22, cx + hw, my + 10), 20, 160, fill=OUTLINE, width=w)
        if self.s.get("teeth") == "buck":  # overbite shows even with the mouth closed
            tw = max(8.0, hw * 2 / 7)
            d.rectangle(P.box(cx - tw * 0.95, my - 2, cx + tw * 0.95, my + 12), fill=TEETH, outline=OUTLINE, width=P.l(3))
            d.line(P.pts(cx, my - 2, cx, my + 12), fill=OUTLINE, width=P.l(3))

    def _d_mouth(self, img, cx, top, bottom, hw, teeth_bot=False, tongue=True):
        """Laughing mouth: flat top, round bottom (a 'D' on its side)."""
        P = self.P
        sw = self.stroke()
        box = P.box(cx - hw, top - (bottom - top), cx + hw, bottom)
        shape = P.new()
        ds = ImageDraw.Draw(shape)
        ds.chord(box, 0, 180, fill=MOUTH_IN)
        h = bottom - top
        ds.rectangle(P.box(cx - hw, top, cx + hw, top + h * 0.3), fill=TEETH)
        x0, x1 = cx - hw * 0.92, cx + hw * 0.92
        self._teeth_style(ds, x0, x1, top, top + h * 0.3, top=True)
        if teeth_bot:
            ds.rectangle(P.box(cx - hw, bottom - h * 0.28, cx + hw, bottom), fill=TEETH)
            self._teeth_style(ds, x0, x1, bottom - h * 0.28, bottom, top=False)
        if tongue:
            ds.ellipse(P.box(cx - hw * 0.5, top + h * 0.55, cx + hw * 0.5, bottom + h * 0.45), fill=TONGUE)
        clip = P.new()
        ImageDraw.Draw(clip).chord(box, 0, 180, fill=WHITE)
        shape.putalpha(ImageChops.multiply(shape.getchannel("A"), clip.getchannel("A")))
        img.alpha_composite(shape)
        d = ImageDraw.Draw(img)
        d.chord(box, 0, 180, outline=OUTLINE, width=sw)

    def mouth(self, wf, hf, teeth_top=False, teeth_bot=False, tongue=False, round_=False, lip_bite=False, laugh=0):
        P, g = self.P, self.g
        img = P.new()
        d = ImageDraw.Draw(img)
        sw = self.stroke()
        cx, my, mw = 960, g["mouth_y"], g["mouth_w"]
        hw, hh = mw * wf, mw * hf
        full = self.s.get("lips") == "full"
        if laugh:
            top = my - 22
            bottom = my + mw * (1.45 if laugh == 2 else 0.62)
            if full:
                d.chord(P.box(cx - hw - 9, top - (bottom - top) - 9, cx + hw + 9, bottom + 11), 0, 180, fill=self.lip_fill, outline=OUTLINE, width=sw)
            self._d_mouth(img, cx, top, bottom, hw, teeth_bot=(laugh == 1), tongue=(laugh == 2))
            d = ImageDraw.Draw(img)
        elif hh < 4:
            if full:
                d.ellipse(P.box(cx - hw * 0.8, my - 14, cx + hw * 0.8, my + 12), fill=self.lip_fill, outline=OUTLINE, width=P.l(4))
            self._closed_mouth(d, cx, my, hw)
        else:
            box = P.box(cx - hw, my - hh, cx + hw, my + hh)
            if full:
                d.rounded_rectangle(P.box(cx - hw - 9, my - hh - 9, cx + hw + 9, my + hh + 11),
                                    radius=(min(hw, hh) + 9) * P.k, fill=self.lip_fill, outline=OUTLINE, width=sw)
            if round_:
                d.ellipse(box, fill=MOUTH_IN, outline=self.lip if not full else OUTLINE, width=P.l(7))
            else:
                d.rounded_rectangle(box, radius=min(hw, hh) * P.k, fill=MOUTH_IN, outline=OUTLINE, width=sw)
            if teeth_top:
                y0, y1 = my - hh + 3, max(my - hh + 6, my - hh + hh * 0.42)
                d.rectangle(P.box(cx - hw * 0.72, y0, cx + hw * 0.72, y1), fill=TEETH)
                self._teeth_style(d, cx - hw * 0.72, cx + hw * 0.72, y0, y1, top=True)
            if teeth_bot:
                y0, y1 = min(my + hh - 6, my + hh - hh * 0.38), my + hh - 3
                d.rectangle(P.box(cx - hw * 0.68, y0, cx + hw * 0.68, y1), fill=TEETH)
                self._teeth_style(d, cx - hw * 0.68, cx + hw * 0.68, y0, y1, top=False)
            if tongue:
                d.ellipse(P.box(cx - hw * 0.5, my - hh * 0.15, cx + hw * 0.5, my + hh * 0.9), fill=TONGUE)
            if lip_bite:
                d.rectangle(P.box(cx - hw * 0.8, my - hh + 3, cx + hw * 0.8, my + hh * 0.1), fill=TEETH)
                d.line(P.pts(cx - hw, my + hh * 0.25, cx + hw, my + hh * 0.25), fill=self.lip, width=P.l(7))
        fh = self.s["facial_hair"]
        top_lip = my - max(hh, 4) - 6 if not laugh else my - 30
        if fh in ("mustache", "full", "boxed"):
            # two soft wings just above the top lip, a little wider than the mouth
            mt = top_lip - 18
            for side in (-1, 1):
                pts = [960 + side * 4, mt + 2, 960 + side * mw * 0.7, mt - 8, 960 + side * mw * 1.35, mt + 8,
                       960 + side * mw * 1.25, mt + 22, 960 + side * mw * 0.6, mt + 18, 960 + side * 4, mt + 20]
                d.polygon(P.pts(*pts), fill=self.beard_c, outline=OUTLINE, width=max(1, sw // 2))
        elif fh in ("thin_mustache", "van_dyke"):
            mt = top_lip - 14
            for side in (-1, 1):
                d.line(P.pts(960 + side * 6, mt, 960 + side * mw * 0.6, mt - 4, 960 + side * mw * 1.15, mt + 6),
                       fill=self.beard_c, width=P.l(9), joint="curve")
        return img

    JAW_HAIR = ("stubble", "goatee", "van_dyke", "chinstrap", "boxed", "beard", "full")

    def _facial_hair(self, head):
        """Beards that follow the actual head shape (any face, round included): the hair area is
        the head silhouette below a cheek line, so it can never stick out past the jaw like a block.
            stubble   : the whole jaw area, faint and speckled
            goatee    : chin only (van_dyke = goatee + thin mustache)
            chinstrap : a band along the jaw edge
            boxed     : short trimmed beard on cheeks and chin (+ mustache)
            beard/full: fuller beard; beard_size > 1 grows it below the chin"""
        P, g, s = self.P, self.g, self.s
        fh, bs = s["facial_hair"], float(s["beard_size"])
        mask = self.head_mask()
        my, mw, ey = g["mouth_y"], g["mouth_w"], g["eye_y"]
        hw = g["hw"] * (self.face[0] if self.head == "round" else 0.6)
        chin = self.chin_y() if self.head == "round" else 665

        def region(side_y, mid_y, below=0.0, p=2.6):
            """Head area under a curve from (±hw, side_y) to (0, mid_y), optionally grown below the chin."""
            r = P.new()
            dr = ImageDraw.Draw(r)
            pts = [960 - hw * 1.3, side_y]
            for i in range(21):
                t = i / 20
                x = 960 - hw * 1.3 + t * hw * 2.6
                y = mid_y + (side_y - mid_y) * min(1.0, abs(x - 960) / (hw * 1.0)) ** p   # low in the middle, rising to the sideburns
                pts += [x, y]
            pts += [960 + hw * 1.3, chin + 400, 960 - hw * 1.3, chin + 400]
            dr.polygon(P.pts(*pts), fill=WHITE)
            a = ImageChops.multiply(r.getchannel("A"), mask)
            if below > 0:  # beard hanging past the chin
                ext = P.new()
                ImageDraw.Draw(ext).ellipse(P.box(960 - hw * 0.78, chin - 120, 960 + hw * 0.78, chin + below), fill=WHITE)
                a = ImageChops.lighter(a, ext.getchannel("A"))
            return a

        if fh == "stubble":
            a = region(ey + 55, my - 52, p=2.0).filter(ImageFilter.GaussianBlur(self.L(10))).point(lambda v: int(v * 0.42))
            col = mix(self.beard_c, self.skin, 0.25)
        elif fh in ("goatee", "van_dyke"):
            r = P.new()
            ImageDraw.Draw(r).ellipse(P.box(960 - mw * 1.05, my + 18, 960 + mw * 1.05, chin + 30 + 30 * (bs - 1)), fill=WHITE)
            a = ImageChops.multiply(r.getchannel("A"), mask) if bs <= 1.05 else r.getchannel("A")
            col = self.beard_c
        elif fh == "chinstrap":
            full = region(ey + 30, chin - 30)
            inner = mask.filter(ImageFilter.MinFilter(self.L(34) | 1))
            a = ImageChops.subtract(full, inner)
            col = self.beard_c
        elif fh == "boxed":
            a = region(ey + 45, my + 14)
            col = self.beard_c
        else:  # beard / full
            a = region(ey + 25, my + 4, below=max(0.0, (bs - 1.0)) * 260)
            col = self.beard_c
        layer = Image.new("RGBA", head.size, col + (0,))
        layer.putalpha(a)
        if fh == "stubble":  # speckle so it reads as stubble, not a shadow
            dots = P.new()
            dd = ImageDraw.Draw(dots)
            rng = random.Random(9)
            for _ in range(900):
                x, y = 960 + rng.uniform(-hw, hw), rng.uniform(ey + 40, chin + 10)
                dd.ellipse(P.box(x - 2.2, y - 2.2, x + 2.2, y + 2.2), fill=shade(self.hair_c, 0.8) + (150,))
            dots.putalpha(ImageChops.multiply(dots.getchannel("A"), a.point(lambda v: 255 if v > 20 else 0)))
            layer.alpha_composite(dots)
        else:  # outline + a little texture
            edge = ImageChops.subtract(a.filter(ImageFilter.MaxFilter(self.L(5) | 1)), a)
            ol = Image.new("RGBA", head.size, OUTLINE + (0,))
            ol.putalpha(edge)
            tex = P.new()
            dt = ImageDraw.Draw(tex)
            rng = random.Random(5)
            hl = mix(self.hair_c, WHITE, 0.18) if sum(self.hair_c) < 300 else shade(self.hair_c, 0.85)
            for _ in range(70):
                x, y = 960 + rng.uniform(-hw, hw), rng.uniform(ey + 40, chin + 200)
                dt.arc(P.box(x - 14, y - 9, x + 14, y + 9), 20, 160, fill=hl, width=P.l(3))
            tex.putalpha(ImageChops.multiply(tex.getchannel("A"), a))
            layer.alpha_composite(tex)
            head = head.copy()
            head.alpha_composite(ol)
        out = head.copy()
        out.alpha_composite(layer)
        return out

    MOUTHS = {
        "A": dict(wf=0.9, hf=0.0), "B": dict(wf=0.95, hf=0.24, teeth_top=True, teeth_bot=True),
        "C": dict(wf=0.9, hf=0.45, teeth_top=True), "D": dict(wf=1.0, hf=0.8, teeth_top=True, tongue=True),
        "E": dict(wf=0.65, hf=0.55, round_=True), "F": dict(wf=0.36, hf=0.36, round_=True),
        "G": dict(wf=0.85, hf=0.32, lip_bite=True), "H": dict(wf=0.85, hf=0.55, tongue=True, teeth_top=True),
        "X": dict(wf=0.75, hf=0.0),
        "K": dict(wf=1.4, hf=0.4, laugh=1),   # laughing between bursts: big toothy grin
        "L": dict(wf=1.5, hf=0.9, laugh=2),   # laughing out loud: wide open
    }

    # ------------------------------------------------------------- foreground
    def foreground(self):
        """Things in front of the character: a podium, and the front row of a rally crowd."""
        s, P = self.s, self.P
        layers = []
        if s["background"] == "rally":
            layers.append(crowd_front(self.W, self.H))
        if s["podium"]:
            img = P.new()
            d = ImageDraw.Draw(img)
            sw = self.stroke()
            pc = rgb(s["podium_color"])
            if s["podium_style"] == "table":
                top = rgb(s["podium_color"]) if s["podium_color"] != DEFAULTS["podium_color"] else (165, 168, 170)
                d.rectangle(P.box(140, 860, 1780, 900), fill=top, outline=OUTLINE, width=sw)
                d.rectangle(P.box(160, 900, 1760, 925), fill=shade(top, 0.75), outline=OUTLINE, width=max(1, sw // 2))
                for lx in (220, 1700):
                    d.rectangle(P.box(lx - 12, 925, lx + 12, 1100), fill=shade(top, 0.6), outline=OUTLINE, width=max(1, sw // 2))
                # manila folder + papers on the left, paper cup and phone on the right
                d.polygon(P.pts(380, 862, 640, 862, 660, 880, 360, 880), fill=(222, 196, 140), outline=OUTLINE, width=max(1, sw // 2))
                d.polygon(P.pts(420, 858, 610, 858, 620, 866, 410, 866), fill=(245, 245, 240))
                d.rectangle(P.box(1640, 800, 1680, 862), fill=(235, 225, 205), outline=OUTLINE, width=max(1, sw // 2))
                d.rectangle(P.box(1640, 815, 1680, 832), fill=(150, 110, 70))
                d.rectangle(P.box(1500, 852, 1580, 862), fill=(30, 30, 34))
            elif s["podium_style"] == "briefing":
                wood = rgb(s["podium_color"]) if s["podium_color"] != DEFAULTS["podium_color"] else (120, 78, 46)
                d.polygon(P.pts(715, 1100, 735, 905, 1185, 905, 1205, 1100), fill=wood, outline=OUTLINE, width=sw)
                for xx in (790, 1130):  # panel grooves
                    d.line(P.pts(xx, 925, xx + (8 if xx > 960 else -8), 1090), fill=shade(wood, 0.75), width=P.l(4))
                d.rectangle(P.box(700, 878, 1220, 908), fill=shade(wood, 1.15), outline=OUTLINE, width=sw)
                # plain round emblem: gold ring, blue field, ring of white dots (no seal, no text)
                d.ellipse(P.box(905, 945, 1015, 1055), fill=(200, 165, 70), outline=OUTLINE, width=max(1, sw // 2))
                d.ellipse(P.box(915, 955, 1005, 1045), fill=(30, 50, 110))
                for j in range(12):
                    a = 2 * math.pi * j / 12
                    cx_, cy_ = 960 + math.cos(a) * 33, 1000 + math.sin(a) * 33
                    d.ellipse(P.box(cx_ - 3.5, cy_ - 3.5, cx_ + 3.5, cy_ + 3.5), fill=WHITE)
                for side in (-1, 1):  # two thin gooseneck mics angled toward the speaker
                    bx_ = 960 + side * 70
                    d.line(P.pts(bx_, 880, bx_ + side * 6, 820, bx_ - side * 28, 760), fill=(45, 45, 48), width=P.l(5), joint="curve")
                    d.rounded_rectangle(P.box(bx_ - side * 28 - 8, 738, bx_ - side * 28 + 8, 766), radius=P.l(7), fill=(30, 30, 32))
            elif s["podium_style"] == "press":
                # dark podium crowded with news mics (plain colored flags, no logos)
                d.polygon(P.pts(700, 1100, 725, 905, 1195, 905, 1220, 1100), fill=pc, outline=OUTLINE, width=sw)
                d.line(P.pts(725, 912, 1195, 912), fill=shade(pc, 1.6), width=P.l(6))
                d.rectangle(P.box(690, 875, 1230, 905), fill=mix(pc, WHITE, 0.3), outline=OUTLINE, width=sw)
                flags = [(200, 40, 45), (245, 200, 40), (40, 80, 170), (240, 240, 240), (60, 150, 80), (230, 120, 40), (120, 60, 150)]
                heads = [(850, 735), (895, 700), (935, 728), (980, 695), (1025, 722), (1068, 708), (915, 770)]
                for hx, hy in heads:
                    d.line(P.pts(960 + (hx - 960) * 0.3, 882, hx, hy + 30), fill=(30, 30, 33), width=P.l(7))
                for (hx, hy), fc in zip(heads, flags):
                    d.rounded_rectangle(P.box(hx - 16, hy - 38, hx + 16, hy + 8), radius=P.l(15), fill=(55, 55, 60), outline=OUTLINE, width=max(1, sw // 2))
                    d.rectangle(P.box(hx - 26, hy + 8, hx + 26, hy + 46), fill=fc, outline=OUTLINE, width=max(1, sw // 2))
            else:
                # gooseneck mic
                d.line(P.pts(985, 885, 1000, 800, 985, 745), fill=(40, 40, 45), width=P.l(6), joint="curve")
                d.rounded_rectangle(P.box(976, 728, 994, 758), radius=P.l(8), fill=(30, 30, 32))
                # podium body + top lip
                d.polygon(P.pts(735, 1100, 760, 900, 1160, 900, 1185, 1100), fill=pc, outline=OUTLINE, width=sw)
                d.rectangle(P.box(720, 875, 1200, 905), fill=shade(pc, 0.85), outline=OUTLINE, width=sw)
                # bunting fan on the front
                for r, col in ((235, (190, 35, 45)), (200, (245, 245, 245)), (160, (190, 35, 45)), (120, (245, 245, 245)), (80, (40, 60, 140))):
                    d.pieslice(P.box(960 - r, 905 - r * 0.55, 960 + r, 905 + r * 0.55), 0, 180, fill=col)
                d.arc(P.box(725, 905 - 235 * 0.55, 1195, 905 + 235 * 0.55), 0, 180, fill=OUTLINE, width=max(1, sw // 2))
                for k in range(5):
                    xx = 960 - 50 + k * 25
                    d.regular_polygon((P.x(xx), P.y(925), P.l(7)), 5, fill=WHITE)
            layers.append(img.resize((self.W, self.H), Image.LANCZOS))
        if not layers:
            return None
        # the podium sits behind the crowd's front row
        out = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
        if s["podium"]:
            out.alpha_composite(layers[-1])
        if s["background"] == "rally":
            out.alpha_composite(layers[0])
        return out

    # ------------------------------------------------------------- build
    def build(self, out: Path):
        out = Path(out)
        self.chain_layer = None
        back, torso, head = self.body_parts()
        self.save(torso, out / "body.png")
        self.save(head, out / "head.png")
        if back is not None:
            self.save(back, out / "head_back.png")
        else:
            (out / "head_back.png").unlink(missing_ok=True)
        import shutil
        shutil.rmtree(out / "arms", ignore_errors=True)
        for pose in self.ARM_POSES:
            if pose == "hold" and self.s["prop"] not in self.HAND_PROPS:
                continue
            self.save(self.arm_pose(pose), out / "arms" / f"{pose}.png")
            for step, frac in self.ARM_STEPS.items():
                self.save(self.arm_pose(pose, frac), out / "arms" / f"{pose}_{step}.png")
        px, py = self.head_pivot()
        meta = {"head_pivot": [round(px, 1), round(py, 1)], "prop": self.s["prop"]}
        chain = getattr(self, "chain_layer", None)
        if chain is not None and chain.getbbox():
            self.save(chain, out / "chain.png")
            cpx, cpy = self.chain_pivot()
            meta["chain_pivot"] = [round(cpx, 1), round(cpy, 1)]
        else:
            (out / "chain.png").unlink(missing_ok=True)
        (out / "rig.json").write_text(json.dumps(meta), encoding="utf-8")
        self.save(self.eyes(False), out / "eyes_open.png")
        self.save(self.eyes(True), out / "eyes_blink.png")
        if self.eye_style != "robot":  # glancing left/right (scenes: listeners look at the speaker)
            self.save(self.eyes(False, gaze=-1), out / "eyes_left.png")
            self.save(self.eyes(False, gaze=1), out / "eyes_right.png")
        neutral = self.brows("neutral")
        bb = neutral.getbbox()
        if bb:
            self.save(neutral, out / "brows.png")
        else:
            (out / "brows.png").unlink(missing_ok=True)
        for shape, kw in self.MOUTHS.items():
            self.save(self.mouth(**kw), out / "mouths" / f"{shape}.png")
        for mood in MOOD_LIST:
            self.save(self.brows(mood), out / "expressions" / mood / "brows.png")
        self.save(self.eyes(False, scale=1.12), out / "expressions" / "surprised" / "eyes_open.png")
        self.save(self.eyes(False, scale=1.2), out / "expressions" / "scared" / "eyes_open.png")
        self.save(self.eyes(False, scale=0.85), out / "expressions" / "disgusted" / "eyes_open.png")
        # closed mouth that fits the mood (between words), unless the character's own rest
        # mouth already says it
        own = self.s.get("rest_mouth", "smile")
        for mood, rest in (("sad", "frown"), ("angry", "flat"), ("scared", "flat"), ("disgusted", "smirk"),
                           ("smug", "smirk"), ("sleepy", "flat"), ("confused", "smirk")):
            self.s["rest_mouth"] = rest if own == "smile" else own
            self.save(self.mouth(**self.MOUTHS["X"]), out / "expressions" / mood / "mouth_rest.png")
        self.s["rest_mouth"] = own
        if self.eye_style != "robot":
            sq = self.eyes(False, squint=True)
            self.save(sq, out / "expressions" / "laugh" / "eyes_open.png")
            self.save(sq, out / "expressions" / "laugh" / "eyes_blink.png")
        bg = background(self.s, self.W, self.H)
        if bg is not None:
            bg.save(out / "background.png")
        else:
            (out / "background.png").unlink(missing_ok=True)
        fg = self.foreground()
        if fg is not None:
            fg.save(out / "foreground.png")
        else:
            (out / "foreground.png").unlink(missing_ok=True)
        (out / "character.json").write_text(json.dumps(self.s, indent=2), encoding="utf-8")
        return out


# ------------------------------------------------------------------ backgrounds

def background(s: dict, W: int, H: int) -> Image.Image | None:
    kind = s["background"]
    if kind in (None, "none"):
        return None
    if Path(str(kind)).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
        bp = Path(kind)
        if not bp.exists() and not bp.is_absolute():  # project-relative, e.g. characters/backgrounds/x.png
            bp = Path(__file__).resolve().parent.parent / bp
        img = Image.open(bp).convert("RGB")
        scale = max(W / img.width, H / img.height)
        img = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
        l, t = (img.width - W) // 2, (img.height - H) // 2
        return img.crop((l, t, l + W, t + H))
    # Draw in a 1920x1080 design space scaled to cover the canvas, then centre-crop
    k = max(W / 1920, H / 1080) * SS
    DW, DH = round(1920 * k), round(1080 * k)
    img = Image.new("RGB", (DW, DH), rgb(s["bg_color"]))
    d = ImageDraw.Draw(img)

    def b(x0, y0, x1, y1):
        return [x0 * k, y0 * k, x1 * k, y1 * k]

    def pts(*v):
        return [(v[i] * k, v[i + 1] * k) for i in range(0, len(v), 2)]

    def lw(v):
        return max(1, int(v * k))

    def vgrad(c1, c2, y0=0, y1=1080):
        for yy in range(int(y0 * k), int(y1 * k)):
            t = (yy - y0 * k) / max(1, (y1 - y0) * k)
            d.line([(0, yy), (DW, yy)], fill=mix(c1, c2, t))

    def flag(fx, top=120, fw=230, fh=130):
        d.line(pts(fx, top, fx, 700), fill=(200, 200, 205), width=lw(8))
        d.ellipse(b(fx - 10, top - 12, fx + 10, top + 8), fill=(220, 200, 90))
        for i in range(13):
            d.rectangle(b(fx + 4, top + 15 + i * fh / 13, fx + 4 + fw, top + 15 + (i + 1) * fh / 13),
                        fill=(190, 35, 45) if i % 2 == 0 else (245, 245, 245))
        d.rectangle(b(fx + 4, top + 15, fx + 4 + fw * 0.42, top + 15 + fh * 7 / 13), fill=(40, 60, 140))
        for r in range(4):
            for c in range(5):
                x0, y0 = fx + 16 + c * 18, top + 25 + r * 15
                d.ellipse(b(x0, y0, x0 + 5, y0 + 5), fill=(255, 255, 255))

    if kind == "ranch":
        vgrad((70, 140, 225), (160, 210, 245), 0, 670)
        d.rectangle(b(0, 670, 1920, 1080), fill=(200, 175, 115))
        for i in range(14):
            d.line(pts(0, 670 + i * 14, 1920, 670 + i * 14), fill=(188, 162, 104), width=lw(3))
        for x in range(0, 1920, 90):
            d.line(pts(x, 648, x, 724), fill=(120, 95, 70), width=lw(4))
        d.line(pts(0, 680, 1920, 680), fill=(120, 95, 70), width=lw(3))
        for tx, tr in ((1580, 70), (330, 55)):
            d.rectangle(b(tx - 8, 620, tx + 8, 680), fill=(90, 65, 45))
            d.ellipse(b(tx - tr * 1.6, 620 - tr * 1.4, tx + tr * 1.6, 640), fill=(70, 110, 60))
        flag(1380)
        d.rectangle(b(0, 0, 1920, 50), fill=(110, 80, 55))
        for px in (120, 1800):
            d.rectangle(b(px - 28, 0, px + 28, 1080), fill=(140, 105, 70), outline=(80, 55, 35), width=lw(3))
        for bx in (300, 760, 1220):
            d.pieslice(b(bx - 110, -60, bx + 110, 150), 0, 180, fill=(190, 35, 45))
            d.pieslice(b(bx - 80, -40, bx + 80, 115), 0, 180, fill=(245, 245, 245))
            d.pieslice(b(bx - 50, -20, bx + 50, 80), 0, 180, fill=(40, 60, 140))
        d.rectangle(b(0, 880, 1920, 1080), fill=(165, 125, 85))
        for yy in range(880, 1080, 34):
            d.line(pts(0, yy, 1920, yy), fill=(120, 88, 58), width=lw(3))
        d.rectangle(b(0, 760, 1920, 780), fill=(150, 112, 75), outline=(80, 55, 35), width=lw(2))
        for x in range(40, 1920, 70):
            d.rectangle(b(x, 780, x + 14, 880), fill=(150, 112, 75), outline=(80, 55, 35), width=lw(1))
    elif kind == "studio":
        c1, c2 = rgb(s["bg_color2"]), rgb(s["bg_color"])
        vgrad(c1, c2)
        for r in range(14, 0, -1):  # soft spotlight
            t = r / 14
            col = mix(mix(c1, WHITE, 0.25), c1, t)
            d.ellipse(b(960 - 700 * t, 420 - 420 * t, 960 + 700 * t, 420 + 420 * t), fill=col)
        d.rectangle(b(0, 900, 1920, 1080), fill=shade(c2, 0.8))
    elif kind == "city":
        vgrad((255, 170, 120), (90, 110, 190), 0, 700)
        rng = random.Random(7)
        for col, hmin, hmax, wmin in (((125, 115, 165), 260, 520, 90), ((70, 70, 110), 160, 380, 110)):
            x = -40
            while x < 1960:
                w = rng.randint(wmin, wmin + 90)
                h = rng.randint(hmin, hmax)
                d.rectangle(b(x, 820 - h, x + w, 1080), fill=col)
                if col[0] < 100:
                    for wy in range(int(820 - h + 20), 800, 38):
                        for wx in range(int(x + 14), int(x + w - 20), 30):
                            if rng.random() < 0.55:
                                d.rectangle(b(wx, wy, wx + 14, wy + 20), fill=(255, 220, 140))
                x += w + rng.randint(4, 20)
        d.rectangle(b(0, 900, 1920, 1080), fill=(45, 45, 60))
    elif kind == "office":
        d.rectangle(b(0, 0, 1920, 1080), fill=(225, 218, 200))
        d.rectangle(b(1300, 150, 1750, 560), fill=(170, 210, 240), outline=(120, 100, 80), width=lw(14))
        d.line(pts(1525, 150, 1525, 560), fill=(120, 100, 80), width=lw(10))
        d.line(pts(1300, 355, 1750, 355), fill=(120, 100, 80), width=lw(10))
        d.rectangle(b(150, 330, 600, 350), fill=(130, 95, 65))
        for i, col in enumerate([(190, 60, 60), (60, 110, 170), (80, 150, 90), (220, 180, 70), (120, 80, 140)]):
            d.rectangle(b(180 + i * 55, 220, 225 + i * 55, 330), fill=col)
        d.ellipse(b(470, 250, 560, 330), fill=(90, 150, 80))
        d.rectangle(b(0, 900, 1920, 1080), fill=(150, 115, 85))
    elif kind == "space":
        vgrad((10, 10, 30), (40, 20, 70))
        rng = random.Random(3)
        for _ in range(260):
            x, y, r = rng.uniform(0, 1920), rng.uniform(0, 1080), rng.choice((1.5, 2, 3))
            d.ellipse(b(x - r, y - r, x + r, y + r), fill=(255, 255, 255))
        d.ellipse(b(1350, 120, 1750, 520), fill=(220, 120, 80))
        d.ellipse(b(1250, 290, 1850, 350), outline=(240, 200, 150), width=lw(8))
        d.ellipse(b(1470, 220, 1560, 290), fill=(200, 100, 70))
    elif kind == "rally":
        d.rectangle(b(0, 0, 1920, 1080), fill=(18, 18, 24))
        # giant flag
        fx0, fx1, fy0, fy1 = 360, 1560, -20, 760
        for i in range(13):
            d.rectangle(b(fx0, fy0 + i * (fy1 - fy0) / 13, fx1, fy0 + (i + 1) * (fy1 - fy0) / 13),
                        fill=(176, 38, 48) if i % 2 == 0 else (236, 236, 236))
        cw, ch = (fx1 - fx0) * 0.4, (fy1 - fy0) * 7 / 13
        d.rectangle(b(fx0, fy0, fx0 + cw, fy0 + ch), fill=(38, 56, 120))
        for r in range(9):
            for c in range(11 if r % 2 == 0 else 10):
                x0 = fx0 + 22 + c * (cw - 40) / 10 + (0 if r % 2 == 0 else (cw - 40) / 20)
                y0 = fy0 + 30 + r * (ch - 50) / 8
                d.regular_polygon((x0 * k, y0 * k, 7 * k), 5, fill=(255, 255, 255))
        for i in range(0, 20):  # soft fabric folds
            x = fx0 + i * (fx1 - fx0) / 20
            d.line(pts(x, fy0, x + 15, fy1), fill=(0, 0, 0), width=lw(1))
        # light trusses
        for tx in (250, 1670):
            d.line(pts(tx - 30, 0, tx - 30, 1080), fill=(120, 120, 128), width=lw(6))
            d.line(pts(tx + 30, 0, tx + 30, 1080), fill=(120, 120, 128), width=lw(6))
            for yy in range(0, 1080, 60):
                d.line(pts(tx - 30, yy, tx + 30, yy + 60), fill=(100, 100, 108), width=lw(3))
        d.line(pts(0, 40, 1920, 40), fill=(120, 120, 128), width=lw(8))
        # stage lights with glow
        for lx, ly in ((130, 70), (1790, 70), (560, 60), (1360, 60)):
            for r in range(10, 0, -1):
                t = r / 10
                d.ellipse(b(lx - 90 * t, ly - 90 * t, lx + 90 * t, ly + 90 * t), fill=mix((18, 18, 24), (255, 250, 230), (1 - t) ** 1.5))
            d.ellipse(b(lx - 26, ly - 26, lx + 26, ly + 26), fill=(255, 255, 245))
        # crowd behind the speaker
        crowd_rows(d, k, rng=random.Random(9), rows=((760, 0.78), (830, 0.86), (900, 0.94), (970, 1.0)))
    elif kind == "field":
        vgrad((120, 165, 215), (215, 228, 235), 0, 560)
        rng = random.Random(8)
        for _ in range(7):  # clouds
            cx, cy = rng.uniform(0, 1920), rng.uniform(40, 260)
            for j in range(5):
                r = rng.uniform(35, 70)
                d.ellipse(b(cx + j * 45 - r, cy - r * 0.6 + rng.uniform(-10, 10), cx + j * 45 + r, cy + r * 0.6), fill=(242, 245, 248))
        for hx, hw_, hc in ((300, 900, (96, 128, 88)), (1300, 1100, (84, 116, 78)), (1800, 700, (100, 132, 92))):
            d.ellipse(b(hx - hw_ / 2, 450, hx + hw_ / 2, 720), fill=hc)  # hills
        for x in range(-20, 1960, 26):  # treeline
            r = rng.uniform(20, 34)
            d.ellipse(b(x - r, 545 - r, x + r, 560 + r * 0.4), fill=rng.choice([(58, 92, 52), (66, 100, 58), (50, 82, 46)]))
        d.rectangle(b(0, 570, 1920, 1080), fill=(118, 92, 66))  # soil
        vx, vy = 960, 560  # vanishing point
        # crop rows: far-to-near, fanning out from the vanishing point
        for row in range(-9, 10):
            if row == 0:
                continue  # the path the character stands in
            for t in [0.05 + 0.06 * i * (1 + i * 0.08) for i in range(14)]:
                if t > 1.15:
                    break
                y = vy + (1080 - vy) * t
                x = vx + row * 150 * t * 1.6
                if -150 < x < 2070:
                    plant(d, k, x, y, 0.15 + t * 1.05, rng)
    elif kind == "rooftop":
        vgrad((150, 190, 230), (214, 224, 232), 0, 620)
        rng = random.Random(12)
        d.rectangle(b(0, 600, 1920, 1080), fill=(150, 145, 138))
        for row, (y0, hmin, hmax, cols) in enumerate((
                (600, 15, 70, [(178, 174, 168), (165, 160, 152), (185, 178, 165)]),
                (640, 20, 80, [(150, 142, 132), (140, 132, 120), (160, 150, 138)]),
                (700, 30, 110, [(125, 118, 110), (110, 104, 98), (138, 128, 116)]))):
            x = -20
            while x < 1960:
                w, h = rng.uniform(40, 120) * (1 + row * 0.4), rng.uniform(hmin, hmax)
                col = rng.choice(cols)
                d.rectangle(b(x, y0 - h, x + w, 1080), fill=col)
                if row == 2:
                    for wy in range(int(y0 - h + 12), 1080, 22):
                        d.line(pts(x + 6, wy, x + w - 6, wy), fill=shade(col, 0.85), width=lw(3))
                x += w + rng.uniform(0, 12)
        for tx, th in ((330, 170), (1540, 140), (1700, 200)):  # a few towers at the horizon
            d.rectangle(b(tx, 600 - th, tx + 55, 620), fill=(150, 152, 158))
        # black smoke plume: many overlapping puffs, rising and spreading to the left
        def plume(x0, y0, rise, drift, width, n, dark):
            for i in range(n):
                t = (i / (n - 1)) ** 0.8
                cx = x0 - t * drift + rng.uniform(-1, 1) * width * (0.3 + t)
                cy = y0 - t * rise + rng.uniform(-30, 30)
                r = width * (0.35 + t * 1.1) * rng.uniform(0.55, 1.0)
                g_ = int(dark + t * 40 + rng.uniform(-14, 14))
                d.ellipse(b(cx - r, cy - r * rng.uniform(0.7, 0.95), cx + r, cy + r * rng.uniform(0.7, 0.95)),
                          fill=(g_, g_, g_ + 3))
        plume(1560, 600, 330, 140, 45, 50, 60)
        plume(1330, 610, 700, 420, 110, 140, 28)
        d.rectangle(b(0, 990, 1920, 1080), fill=(120, 118, 115))  # rooftop ledge
        d.line(pts(0, 990, 1920, 990), fill=(90, 88, 86), width=lw(4))
    elif kind == "checkpoint":
        # Desert checkpoint. Key objects sit near the centre so vertical crops still show them.
        vgrad((172, 196, 220), (232, 226, 212), 0, 560)
        rng = random.Random(14)
        for mx, mw, mh in ((300, 700, 70), (1100, 900, 95), (1700, 600, 60)):
            d.polygon(pts(mx - mw / 2, 560, mx, 560 - mh, mx + mw / 2, 560), fill=(176, 170, 170))
        d.rectangle(b(0, 555, 1920, 1080), fill=(206, 182, 146))
        d.polygon(pts(860, 555, 1060, 555, 1500, 1080, 420, 1080), fill=(190, 170, 140))  # road
        for _ in range(260):  # pebbles and tracks
            x, y = rng.uniform(0, 1920), rng.uniform(570, 1080)
            r = rng.uniform(2, 6) * (0.5 + (y - 560) / 520)
            d.ellipse(b(x - r, y - r * 0.6, x + r, y + r * 0.6), fill=rng.choice([(170, 150, 120), (150, 132, 106), (215, 196, 162)]))
        for px in (700, 1430):  # power poles, with the wire sagging between them
            d.line(pts(px, 250, px, 600), fill=(110, 95, 80), width=lw(9))
            d.line(pts(px - 45, 285, px + 45, 285), fill=(110, 95, 80), width=lw(7))
        wire = [(700 + (1430 - 700) * t / 20, 288 + 40 * math.sin(math.pi * t / 20)) for t in range(21)]
        d.line([(x * k, y * k) for x, y in wire], fill=(70, 65, 60), width=lw(2))
        # guard booth (right of centre)
        d.rectangle(b(1150, 420, 1330, 640), fill=(196, 188, 170), outline=(120, 110, 95), width=lw(4))
        d.rectangle(b(1170, 450, 1310, 530), fill=(120, 150, 170), outline=(90, 85, 75), width=lw(4))
        d.rectangle(b(1135, 400, 1345, 425), fill=(150, 140, 125))
        # distant vehicles
        for vx in (760, 840):
            d.rounded_rectangle(b(vx - 40, 520, vx + 40, 560), radius=int(8 * k), fill=(150, 145, 120))
            d.ellipse(b(vx - 30, 548, vx - 12, 566), fill=(50, 50, 50))
            d.ellipse(b(vx + 12, 548, vx + 30, 566), fill=(50, 50, 50))
        # concrete block and red/white boom barrier across the frame
        d.rectangle(b(560, 610, 700, 700), fill=(190, 186, 178), outline=(130, 125, 118), width=lw(3))
        d.rectangle(b(600, 560, 650, 615), fill=(90, 90, 95))
        for i in range(12):
            x0 = 640 + i * 70
            d.rectangle(b(x0, 572, x0 + 70, 600), fill=(205, 40, 45) if i % 2 == 0 else (245, 245, 245))
        d.rectangle(b(640, 572, 1480, 600), outline=(110, 40, 40), width=lw(2))
    elif kind == "ring":
        vgrad((28, 28, 32), (58, 58, 62), 0, 760)
        rng = random.Random(16)
        for lx in (520, 1400):  # spotlight cones + lamps
            for i in range(8, 0, -1):
                t = i / 8
                col = mix((58, 58, 62), (205, 205, 200), (1 - t) * 0.55)
                d.polygon(pts(lx - 25, 40, lx + 25, 40, lx + 320 * t, 760, lx - 320 * t, 760), fill=col)
            for r in range(8, 0, -1):
                d.ellipse(b(lx - 12 * r, 40 - 12 * r, lx + 12 * r, 40 + 12 * r), fill=mix((40, 40, 44), (255, 255, 245), (9 - r) / 8))
        for _ in range(120):  # dim crowd behind the ropes
            x, y = rng.uniform(0, 1920), rng.uniform(600, 700)
            r = rng.uniform(14, 20)
            g_ = int(rng.uniform(30, 55))
            d.ellipse(b(x - r, y - r, x + r, y + r), fill=(g_, g_, g_ + 4))
            d.rounded_rectangle(b(x - r * 1.5, y + r * 0.8, x + r * 1.5, y + r * 3.5), radius=int(r * k), fill=(g_, g_, g_ + 4))
        d.rectangle(b(0, 735, 1920, 1080), fill=(212, 212, 208))  # mat
        d.rectangle(b(0, 735, 1920, 760), fill=(70, 70, 76))       # apron edge
        for px in (150, 1770):  # corner posts with turnbuckle pads
            d.rectangle(b(px - 22, 440, px + 22, 760), fill=(60, 60, 66))
            for ry in (540, 615, 690):
                d.rounded_rectangle(b(px - 30, ry - 18, px + 30, ry + 18), radius=int(10 * k), fill=(150, 30, 35))
        for ry in (540, 615, 690):  # ropes with a slight sag
            rope = [(150 + (1770 - 150) * t / 30, ry + 18 * math.sin(math.pi * t / 30)) for t in range(31)]
            d.line([(x * k, y * k) for x, y in rope], fill=(25, 25, 28), width=lw(12))
            d.line([(x * k, (y - 3) * k) for x, y in rope], fill=(90, 90, 96), width=lw(3))
    elif kind == "curtain":
        base = rgb(s["bg_color"]) if s["bg_color"] != DEFAULTS["bg_color"] else (36, 62, 170)
        for x in range(0, 1920, 4):  # vertical folds: light/dark bands
            t = (math.sin(x / 1920 * 2 * math.pi * 14) + 1) / 2
            col = mix(shade(base, 0.62), mix(base, WHITE, 0.12), t)
            d.rectangle(b(x, 0, x + 4, 1080), fill=col)
        overlay = Image.new("L", (DW, DH), 0)
        do = ImageDraw.Draw(overlay)
        for y in range(DH):
            t = abs(y / k - 430) / 650
            do.line([(0, y), (DW, y)], fill=int(110 * t ** 1.5))
        img.paste(Image.new("RGB", (DW, DH), (0, 0, 0)), (0, 0), overlay)
    elif kind in ("suburb", "suburb_night"):
        night = kind == "suburb_night"
        rng = random.Random(55)
        if night:
            vgrad((14, 18, 36), (40, 44, 70), 0, 560)
        else:
            vgrad((150, 186, 222), (214, 226, 236), 0, 560)
        def dim(c):
            return shade(c, 0.38) if night else c
        for x in range(-40, 1960, 50):  # tree line behind the houses
            r = rng.uniform(40, 70)
            d.ellipse(b(x - r, 430 - r, x + r, 470 + r * 0.3), fill=dim(rng.choice([(70, 110, 62), (82, 122, 70), (60, 98, 54)])))
        houses = [(60, 380, (226, 220, 206)), (480, 360, (200, 186, 166)), (1080, 380, (232, 228, 218)), (1520, 380, (196, 204, 210))]
        for hx, hw_, col in houses:
            d.rectangle(b(hx, 360, hx + hw_, 560), fill=dim(col), outline=dim((120, 110, 100)), width=lw(3))
            d.polygon(pts(hx - 25, 362, hx + hw_ / 2, 250, hx + hw_ + 25, 362), fill=dim((96, 90, 92)))
            d.rectangle(b(hx + hw_ * 0.55, 440, hx + hw_ * 0.92, 560), fill=dim((236, 236, 232)), outline=dim((150, 150, 146)), width=lw(3))  # garage
            for wx in (hx + 30, hx + 110):
                lit = night and rng.random() < 0.8
                d.rectangle(b(wx, 395, wx + 54, 440), fill=(255, 214, 130) if lit else dim((150, 180, 205)), outline=dim((110, 100, 90)), width=lw(2))
        d.rectangle(b(0, 560, 1920, 640), fill=dim((120, 156, 90)))   # lawns
        d.rectangle(b(0, 640, 1920, 1080), fill=dim((118, 118, 120)))  # street
        d.line(pts(0, 650, 1920, 650), fill=dim((170, 170, 166)), width=lw(6))  # curb
        for x in range(0, 1920, 180):
            d.rectangle(b(x, 860, x + 90, 870), fill=dim((220, 210, 150)))
        for cx_ in (300, 1650):  # parked cars
            d.rounded_rectangle(b(cx_ - 140, 590, cx_ + 140, 660), radius=int(20 * k), fill=dim((90, 96, 110)))
            d.rounded_rectangle(b(cx_ - 90, 556, cx_ + 70, 600), radius=int(16 * k), fill=dim((70, 76, 90)))
            for wx in (cx_ - 90, cx_ + 90):
                d.ellipse(b(wx - 26, 640, wx + 26, 692), fill=(26, 26, 28))
        if night:  # street lamp with a pool of light
            from PIL import ImageFilter as _IF
            d.line(pts(1300, 250, 1300, 650), fill=(60, 60, 66), width=lw(8))
            d.line(pts(1300, 255, 1360, 255), fill=(60, 60, 66), width=lw(6))
            glow = Image.new("L", (DW, DH), 0)
            gd = ImageDraw.Draw(glow)
            gd.polygon(pts(1340, 262, 1380, 262, 1600, 1080, 1100, 1080), fill=70)
            gd.ellipse(b(1300, 220, 1420, 320), fill=200)
            img.paste(Image.new("RGB", (DW, DH), (255, 220, 150)), (0, 0), glow.filter(_IF.GaussianBlur(30 * k)))
            d = ImageDraw.Draw(img)
            d.ellipse(b(1345, 252, 1375, 272), fill=(255, 240, 200))
            for _ in range(60):  # stars
                x, y = rng.uniform(0, 1920), rng.uniform(0, 240)
                d.ellipse(b(x - 2, y - 2, x + 2, y + 2), fill=(230, 230, 240))
    elif kind == "coin_store":
        # grocery store front: shelves of colourful products and a green coin-counting kiosk (no brand)
        d.rectangle(b(0, 0, 1920, 1080), fill=(236, 232, 220))
        d.rectangle(b(0, 0, 1920, 60), fill=(250, 250, 244))
        for lx in range(120, 1920, 300):
            d.rectangle(b(lx - 90, 18, lx + 90, 34), fill=(255, 255, 250))
        rng = random.Random(77)
        for sx in (1150, 1500):  # shelving units
            d.rectangle(b(sx, 160, sx + 330, 900), fill=(200, 196, 186), outline=(150, 146, 136), width=lw(4))
            for row in range(6):
                y = 190 + row * 115
                d.rectangle(b(sx + 10, y + 95, sx + 320, y + 105), fill=(160, 156, 146))
                x = sx + 16
                while x < sx + 300:
                    w_ = rng.uniform(26, 50)
                    d.rectangle(b(x, y + 95 - rng.uniform(50, 85), x + w_, y + 95),
                                fill=rng.choice([(220, 60, 60), (240, 180, 40), (60, 120, 200), (80, 170, 90), (240, 120, 40), (150, 80, 170)]))
                    x += w_ + 4
        # coin kiosk on the left
        kc = (36, 150, 120)
        d.rounded_rectangle(b(200, 220, 640, 980), radius=int(24 * k), fill=kc, outline=(20, 90, 70), width=lw(5))
        d.rectangle(b(250, 280, 590, 520), fill=(20, 40, 50), outline=(15, 70, 55), width=lw(5))
        d.rectangle(b(270, 300, 570, 500), fill=(120, 200, 230))
        for i in range(3):
            d.rectangle(b(300, 330 + i * 50, 540, 355 + i * 50), fill=(235, 245, 250))
        d.rectangle(b(230, 600, 610, 700), fill=(150, 150, 150), outline=(90, 90, 90), width=lw(4))  # coin tray
        for _ in range(70):
            x, y = rng.uniform(250, 590), rng.uniform(615, 690)
            r = rng.uniform(7, 12)
            d.ellipse(b(x - r, y - r * 0.6, x + r, y + r * 0.6), fill=rng.choice([(200, 170, 90), (190, 190, 196), (176, 120, 80)]))
        d.rectangle(b(300, 760, 540, 800), fill=(20, 90, 70))
        d.rectangle(b(0, 900, 1920, 1080), fill=(200, 196, 184))  # floor
        for x in range(0, 1920, 120):
            d.line(pts(x, 900, x - 60, 1080), fill=(180, 176, 164), width=lw(3))
    elif kind == "executive":
        # executive office: dark wood panels, a framed portrait (generic figure), lamp, plant
        d.rectangle(b(0, 0, 1920, 1080), fill=(96, 60, 32))
        for x in range(0, 1920, 240):
            d.rectangle(b(x + 12, 40, x + 228, 700), fill=(112, 72, 40), outline=(74, 46, 22), width=lw(5))
            d.rectangle(b(x + 12, 730, x + 228, 1040), fill=(104, 66, 36), outline=(74, 46, 22), width=lw(5))
        d.rectangle(b(0, 700, 1920, 730), fill=(80, 50, 26))
        # portrait: gilt frame, sepia background, plain suited silhouette (no likeness)
        d.rectangle(b(1010, 70, 1430, 600), fill=(196, 160, 80), outline=(120, 92, 40), width=lw(10))
        d.rectangle(b(1045, 105, 1395, 565), fill=(150, 140, 124))
        d.ellipse(b(1160, 170, 1280, 300), fill=(80, 72, 64))
        d.chord(b(1090, 300, 1350, 640), 180, 360, fill=(52, 48, 46))
        d.polygon(pts(1205, 310, 1235, 310, 1220, 400), fill=(220, 214, 200))
        glow = Image.new("L", (DW, DH), 0)
        from PIL import ImageFilter as _IF
        ImageDraw.Draw(glow).ellipse(b(150, 300, 550, 700), fill=150)
        img.paste(Image.new("RGB", (DW, DH), (255, 210, 140)), (0, 0), glow.filter(_IF.GaussianBlur(70 * k)))
        d = ImageDraw.Draw(img)
        d.polygon(pts(290, 470, 410, 470, 445, 545, 255, 545), fill=(236, 210, 150), outline=(130, 96, 50), width=lw(3))
        d.rectangle(b(343, 545, 357, 700), fill=(170, 136, 70))
        d.rectangle(b(240, 700, 460, 760), fill=(84, 52, 28))
        for kx in (-40, -10, 20, 50):  # potted plant
            d.ellipse(b(1700 + kx - 50, 520 + abs(kx), 1700 + kx + 50, 640), fill=(54, 96, 54))
        d.polygon(pts(1650, 640, 1750, 640, 1735, 730, 1665, 730), fill=(140, 90, 60))
        d.rectangle(b(0, 1000, 1920, 1080), fill=(120, 80, 46))
    elif kind == "study":
        # warm wood-panelled study: bookshelves, a desk lamp glow, framed certificate
        d.rectangle(b(0, 0, 1920, 1080), fill=(110, 70, 38))
        for x in range(0, 1920, 320):
            d.rectangle(b(x + 14, 30, x + 306, 1050), fill=(126, 82, 46), outline=(84, 52, 26), width=lw(5))
        rng = random.Random(31)
        for sx in (40, 1360):  # bookshelves
            d.rectangle(b(sx, 60, sx + 520, 880), fill=(70, 44, 22), outline=(50, 30, 14), width=lw(6))
            for row in range(5):
                y = 90 + row * 160
                d.rectangle(b(sx + 10, y + 130, sx + 510, y + 142), fill=(96, 62, 32))
                x = sx + 20
                while x < sx + 490:
                    w_ = rng.uniform(18, 34)
                    d.rectangle(b(x, y + 130 - rng.uniform(80, 120), x + w_, y + 130),
                                fill=rng.choice([(120, 40, 36), (40, 60, 90), (90, 80, 50), (60, 40, 30), (140, 110, 70)]))
                    x += w_ + 3
        d.rectangle(b(860, 140, 1060, 300), fill=(236, 228, 206), outline=(160, 130, 70), width=lw(10))  # framed certificate
        for ly in range(180, 280, 22):
            d.line(pts(890, ly, 1030, ly), fill=(190, 180, 160), width=lw(3))
        glow = Image.new("L", (DW, DH), 0)
        from PIL import ImageFilter as _IF
        ImageDraw.Draw(glow).ellipse(b(600, 420, 900, 720), fill=150)
        img.paste(Image.new("RGB", (DW, DH), (255, 214, 150)), (0, 0), glow.filter(_IF.GaussianBlur(60 * k)))
        d = ImageDraw.Draw(img)
        d.polygon(pts(700, 560, 800, 560, 830, 620, 670, 620), fill=(232, 210, 160), outline=(120, 90, 50), width=lw(3))  # lamp shade
        d.rectangle(b(745, 620, 755, 760), fill=(150, 120, 60))
        d.rectangle(b(0, 760, 1920, 1080), fill=(84, 50, 24))  # desk
        d.line(pts(0, 760, 1920, 760), fill=(120, 80, 40), width=lw(6))
    elif kind == "parking_lot":
        vgrad((176, 186, 196), (214, 214, 206), 0, 560)
        rng = random.Random(23)
        for x in range(-30, 1960, 46):  # tree line
            r = rng.uniform(38, 66)
            d.ellipse(b(x - r, 470 - r, x + r, 545 + r * 0.2), fill=rng.choice([(78, 102, 70), (66, 92, 62), (90, 112, 80)]))
        d.rectangle(b(0, 520, 1920, 1080), fill=(128, 128, 124))   # asphalt
        for _ in range(26):  # cracks
            x, y = rng.uniform(0, 1920), rng.uniform(560, 1080)
            pts_ = [x, y]
            for _k in range(4):
                x += rng.uniform(-60, 60); y += rng.uniform(-10, 30)
                pts_ += [x, y]
            d.line(pts(*pts_), fill=(98, 98, 96), width=lw(3))
        for _ in range(40):  # weeds
            x, y = rng.uniform(0, 1920), rng.uniform(560, 1080)
            d.line(pts(x, y, x + rng.uniform(-8, 8), y - rng.uniform(12, 28)), fill=(96, 120, 70), width=lw(3))
        d.polygon(pts(1500, 0, 1920, 0, 1920, 1080, 1560, 780), fill=(54, 58, 58))   # dark building wall on the right
        for y in range(40, 760, 70):
            d.line(pts(1510, y, 1920, y * 1.08), fill=(44, 48, 48), width=lw(3))
    elif kind == "dawn_field":
        vgrad((250, 214, 160), (252, 238, 210), 0, 560)
        sun = Image.new("L", (DW, DH), 0)
        from PIL import ImageFilter as _IF
        ImageDraw.Draw(sun).ellipse(b(1320, 250, 1680, 610), fill=220)
        img.paste(Image.new("RGB", (DW, DH), (255, 246, 220)), (0, 0), sun.filter(_IF.GaussianBlur(90 * k)))
        d = ImageDraw.Draw(img)
        vgrad((206, 210, 204), (176, 184, 178), 560, 650)  # river
        d.rectangle(b(0, 650, 1920, 1080), fill=(150, 128, 76))  # dry grass
        rng = random.Random(19)
        for _ in range(240):
            x, y = rng.uniform(0, 1920), rng.uniform(660, 1080)
            d.line(pts(x, y, x + rng.uniform(-6, 6), y - rng.uniform(10, 26)), fill=rng.choice([(170, 148, 90), (128, 108, 64), (186, 166, 110)]), width=lw(2))
        mist = Image.new("L", (DW, DH), 0)  # low drifting smoke/mist
        md = ImageDraw.Draw(mist)
        for _ in range(14):
            x, y = rng.uniform(-100, 2000), rng.uniform(520, 720)
            md.ellipse(b(x - 260, y - 60, x + 260, y + 60), fill=rng.randint(60, 120))
        img.paste(Image.new("RGB", (DW, DH), (248, 244, 236)), (0, 0), mist.filter(_IF.GaussianBlur(40 * k)))
        d = ImageDraw.Draw(img)
    elif kind == "backstage":
        # concrete-block backstage room: hanging bulb, blank whiteboard, folding table with a title belt
        d.rectangle(b(0, 0, 1920, 1080), fill=(150, 150, 146))
        for row, y in enumerate(range(0, 760, 60)):
            d.line(pts(0, y, 1920, y), fill=(136, 136, 132), width=lw(3))
            for x in range(-(0 if row % 2 else 110), 1920, 220):
                d.line(pts(x, y, x, y + 60), fill=(136, 136, 132), width=lw(3))
        shadow = Image.new("L", (DW, DH), 0)
        ImageDraw.Draw(shadow).ellipse(b(300, -200, 1600, 700), fill=255)
        from PIL import ImageFilter as _IF
        shadow = shadow.filter(_IF.GaussianBlur(140 * k))
        img.paste(img.point(lambda v: int(v * 0.55)), (0, 0), Image.eval(shadow, lambda v: 255 - v))
        d = ImageDraw.Draw(img)
        d.rectangle(b(1080, 80, 1640, 400), fill=(236, 238, 236), outline=(160, 160, 160), width=lw(8))  # whiteboard
        d.line(pts(1130, 360, 1590, 360), fill=(200, 200, 200), width=lw(4))
        d.line(pts(560, 0, 560, 90), fill=(30, 30, 30), width=lw(3))  # hanging bulb
        glow = Image.new("L", (DW, DH), 0)
        ImageDraw.Draw(glow).ellipse(b(470, 40, 650, 220), fill=180)
        img.paste(Image.new("RGB", (DW, DH), (255, 230, 170)), (0, 0), glow.filter(_IF.GaussianBlur(40 * k)))
        d = ImageDraw.Draw(img)
        d.ellipse(b(545, 88, 575, 130), fill=(255, 246, 210))
        d.rectangle(b(0, 700, 1920, 740), fill=(226, 224, 216), outline=(150, 150, 146), width=lw(3))  # table
        d.rectangle(b(0, 740, 1920, 1080), fill=(70, 70, 72))
        # title belt lying on the table (plain plates, no text)
        d.rounded_rectangle(b(780, 650, 1140, 705), radius=int(20 * k), fill=(30, 30, 32))
        d.ellipse(b(900, 610, 1020, 715), fill=(212, 175, 70), outline=(150, 120, 40), width=lw(4))
        d.ellipse(b(930, 640, 990, 690), fill=(200, 40, 50))
        for px in (830, 1080):
            d.ellipse(b(px - 28, 645, px + 28, 705), fill=(212, 175, 70), outline=(150, 120, 40), width=lw(3))
    elif kind == "desert_base":
        vgrad((120, 170, 220), (230, 222, 200), 0, 600)
        rng = random.Random(61)
        d.rectangle(b(0, 600, 1920, 1080), fill=(214, 188, 140))  # sand
        for _ in range(160):
            x, y = rng.uniform(0, 1920), rng.uniform(610, 1080)
            d.ellipse(b(x - 12, y - 3, x + 12, y + 3), fill=rng.choice([(200, 172, 124), (226, 202, 158)]))
        for bx, bw_, bh in ((0, 420, 300), (440, 300, 220), (1260, 360, 260), (1640, 300, 330)):  # flat-roof buildings
            col = rng.choice([(206, 190, 160), (196, 178, 146), (214, 200, 172)])
            d.rectangle(b(bx, 600 - bh, bx + bw_, 610), fill=col, outline=shade(col, 0.8), width=lw(3))
            for wx in range(int(bx + 30), int(bx + bw_ - 40), 90):
                d.rectangle(b(wx, 600 - bh + 50, wx + 40, 600 - bh + 90), fill=shade(col, 0.55))
        for vx in (760, 1010):  # armored vehicles (plain)
            d.rounded_rectangle(b(vx - 110, 520, vx + 110, 610), radius=int(16 * k), fill=(176, 160, 118))
            d.rectangle(b(vx - 60, 480, vx + 50, 525), fill=(160, 146, 108))
            for wx in (vx - 70, vx + 70):
                d.ellipse(b(wx - 30, 585, wx + 30, 645), fill=(40, 40, 38))
        for fx in (300, 1560):  # concrete barriers
            d.polygon(pts(fx - 80, 700, fx + 80, 700, fx + 60, 620, fx - 60, 620), fill=(180, 176, 168), outline=(140, 136, 128), width=lw(3))
    elif kind == "war_room":
        d.rectangle(b(0, 0, 1920, 1080), fill=(18, 26, 30))
        rng = random.Random(67)
        for row in range(3):
            for col in range(7):
                x0, y0 = 20 + col * 272, 30 + row * 220
                tint = rng.choice([(30, 90, 130), (24, 110, 80), (40, 70, 120)])
                d.rectangle(b(x0, y0, x0 + 256, y0 + 200), fill=tint, outline=(70, 90, 100), width=lw(4))
                kind_ = rng.choice(["map", "radar", "grid"])
                if kind_ == "radar":
                    cx_, cy_ = x0 + 128, y0 + 100
                    for r in (80, 55, 30):
                        d.ellipse(b(cx_ - r, cy_ - r, cx_ + r, cy_ + r), outline=(120, 230, 150), width=lw(3))
                    d.line(pts(cx_, cy_, cx_ + 70, cy_ - 40), fill=(160, 255, 180), width=lw(3))
                elif kind_ == "map":
                    for _ in range(6):
                        x, y, r = rng.uniform(x0 + 20, x0 + 236), rng.uniform(y0 + 20, y0 + 180), rng.uniform(16, 40)
                        d.ellipse(b(x - r, y - r * 0.6, x + r, y + r * 0.6), fill=shade(tint, 1.6))
                else:
                    for gy in range(int(y0 + 20), int(y0 + 190), 24):
                        d.line(pts(x0 + 14, gy, x0 + 242, gy), fill=shade(tint, 1.7), width=lw(2))
        glow = Image.new("L", (DW, DH), 0)  # screen glow on the room
        from PIL import ImageFilter as _IF
        ImageDraw.Draw(glow).rectangle(b(0, 0, 1920, 680), fill=60)
        img.paste(Image.new("RGB", (DW, DH), (90, 200, 170)), (0, 0), glow.filter(_IF.GaussianBlur(80 * k)))
        d = ImageDraw.Draw(img)
        d.rectangle(b(0, 700, 1920, 1080), fill=(30, 30, 34))
    elif kind == "elevator":
        # warm wood-panel elevator: vertical panels, brass rail, a lit button panel and a framed poster
        d.rectangle(b(0, 0, 1920, 1080), fill=(176, 132, 88))
        for x in range(0, 1920, 240):
            d.rectangle(b(x + 12, 40, x + 228, 1040), fill=(190, 146, 100), outline=(140, 100, 62), width=lw(4))
        d.rectangle(b(0, 0, 1920, 40), fill=(120, 86, 52))
        for lx in range(160, 1920, 320):  # ceiling lights
            d.ellipse(b(lx - 40, 6, lx + 40, 30), fill=(255, 244, 214))
        d.rectangle(b(0, 700, 1920, 718), fill=(200, 170, 90), outline=(150, 120, 60), width=lw(2))  # brass rail
        d.rectangle(b(1640, 300, 1760, 620), fill=(170, 150, 120), outline=(110, 90, 60), width=lw(4))  # button panel
        for j in range(6):
            for i_ in range(2):
                d.ellipse(b(1670 + i_ * 50 - 12, 340 + j * 45 - 12, 1670 + i_ * 50 + 12, 340 + j * 45 + 12),
                          fill=(255, 220, 140) if (i_, j) == (1, 2) else (220, 205, 170), outline=(110, 90, 60), width=lw(2))
        d.rectangle(b(140, 160, 460, 600), fill=(40, 46, 70), outline=(200, 170, 90), width=lw(8))  # poster (no text)
        d.ellipse(b(220, 240, 380, 400), fill=(230, 150, 70))
        d.polygon(pts(170, 580, 300, 440, 430, 580), fill=(70, 110, 150))
        d.rectangle(b(0, 1040, 1920, 1080), fill=(90, 70, 50))
    elif kind == "promo":
        # interview backdrop: blue gradient with a faint repeating star pattern (no logos)
        vgrad((70, 120, 210), (34, 64, 150), 0, 1080)
        for row, y in enumerate(range(40, 1080, 120)):
            for x in range(40 + (60 if row % 2 else 0), 1920, 120):
                d.regular_polygon((x * k, y * k, 18 * k), 5, fill=(96, 146, 226))
    elif kind == "trading":
        # dark room with a wall of monitors showing generic charts (no tickers, prices or logos)
        vgrad((22, 26, 34), (12, 14, 20), 0, 1080)
        rng = random.Random(8)
        for row in range(3):
            for col in range(6):
                x0, y0 = 40 + col * 310, 40 + row * 250
                d.rectangle(b(x0, y0, x0 + 290, y0 + 225), fill=(10, 14, 20), outline=(60, 66, 76), width=lw(5))
                kind_ = rng.choice(["candles", "line", "bars"])
                base = y0 + 150
                if kind_ == "line":
                    yv = base
                    pts_ = []
                    for i in range(28):
                        yv += rng.uniform(-14, 12) - (3 if rng.random() < 0.6 else 0)
                        yv = max(y0 + 20, min(y0 + 205, yv))
                        pts_ += [x0 + 10 + i * 10, yv]
                    up = pts_[-1] < pts_[1]
                    d.line(pts(*pts_), fill=(60, 220, 120) if up else (230, 70, 70), width=lw(4))
                elif kind_ == "candles":
                    yv = base
                    for i in range(14):
                        o = yv
                        c_ = o + rng.uniform(-28, 24)
                        c_ = max(y0 + 30, min(y0 + 200, c_))
                        hi_, lo_ = min(o, c_) - rng.uniform(4, 14), max(o, c_) + rng.uniform(4, 14)
                        col_ = (60, 220, 120) if c_ < o else (230, 70, 70)
                        cx_ = x0 + 18 + i * 19
                        d.line(pts(cx_, hi_, cx_, lo_), fill=col_, width=lw(2))
                        d.rectangle(b(cx_ - 6, min(o, c_), cx_ + 6, max(o, c_) + 2), fill=col_)
                        yv = c_
                else:
                    for i in range(16):
                        h_ = rng.uniform(10, 120)
                        d.rectangle(b(x0 + 12 + i * 17, y0 + 210 - h_, x0 + 24 + i * 17, y0 + 210),
                                    fill=rng.choice([(60, 180, 110), (200, 70, 70), (70, 120, 200)]))
        d.rectangle(b(0, 800, 1920, 1080), fill=(30, 26, 24))
    elif kind == "classroom":
        d.rectangle(b(0, 0, 1920, 1080), fill=(198, 184, 158))
        d.rectangle(b(0, 860, 1920, 1080), fill=(120, 104, 86))  # carpet
        # projector screen with a stylised map (no real places)
        d.rectangle(b(520, 90, 1400, 620), fill=(245, 245, 240), outline=(90, 90, 90), width=lw(6))
        d.rectangle(b(545, 115, 1375, 595), fill=(214, 222, 196))
        rng = random.Random(21)
        for _ in range(14):
            x, y, r = rng.uniform(560, 1360), rng.uniform(130, 580), rng.uniform(30, 90)
            d.ellipse(b(x - r, y - r * 0.6, x + r, y + r * 0.6), fill=rng.choice([(176, 200, 150), (190, 210, 170), (160, 188, 140)]))
        river = [(545 + 830 * t / 20, 380 + 120 * math.sin(t / 3)) for t in range(21)]
        d.line([(x * k, y * k) for x, y in river], fill=(110, 160, 210), width=lw(14))
        for _ in range(9):
            x0, y0 = rng.uniform(560, 1360), rng.uniform(130, 580)
            d.line(pts(x0, y0, x0 + rng.uniform(-200, 200), y0 + rng.uniform(-120, 120)), fill=(240, 236, 220), width=lw(4))
        for _ in range(6):
            x, y = rng.uniform(600, 1320), rng.uniform(160, 560)
            d.ellipse(b(x - 8, y - 8, x + 8, y + 8), fill=(200, 50, 50))
        # side table with boxes
        d.rectangle(b(1460, 640, 1900, 680), fill=(150, 120, 90))
        for bx, bw_, bh in ((1490, 120, 90), (1630, 140, 110), (1790, 90, 70)):
            d.rectangle(b(bx, 640 - bh, bx + bw_, 640), fill=(196, 160, 110), outline=(130, 100, 70), width=lw(3))
        # backs of seated heads along the bottom edge
        for i, x in enumerate(range(60, 1920, 210)):
            if 640 < x < 1280:
                continue
            col = rng.choice([(60, 50, 45), (40, 36, 34), (110, 80, 50), (150, 120, 80)])
            d.ellipse(b(x - 60, 900, x + 60, 1040), fill=col)
            d.rounded_rectangle(b(x - 110, 1000, x + 110, 1140), radius=int(50 * k), fill=rng.choice([(70, 70, 76), (130, 130, 136), (40, 50, 70)]))
    elif kind == "hotel_room":
        d.rectangle(b(0, 0, 1920, 1080), fill=(206, 190, 160))
        d.rectangle(b(0, 880, 1920, 1080), fill=(110, 96, 80))
        d.rectangle(b(60, 80, 420, 760), fill=(170, 150, 120))  # curtains
        for x in range(60, 420, 40):
            d.line(pts(x, 80, x, 760), fill=(150, 130, 102), width=lw(5))
        for lx in (600, 1500):  # lamps with glow
            glow = Image.new("L", (DW, DH), 0)
            ImageDraw.Draw(glow).ellipse(b(lx - 160, 330, lx + 160, 650), fill=110)
            img.paste(Image.new("RGB", (DW, DH), (255, 236, 190)), (0, 0), glow.filter(ImageFilter.GaussianBlur(40 * k)))
            d = ImageDraw.Draw(img)
            d.polygon(pts(lx - 60, 420, lx + 60, 420, lx + 85, 520, lx - 85, 520), fill=(245, 232, 200), outline=(170, 150, 120), width=lw(3))
            d.rectangle(b(lx - 6, 520, lx + 6, 640), fill=(120, 100, 70))
            d.rectangle(b(lx - 90, 640, lx + 90, 700), fill=(120, 86, 56))
        d.rectangle(b(1620, 140, 1820, 380), fill=(150, 170, 150), outline=(120, 96, 66), width=lw(10))  # framed picture
        rng = random.Random(33)
        for bx in (40, 1240):  # beds with floral bedspreads
            d.rectangle(b(bx, 700, bx + 640, 900), fill=(150, 60, 70))
            for _ in range(80):
                x, y = rng.uniform(bx + 10, bx + 630), rng.uniform(710, 890)
                r = rng.uniform(6, 14)
                d.ellipse(b(x - r, y - r, x + r, y + r), fill=rng.choice([(220, 190, 120), (90, 130, 90), (230, 220, 200), (110, 40, 50)]))
            d.rounded_rectangle(b(bx + 20, 660, bx + 260, 720), radius=int(20 * k), fill=(240, 236, 226))
        # desk with glowing laptops (centre-left, behind the character)
        d.rectangle(b(700, 660, 1240, 690), fill=(128, 96, 66))
        for lxp in (740, 900, 1060):
            d.polygon(pts(lxp, 660, lxp + 130, 660, lxp + 120, 580, lxp + 10, 580), fill=(40, 44, 52))
            d.polygon(pts(lxp + 16, 654, lxp + 114, 654, lxp + 106, 590, lxp + 24, 590), fill=(120, 170, 220))
    elif kind == "riverbank":
        vgrad((150, 190, 225), (225, 232, 236), 0, 520)
        rng = random.Random(44)
        for x in range(-20, 1960, 34):  # tree line
            r = rng.uniform(40, 70)
            d.ellipse(b(x - r, 470 - r * 1.3, x + r, 560), fill=rng.choice([(64, 104, 56), (78, 118, 64), (56, 92, 50)]))
        vgrad((120, 140, 130), (96, 110, 96), 540, 760)   # river
        for _ in range(40):
            x, y = rng.uniform(0, 1920), rng.uniform(560, 750)
            d.line(pts(x, y, x + rng.uniform(40, 120), y), fill=(150, 168, 160), width=lw(3))
        d.polygon(pts(0, 700, 1920, 760, 1920, 1080, 0, 1080), fill=(120, 100, 76))   # mud bank
        for _ in range(120):
            x, y = rng.uniform(0, 1920), rng.uniform(780, 1080)
            d.ellipse(b(x - 10, y - 3, x + 10, y + 3), fill=rng.choice([(104, 86, 64), (136, 116, 90)]))
        # flat boat loaded with gear
        d.polygon(pts(1240, 640, 1680, 640, 1640, 720, 1280, 720), fill=(70, 76, 60), outline=(40, 44, 34), width=lw(4))
        for _ in range(14):
            x = rng.uniform(1280, 1640)
            d.ellipse(b(x - 26, 600, x + 26, 650), fill=rng.choice([(40, 40, 44), (90, 80, 60), (60, 70, 60)]))
        # drones (some carrying bags)
        for _ in range(9):
            x, y = rng.uniform(80, 1860), rng.uniform(80, 420)
            if 700 < x < 1220 and y > 250:
                continue
            d.rectangle(b(x - 16, y - 6, x + 16, y + 6), fill=(30, 30, 34))
            for dx_ in (-28, 28):
                d.line(pts(x, y, x + dx_, y - 8), fill=(30, 30, 34), width=lw(3))
                d.ellipse(b(x + dx_ - 18, y - 12, x + dx_ + 18, y - 6), fill=(60, 60, 66))
            if rng.random() < 0.5:
                d.line(pts(x, y + 6, x, y + 40), fill=(30, 30, 34), width=lw(2))
                d.ellipse(b(x - 18, y + 36, x + 18, y + 72), fill=(28, 28, 30))
    elif kind == "interrogation":
        d.rectangle(b(0, 0, 1920, 1080), fill=(170, 172, 158))
        for row, y in enumerate(range(0, 1080, 54)):  # cinder blocks
            d.line(pts(0, y, 1920, y), fill=(150, 152, 138), width=lw(3))
            off = 0 if row % 2 == 0 else 120
            for x in range(-off, 1920, 240):
                d.line(pts(x, y, x, y + 54), fill=(150, 152, 138), width=lw(3))
        shadow = Image.new("L", (DW, DH), 0)
        ds = ImageDraw.Draw(shadow)
        for yy in range(DH):
            ds.line([(0, yy), (DW, yy)], fill=int(90 * (yy / DH) ** 1.6))
        img.paste(Image.new("RGB", (DW, DH), (40, 42, 36)), (0, 0), shadow)
        d = ImageDraw.Draw(img)
        d.rectangle(b(560, 22, 1360, 46), fill=(250, 252, 246), outline=(140, 140, 130), width=lw(3))  # fluorescent tube
        glow = Image.new("L", (DW, DH), 0)  # soft light spill under the tube
        ImageDraw.Draw(glow).ellipse(b(420, -120, 1500, 260), fill=120)
        glow = glow.filter(ImageFilter.GaussianBlur(60 * k))
        img.paste(Image.new("RGB", (DW, DH), (245, 246, 236)), (0, 0), glow)
        d = ImageDraw.Draw(img)
        d.rectangle(b(560, 22, 1360, 46), fill=(252, 253, 248), outline=(140, 140, 130), width=lw(3))
        d.rectangle(b(0, 1010, 1920, 1080), fill=(92, 94, 86))  # floor strip
    elif kind == "briefing":
        # Generic briefing room: blue wall, a large plain oval emblem, flags at the sides.
        vgrad((52, 98, 168), (30, 62, 122), 0, 1080)
        for x in range(0, 1920, 160):  # subtle wall panels
            d.line(pts(x, 0, x, 1080), fill=(44, 84, 150), width=lw(3))
        d.ellipse(b(560, 60, 1360, 700), fill=(70, 125, 195))
        d.ellipse(b(600, 95, 1320, 665), fill=(40, 78, 145))
        d.ellipse(b(640, 130, 1280, 630), fill=(60, 110, 180))
        rng = random.Random(4)
        for j in range(26):  # ring of stars around the emblem
            a = 2 * math.pi * j / 26
            d.regular_polygon((((960 + math.cos(a) * 380) * k), ((380 + math.sin(a) * 300) * k), 9 * k), 5, fill=(235, 235, 240))
        # simple columned building silhouette in the middle (generic)
        d.rectangle(b(800, 360, 1120, 470), fill=(215, 225, 240))
        d.polygon(pts(780, 360, 960, 290, 1140, 360), fill=(215, 225, 240))
        for cx_ in range(830, 1110, 40):
            d.rectangle(b(cx_, 370, cx_ + 14, 465), fill=(180, 195, 220))
        for fx in (120, 1720):  # flags on poles (stars-and-stripes pattern, no text)
            d.line(pts(fx, 100, fx, 1080), fill=(205, 175, 80), width=lw(8))
            d.ellipse(b(fx - 14, 82, fx + 14, 110), fill=(225, 195, 90))
            for i in range(9):
                d.rectangle(b(fx + 4, 120 + i * 40, fx + 120, 160 + i * 40), fill=(190, 35, 45) if i % 2 == 0 else (240, 240, 240))
            d.rectangle(b(fx + 4, 120, fx + 60, 280), fill=(40, 60, 140))
    elif kind == "jungle":
        vgrad((168, 190, 150), (82, 108, 72), 0, 1080)
        rng = random.Random(5)

        def leaf(cx, cy, length, width, ang, col):
            ca, sa = math.cos(ang), math.sin(ang)
            pts_ = []
            for i in range(24):
                t = i / 23 * 2 * math.pi
                lx, ly = math.cos(t) * length / 2, math.sin(t) * width / 2 * (1 - 0.35 * math.cos(t))
                pts_ += [cx + lx * ca - ly * sa, cy + lx * sa + ly * ca]
            d.polygon(pts(*pts_), fill=col)

        for x in range(80, 1920, 210):  # misty trunks far back
            tx = x + rng.uniform(-40, 40)
            d.rectangle(b(tx - 18, 0, tx + 18, 930), fill=(128, 142, 112))
        for _ in range(160):  # back foliage, lighter in the middle
            x, y = rng.uniform(0, 1920), rng.uniform(0, 950)
            near_mid = 650 < x < 1270
            col = rng.choice([(96, 128, 78), (110, 145, 88), (80, 112, 66)]) if not near_mid else rng.choice([(132, 158, 112), (122, 150, 102)])
            leaf(x, y, rng.uniform(60, 130), rng.uniform(25, 50), rng.uniform(0, math.pi), col)
        for sx in (0, 1920):  # big fern fans at both sides
            for k in range(14):
                ang = math.radians((-80 + k * 12) if sx == 0 else (260 - k * 12))
                for j in range(1, 7):
                    r = j * 55
                    leaf(sx + math.cos(ang) * r, 1000 + math.sin(ang) * r * 1.4, 120 - j * 8, 34, ang + 0.6,
                         rng.choice([(44, 92, 46), (58, 110, 56), (36, 80, 40)]))
        for hx in (480, 1500):  # hanging baskets with vines
            d.line(pts(hx - 40, 0, hx, 120, hx + 40, 0), fill=(70, 60, 50), width=lw(3))
            d.chord(b(hx - 60, 90, hx + 60, 190), 0, 180, fill=(140, 100, 60), outline=(90, 62, 38), width=lw(3))
            for v in range(5):
                vx = hx - 50 + v * 25
                for j in range(6):
                    leaf(vx + rng.uniform(-6, 6), 150 + j * 32, 34, 18, rng.uniform(0, 3), (60, 110, 55))
        d.rectangle(b(0, 935, 1920, 1080), fill=(112, 86, 58))
        for _ in range(60):
            x, y = rng.uniform(0, 1920), rng.uniform(945, 1075)
            d.ellipse(b(x - 14, y - 4, x + 14, y + 4), fill=(92, 70, 46))
    elif kind == "corner_store":
        # convenience store: wall of drink coolers, fluorescent lights, tiled floor
        d.rectangle(b(0, 0, 1920, 1080), fill=(239, 230, 214))
        d.rectangle(b(0, 0, 1920, 70), fill=(246, 242, 234))
        for x in range(80, 1920, 360):
            d.rectangle(b(x, 22, x + 220, 44), fill=(255, 255, 255))
        rng = random.Random(3)
        for i in range(7):
            x0 = 60 + i * 258
            d.rounded_rectangle(b(x0, 140, x0 + 240, 820), radius=int(8 * k), fill=(43, 47, 54), outline=(154, 160, 168), width=lw(6))
            d.rectangle(b(x0 + 14, 154, x0 + 226, 806), fill=(26, 42, 54))
            for sy in range(200, 800, 120):
                d.rectangle(b(x0 + 14, sy + 70, x0 + 226, sy + 78), fill=(90, 100, 112))
                cx = x0 + 22
                while cx < x0 + 210:
                    w_, h_ = rng.randint(18, 26), rng.randint(40, 62)
                    d.rounded_rectangle(b(cx, sy + 70 - h_, cx + w_, sy + 70), radius=int(5 * k),
                                        fill=rng.choice([(216, 58, 42), (42, 138, 216), (242, 194, 48), (58, 184, 90), (240, 122, 42), (232, 232, 232), (138, 74, 216)]))
                    cx += w_ + 6
            d.rectangle(b(x0 + 200, 420, x0 + 210, 560), fill=(200, 204, 210))
        d.rectangle(b(0, 820, 1920, 1080), fill=(184, 168, 136))
        for x in range(-200, 1920, 140):
            d.line(pts(x, 1080, x + 90, 820), fill=(168, 152, 120), width=lw(3))
    elif kind == "kitchen":
        d.rectangle(b(0, 0, 1920, 1080), fill=(233, 228, 220))
        for x in range(40, 1920, 240):  # upper cabinets
            d.rounded_rectangle(b(x, 60, x + 220, 420), radius=int(10 * k), fill=(247, 246, 242), outline=(207, 202, 192), width=lw(5))
            d.rectangle(b(x + 170, 220, x + 180, 290), fill=(154, 160, 168))
        d.rectangle(b(760, 460, 1160, 760), fill=(207, 230, 244), outline=(242, 240, 234), width=lw(18))  # window
        d.line(pts(960, 470, 960, 750), fill=(242, 240, 234), width=lw(10))
        for y in range(480, 750, 28):
            d.line(pts(780, y, 1140, y), fill=(228, 240, 248), width=lw(8))
        for x in range(0, 1920, 60):  # tiled backsplash
            d.line(pts(x, 430, x, 800), fill=(222, 216, 206), width=lw(2))
        d.rectangle(b(0, 800, 1920, 850), fill=(90, 70, 54))  # counter
        d.rectangle(b(0, 850, 1920, 1080), fill=(242, 240, 234))
        for x in range(20, 1920, 265):
            d.rounded_rectangle(b(x, 880, x + 245, 1080), radius=int(10 * k), outline=(207, 202, 192), width=lw(5))
        d.rounded_rectangle(b(150, 640, 330, 805), radius=int(28 * k), fill=(42, 42, 46))  # air fryer
        d.rounded_rectangle(b(1480, 700, 1540, 805), radius=int(10 * k), fill=(200, 138, 58))
        d.rectangle(b(1560, 720, 1660, 805), fill=(240, 138, 42))
        d.ellipse(b(1700, 760, 1820, 805), fill=(230, 230, 236), outline=(170, 170, 180), width=lw(3))
    elif kind == "gym":
        d.rectangle(b(0, 0, 1920, 1080), fill=(70, 72, 78))
        d.rectangle(b(0, 0, 1920, 640), fill=(92, 96, 104))
        for x in range(0, 1920, 160):  # concrete block wall
            for y in range(0, 640, 80):
                d.rectangle(b(x + (80 if (y // 80) % 2 else 0), y, x + 158 + (80 if (y // 80) % 2 else 0), y + 78), outline=(80, 84, 92), width=lw(3))
        d.rectangle(b(0, 300, 1920, 360), fill=(200, 40, 40))  # stripe
        d.rectangle(b(560, 80, 1360, 280), fill=(150, 170, 185), outline=(60, 62, 68), width=lw(10))  # mirror
        for rx in (180, 1740):  # weight racks with plates
            d.rectangle(b(rx - 120, 420, rx + 120, 440), fill=(40, 40, 44))
            for side in (-1, 1):
                for j in range(3):
                    cx = rx + side * (60 + j * 22)
                    d.ellipse(b(cx - 14, 340 + j * 10, cx + 14, 520 - j * 10), fill=(28, 28, 30), outline=(60, 60, 64), width=lw(3))
            d.rectangle(b(rx - 100, 440, rx - 85, 700), fill=(40, 40, 44))
            d.rectangle(b(rx + 85, 440, rx + 100, 700), fill=(40, 40, 44))
        d.rectangle(b(0, 700, 1920, 1080), fill=(46, 46, 50))  # rubber floor
        for x in range(0, 1920, 240):
            d.line(pts(x, 700, x, 1080), fill=(56, 56, 60), width=lw(3))
    elif kind == "bar":
        d.rectangle(b(0, 0, 1920, 1080), fill=(52, 34, 26))
        for x in range(0, 1920, 120):  # wood panels
            d.line(pts(x, 0, x, 700), fill=(62, 42, 32), width=lw(4))
        rng = random.Random(21)
        for row, y in enumerate((220, 400)):  # bottle shelves with back-lighting
            d.rectangle(b(260, y - 150, 1660, y + 10), fill=(120, 80, 40))
            d.rectangle(b(260, y, 1660, y + 14), fill=(90, 60, 36))
            x = 280
            while x < 1640:
                w_ = rng.uniform(26, 36)
                h_ = rng.uniform(80, 130)
                c_ = rng.choice([(70, 120, 60), (150, 90, 40), (180, 170, 150), (60, 70, 120), (130, 40, 40), (200, 160, 80)])
                d.rounded_rectangle(b(x, y - h_, x + w_, y), radius=int(6 * k), fill=c_)
                d.rectangle(b(x + w_ * 0.35, y - h_ - 28, x + w_ * 0.65, y - h_ + 2), fill=c_)
                x += w_ + 10
        for lx in (420, 960, 1500):  # pendant lamps
            d.line(pts(lx, 0, lx, 60), fill=(30, 20, 16), width=lw(4))
            d.chord(b(lx - 60, 40, lx + 60, 120), 180, 360, fill=(230, 170, 70))
        d.rectangle(b(0, 700, 1920, 760), fill=(110, 70, 40))   # bar top
        d.rectangle(b(0, 760, 1920, 1080), fill=(70, 44, 30))
        for x in range(0, 1920, 180):
            d.rectangle(b(x + 10, 790, x + 170, 1060), outline=(84, 54, 36), width=lw(5))
    elif kind == "car_interior":
        vgrad((150, 190, 225), (205, 225, 238), 0, 600)         # sky through the windshield
        d.rectangle(b(0, 420, 1920, 600), fill=(120, 150, 120))  # passing trees
        rng = random.Random(8)
        for _ in range(30):
            x = rng.uniform(0, 1920)
            d.ellipse(b(x - 90, 360 + rng.uniform(0, 60), x + 90, 540), fill=rng.choice([(96, 130, 96), (110, 145, 104), (86, 118, 88)]))
        d.polygon(pts(0, 0, 1920, 0, 1920, 140, 1600, 120, 1300, 90, 620, 90, 320, 120, 0, 140), fill=(70, 70, 76))  # roof liner
        for side in (-1, 1):  # door pillars
            x0 = 960 + side * 960
            d.polygon(pts(x0, 0, x0 - side * 260, 0, x0 - side * 160, 700, x0, 760), fill=(58, 58, 64))
        d.rectangle(b(860, 120, 1060, 170), fill=(40, 40, 44))  # rear-view mirror
        d.line(pts(960, 90, 960, 120), fill=(40, 40, 44), width=lw(8))
        d.rectangle(b(0, 700, 1920, 1080), fill=(48, 48, 54))    # seats
        for sx in (200, 1720):
            d.rounded_rectangle(b(sx - 200, 480, sx + 200, 1080), radius=int(60 * k), fill=(74, 70, 66), outline=(52, 50, 48), width=lw(6))
            d.rounded_rectangle(b(sx - 120, 400, sx + 120, 520), radius=int(40 * k), fill=(74, 70, 66), outline=(52, 50, 48), width=lw(6))
    elif kind == "bedroom":
        d.rectangle(b(0, 0, 1920, 1080), fill=(196, 206, 224))
        d.rectangle(b(0, 760, 1920, 1080), fill=(150, 120, 96))   # floor
        d.rectangle(b(140, 140, 520, 520), fill=(250, 240, 210), outline=(236, 236, 240), width=lw(16))  # window, warm light
        d.line(pts(330, 150, 330, 510), fill=(236, 236, 240), width=lw(10))
        d.line(pts(150, 330, 510, 330), fill=(236, 236, 240), width=lw(10))
        for i, (px, py, c_) in enumerate(((1280, 180, (220, 90, 80)), (1520, 230, (80, 140, 200)), (1400, 420, (240, 190, 70)))):
            d.rectangle(b(px, py, px + 170, py + 220), fill=c_, outline=(250, 250, 250), width=lw(8))  # posters
            d.ellipse(b(px + 45, py + 50, px + 125, py + 130), fill=mix(c_, (255, 255, 255), 0.4))
        d.rounded_rectangle(b(-60, 600, 640, 900), radius=int(30 * k), fill=(90, 110, 170), outline=(60, 74, 120), width=lw(6))  # bed
        d.rounded_rectangle(b(-40, 540, 260, 640), radius=int(30 * k), fill=(240, 240, 246))
        d.rectangle(b(1560, 560, 1840, 780), fill=(150, 104, 70), outline=(110, 74, 50), width=lw(5))  # nightstand
        d.rectangle(b(1640, 470, 1760, 560), fill=(240, 220, 150))   # lamp
        d.polygon(pts(1620, 470, 1780, 470, 1740, 400, 1660, 400), fill=(250, 236, 190))
        for i in range(24):  # string lights
            x = 700 + i * 34
            y = 90 + 30 * math.sin(i / 23 * math.pi)
            d.ellipse(b(x - 7, y - 7, x + 7, y + 7), fill=(255, 226, 140))
    elif kind == "stage":
        d.rectangle(b(0, 0, 1920, 1080), fill=(18, 16, 26))
        for i in range(5):  # light beams
            x0 = 200 + i * 380
            beam = Image.new("L", (DW, DH), 0)
            ImageDraw.Draw(beam).polygon(pts(x0 - 20, 0, x0 + 20, 0, x0 + 240, 1000, x0 - 240, 1000), fill=60)
            col = Image.new("RGB", (DW, DH), [(120, 80, 200), (60, 140, 220), (220, 80, 140), (60, 140, 220), (120, 80, 200)][i])
            img.paste(col, (0, 0), beam.filter(ImageFilter.GaussianBlur(30 * k)))
        d = ImageDraw.Draw(img)
        for x in range(150, 1920, 380):  # lamp rig
            d.rectangle(b(x - 30, 10, x + 30, 50), fill=(50, 50, 60))
        d.line(pts(0, 30, 1920, 30), fill=(60, 60, 70), width=lw(8))
        d.rectangle(b(0, 820, 1920, 1080), fill=(40, 32, 30))      # stage floor
        d.rectangle(b(0, 820, 1920, 836), fill=(70, 56, 50))
        for sx in (120, 1800):  # speaker stacks
            d.rectangle(b(sx - 100, 520, sx + 100, 820), fill=(26, 26, 30), outline=(60, 60, 66), width=lw(5))
            for yy in (600, 730):
                d.ellipse(b(sx - 60, yy - 60, sx + 60, yy + 60), fill=(40, 40, 46), outline=(80, 80, 90), width=lw(4))
    elif kind == "night_street":
        vgrad((14, 18, 40), (40, 36, 70), 0, 700)
        rng = random.Random(14)
        for _ in range(80):
            x, y = rng.uniform(0, 1920), rng.uniform(0, 300)
            d.ellipse(b(x - 2, y - 2, x + 2, y + 2), fill=(230, 230, 250))
        for bx, bw_, bh in ((0, 300, 560), (320, 260, 420), (1340, 280, 480), (1640, 300, 600)):
            d.rectangle(b(bx, 760 - bh, bx + bw_, 760), fill=(30, 30, 46))
            for wy in range(760 - bh + 30, 740, 60):
                for wx in range(bx + 20, bx + bw_ - 30, 55):
                    if rng.random() < 0.55:
                        d.rectangle(b(wx, wy, wx + 30, wy + 34), fill=rng.choice([(250, 210, 120), (240, 180, 90), (180, 200, 240)]))
        d.rectangle(b(700, 120, 1220, 220), fill=(30, 20, 40), outline=(240, 70, 160), width=lw(8))  # neon sign (no text)
        d.ellipse(b(760, 140, 820, 200), outline=(80, 220, 240), width=lw(6))
        d.line(pts(860, 170, 1160, 170), fill=(80, 220, 240), width=lw(8))
        for lx in (560, 1360):  # street lamps with glow
            glow = Image.new("L", (DW, DH), 0)
            ImageDraw.Draw(glow).ellipse(b(lx - 160, 180, lx + 160, 500), fill=120)
            img.paste(Image.new("RGB", (DW, DH), (255, 210, 130)), (0, 0), glow.filter(ImageFilter.GaussianBlur(50 * k)))
            d = ImageDraw.Draw(img)
            d.rectangle(b(lx - 8, 300, lx + 8, 780), fill=(40, 40, 50))
            d.ellipse(b(lx - 26, 290, lx + 26, 330), fill=(255, 230, 160))
        d.rectangle(b(0, 760, 1920, 1080), fill=(40, 40, 50))       # wet street
        for x in range(0, 1920, 200):
            d.rectangle(b(x + 40, 900, x + 140, 912), fill=(220, 200, 120))
    elif kind == "park":
        vgrad((140, 196, 240), (210, 232, 245), 0, 640)
        rng = random.Random(30)
        for _ in range(6):  # clouds
            x, y = rng.uniform(0, 1920), rng.uniform(60, 260)
            for j in range(4):
                d.ellipse(b(x + j * 50 - 70, y - 30 + (j % 2) * 15, x + j * 50 + 50, y + 40), fill=(250, 252, 255))
        d.rectangle(b(0, 600, 1920, 1080), fill=(110, 170, 90))
        for tx in (160, 520, 1420, 1780):  # trees
            d.rectangle(b(tx - 22, 380, tx + 22, 660), fill=(110, 80, 56))
            for j in range(5):
                d.ellipse(b(tx - 160 + rng.uniform(-30, 30), 180 + j * 40, tx + 160 + rng.uniform(-30, 30), 420 + j * 20),
                          fill=rng.choice([(70, 140, 70), (84, 156, 80), (60, 124, 62)]))
        d.polygon(pts(820, 1080, 1100, 1080, 1010, 600, 910, 600), fill=(220, 204, 170))  # path
        for bx in (300, 1620):  # benches
            d.rectangle(b(bx - 120, 700, bx + 120, 720), fill=(140, 96, 60))
            d.rectangle(b(bx - 120, 650, bx + 120, 668), fill=(140, 96, 60))
            for lx in (bx - 100, bx + 100):
                d.rectangle(b(lx - 6, 720, lx + 6, 770), fill=(60, 60, 64))
    elif kind == "night_office":
        # office lobby after hours: glass doors onto the night, exit sign, reception desk with screens
        d.rectangle(b(0, 0, 1920, 1080), fill=(58, 62, 70))
        d.rectangle(b(0, 0, 1920, 90), fill=(44, 46, 52))
        for lx in (300, 960, 1620):  # ceiling lights
            d.rounded_rectangle(b(lx - 140, 30, lx + 140, 52), radius=int(10 * k), fill=(226, 232, 240))
        d.rectangle(b(560, 180, 1360, 820), fill=(30, 34, 44))           # glass doors + windows
        for x in range(560, 1361, 200):
            d.rectangle(b(x - 8, 180, x + 8, 820), fill=(96, 100, 110))
        d.rectangle(b(560, 172, 1360, 188), fill=(96, 100, 110))
        rng = random.Random(41)
        for _ in range(40):  # lights outside
            x, y = rng.uniform(580, 1340), rng.uniform(420, 600)
            d.ellipse(b(x - 4, y - 4, x + 4, y + 4), fill=rng.choice([(250, 210, 120), (200, 220, 250)]))
        d.line(pts(860, 520, 860, 640), fill=(140, 144, 154), width=lw(6))   # door handles
        d.line(pts(1060, 520, 1060, 640), fill=(140, 144, 154), width=lw(6))
        d.rectangle(b(900, 110, 1020, 160), fill=(30, 120, 60))          # exit sign (no text)
        d.rectangle(b(915, 122, 1005, 148), fill=(90, 220, 130))
        d.rectangle(b(1420, 560, 1900, 820), fill=(92, 72, 56), outline=(60, 46, 36), width=lw(5))   # reception desk
        for mx in (1500, 1700):
            d.rectangle(b(mx - 70, 450, mx + 70, 540), fill=(24, 26, 34), outline=(80, 84, 94), width=lw(4))
            d.rectangle(b(mx - 58, 462, mx + 58, 528), fill=(70, 130, 190))
            d.rectangle(b(mx - 8, 540, mx + 8, 560), fill=(50, 52, 60))
        d.rectangle(b(60, 300, 380, 560), fill=(46, 50, 60), outline=(80, 84, 94), width=lw(5))      # wall art panel
        d.ellipse(b(150, 350, 290, 490), outline=(120, 190, 120), width=lw(8))
        d.rectangle(b(0, 820, 1920, 1080), fill=(150, 150, 146))         # polished floor
        for x in range(-300, 1920, 240):
            d.line(pts(x, 1080, x + 160, 820), fill=(136, 136, 132), width=lw(3))
        d.rectangle(b(560, 840, 1360, 900), fill=(168, 170, 168))        # door reflection
    elif kind == "hospital":
        # hospital room: pale green wall, curtain track, monitor on an arm, window blinds
        d.rectangle(b(0, 0, 1920, 1080), fill=(206, 222, 214))
        d.rectangle(b(0, 0, 1920, 60), fill=(232, 236, 232))
        d.line(pts(0, 90, 1920, 90), fill=(170, 176, 176), width=lw(8))      # curtain track
        for x in range(0, 520, 46):                                           # curtain
            d.rectangle(b(x, 96, x + 40, 900), fill=(118, 170, 178) if (x // 46) % 2 else (128, 180, 188))
        d.rectangle(b(1380, 160, 1780, 520), fill=(232, 240, 246), outline=(200, 206, 206), width=lw(10))  # window
        for y in range(180, 510, 26):
            d.line(pts(1390, y, 1770, y), fill=(206, 214, 220), width=lw(6))
        d.line(pts(700, 120, 820, 200), fill=(150, 156, 160), width=lw(10))   # monitor arm
        d.rounded_rectangle(b(760, 180, 1010, 360), radius=int(14 * k), fill=(44, 50, 56), outline=(120, 126, 130), width=lw(6))
        d.rectangle(b(780, 200, 990, 340), fill=(18, 28, 30))
        d.line(pts(790, 270, 830, 270, 845, 230, 860, 300, 875, 270, 980, 270), fill=(80, 230, 120), width=lw(4))
        d.line(pts(790, 315, 980, 315), fill=(240, 200, 80), width=lw(3))
        d.rectangle(b(0, 900, 1920, 1080), fill=(196, 200, 196))              # floor
        d.rectangle(b(1100, 620, 1420, 760), fill=(220, 224, 228), outline=(160, 166, 170), width=lw(5))  # bedside table
        d.rectangle(b(1130, 520, 1330, 640), fill=(40, 44, 52))               # laptop
        d.rectangle(b(1145, 535, 1315, 625), fill=(90, 120, 170))
    elif kind == "gradient":
        vgrad(rgb(s["bg_color2"]), rgb(s["bg_color"]))
    # "plain" falls through with the solid bg_color

    img = img.resize((round(DW / SS), round(DH / SS)), Image.LANCZOS)
    l, t = (img.width - W) // 2, (img.height - H) // 2
    img = img.crop((l, t, l + W, t + H))
    if s.get("style", "shaded") != "flat":
        img = img.filter(ImageFilter.GaussianBlur(max(0.8, W / 1920 * 1.3)))  # gentle depth of field
        vig = Image.new("L", (W, H), 0)
        ImageDraw.Draw(vig).ellipse([-W * 0.15, -H * 0.2, W * 1.15, H * 1.2], fill=255)
        vig = vig.filter(ImageFilter.GaussianBlur(min(W, H) * 0.12))
        dark = img.point(lambda v: int(v * 0.72))
        img = Image.composite(img, dark, vig)
    return img


# ------------------------------------------------------------------ plants

def _leaflet(d, k, cx, cy, length, width, ang, col):
    ca, sa = math.cos(ang), math.sin(ang)
    pts_ = []
    for i in range(20):
        t = i / 19 * 2 * math.pi
        lx = math.cos(t) * length / 2
        ly = math.sin(t) * width / 2 * (1 - 0.6 * abs(math.cos(t)) ** 3)
        x, y = cx + (lx + length / 2) * ca - ly * sa, cy + (lx + length / 2) * sa + ly * ca
        pts_.append((x * k, y * k))
    d.polygon(pts_, fill=col)


def fan_leaf(d, k, x, y, size, ang, col):
    """Palmate leaf: 7 slender leaflets fanned out from one point."""
    for j, (spread, ln) in enumerate(((0, 1.0), (-0.42, 0.85), (0.42, 0.85), (-0.85, 0.65), (0.85, 0.65), (-1.2, 0.4), (1.2, 0.4))):
        _leaflet(d, k, x, y, size * ln, size * 0.2 * ln, ang + spread, col)


def plant(d, k, x, y, sc, rng):
    """A tall field plant, base at (x, y), scaled by sc (1 = foreground)."""
    h = 330 * sc
    greens = [(46, 110, 44), (58, 128, 52), (38, 96, 40), (70, 140, 60)]
    d.line([(x * k, y * k), (x * k, (y - h) * k)], fill=(70, 110, 50), width=max(1, int(4 * sc * k)))
    levels = 7
    for i in range(levels):
        ly = y - h * (0.15 + 0.8 * i / levels)
        size = 120 * sc * (1.0 - i / levels * 0.65)
        for side in (-1, 1):
            ang = -math.pi / 2 + side * (0.95 - i * 0.06)
            fan_leaf(d, k, x, ly, size, ang, rng.choice(greens))
    fan_leaf(d, k, x, y - h, 70 * sc, -math.pi / 2, rng.choice(greens))  # top cola
    d.ellipse([(x - 10 * sc) * k, (y - h - 40 * sc) * k, (x + 10 * sc) * k, (y - h + 25 * sc) * k], fill=(90, 140, 70))


# ------------------------------------------------------------------ crowds

SKINS = [(245, 205, 170), (225, 180, 140), (190, 140, 100), (150, 100, 70), (110, 75, 55)]
HAIRS = [(40, 30, 25), (90, 60, 35), (200, 170, 110), (120, 120, 120), (20, 20, 20)]
SHIRTS = [(190, 40, 50), (40, 70, 150), (235, 235, 235), (180, 35, 45), (60, 60, 70)]


def person(d, k, x, y, sc, rng, back=False):
    """One audience member (head + shoulders). back=True: seen from behind."""
    def b(x0, y0, x1, y1):
        return [x0 * k, y0 * k, x1 * k, y1 * k]
    shirt = rng.choice(SHIRTS)
    d.rounded_rectangle(b(x - 52 * sc, y + 30 * sc, x + 52 * sc, y + 140 * sc), radius=int(30 * sc * k), fill=shirt)
    skin, hair = rng.choice(SKINS), rng.choice(HAIRS)
    d.ellipse(b(x - 30 * sc, y - 32 * sc, x + 30 * sc, y + 38 * sc), fill=hair if back else skin)
    if rng.random() < 0.5:  # red cap
        d.chord(b(x - 32 * sc, y - 40 * sc, x + 32 * sc, y + 14 * sc), 180, 360, fill=(200, 30, 40))
        if not back:
            d.ellipse(b(x - 34 * sc, y - 18 * sc, x + 34 * sc, y - 4 * sc), fill=(170, 25, 35))
    elif not back:
        d.chord(b(x - 31 * sc, y - 36 * sc, x + 31 * sc, y + 10 * sc), 180, 360, fill=hair)


def crowd_rows(d, k, rng, rows):
    for y, sc in rows:
        x = rng.uniform(-40, 10)
        while x < 1960:
            person(d, k, x, y + rng.uniform(-8, 8), sc * rng.uniform(0.9, 1.05), rng)
            x += 86 * sc * rng.uniform(0.85, 1.15)


def crowd_front(W, H):
    """Backs of heads along the bottom edge, in the background's design space."""
    k = max(W / 1920, H / 1080) * SS
    DW, DH = round(1920 * k), round(1080 * k)
    img = Image.new("RGBA", (DW, DH), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    rng = random.Random(21)
    x = -30
    while x < 1960:
        if not (720 < x < 1200):  # leave the middle clear so the speaker isn't hidden
            person(d, k, x, 1050 + rng.uniform(-10, 15), 1.6 * rng.uniform(0.9, 1.1), rng, back=True)
        x += 150 * rng.uniform(0.85, 1.15)
    img = img.resize((round(DW / SS), round(DH / SS)), Image.LANCZOS)
    l, t = (img.width - W) // 2, (img.height - H) // 2
    return img.crop((l, t, l + W, t + H))


# ------------------------------------------------------------------ look rules

def _allowed_values():
    """Read the 'a | b | c' option lists from the comments next to DEFAULTS in this file."""
    import re
    out = {}
    src = Path(__file__).read_text(encoding="utf-8")
    block = src[src.index("DEFAULTS = {"):src.index("\n}\n", src.index("DEFAULTS = {"))]
    for key, comment in re.findall(r'^\s*"(\w+)":[^#\n]*#\s*(.+)$', block, re.M):
        if "|" in comment:
            vals = [re.split(r"[\s(]", v.strip())[0] for v in comment.split("|")]
            out[key] = {v for v in vals if v and not v.startswith("<")}
    # also read the real options from the drawing code, so the list can't go stale
    code = {
        "background": r'kind == "(\w+)"|kind in \(([^)]*)\)',
        "hat": r'hat == "(\w+)"',
        "hair": r'\bh == "(\w+)"|s\["hair"\] == "(\w+)"',
        "outfit": r's\["outfit"\] == "(\w+)"',
        "prop": r'kind == "(\w+)" and behind|s\["prop"\] == "(\w+)"',
        "podium_style": r's\["podium_style"\] == "(\w+)"',
    }
    for key, pat in code.items():
        found = set()
        for m in re.findall(pat, src):
            for grp in (m if isinstance(m, tuple) else (m,)):
                found |= set(re.findall(r'(\w+)', grp))
        out.setdefault(key, set()).update(found)
    out["prop"] |= set(Character.HAND_PROPS) | {"belt", "none"}
    out["background"] -= out["prop"] | {"None", "plant"}   # prop code also uses `kind ==`
    out["background"] |= {"none", "plain"}
    return out


def check_look(spec: dict, built: "Character" = None) -> list[str]:
    """Look rules: catch typos and choices that won't read well. Returns warnings."""
    warn = []
    allowed = _allowed_values()
    for k, v in spec.items():
        if k in ("preset",):
            continue
        if k not in DEFAULTS:
            import difflib
            close = difflib.get_close_matches(k, list(DEFAULTS), n=1)
            warn.append(f"unknown option '{k}'" + (f" (did you mean '{close[0]}'?)" if close else ""))
            continue
        if k in allowed and isinstance(v, str) and not v.lower().endswith((".png", ".jpg", ".jpeg")) and v not in allowed[k] \
                and not (k == "rim_light" and v.startswith("#")):
            import difflib
            close = difflib.get_close_matches(v, sorted(allowed[k]), n=1)
            warn.append(f"{k}: '{v}' isn't an option" + (f" - did you mean '{close[0]}'?" if close else "")
                        + f" (options: {', '.join(sorted(allowed[k]))})")
    for k in [k for k in spec if k.endswith("color") or k in ("skin",)]:
        try:
            rgb(spec[k])
        except Exception:
            warn.append(f"{k}: can't read colour '{spec[k]}'")
    s = {**DEFAULTS, **spec}
    if built is not None and s["background"] not in ("none", None):
        # contrast: compare key colours with the background behind the character
        try:
            bg = background(s, 320, 180)
            if bg is not None:
                region = bg.crop((100, 30, 220, 180)).resize((1, 1), Image.BOX).getpixel((0, 0))
                def dist(c):
                    return sum((a - b) ** 2 for a, b in zip(c, region)) ** 0.5
                for label, col in (("outfit", rgb(s["outfit_color"])), ("skin", rgb(s["skin"])),
                                   ("hat", rgb(s["hat_color"]) if s["hat"] != "none" else None),
                                   ("hair", rgb(s["hair_color"]) if s["hair"] != "none" else None)):
                    if col is not None and dist(col) < 55:
                        warn.append(f"{label} colour is very close to the background; it may blend in")
        except Exception:
            pass
    if s["hat"] != "none" and s["hair"] in ("afro", "swept", "spiky") and s["hat"] not in ("beanie", "bandana"):
        warn.append(f"'{s['hat']}' over '{s['hair']}' hair can look odd; beanie/bandana or no hair works better")
    if s["prop"] in ("mic", "cup", "bag", "phone", "handset") and s["podium"]:
        warn.append("a hand prop and a podium both sit at chest height; the prop may be hidden")
    return warn


# ------------------------------------------------------------------ CLI

def load_spec(name_or_path: str) -> dict:
    """Load a spec file or preset. A spec may say {"preset": "alien_cowboy", ...overrides}."""
    p = Path(name_or_path)
    if not p.exists():
        p = PRESETS / f"{name_or_path}.json"
    spec = json.loads(p.read_text(encoding="utf-8-sig"))
    if "preset" in spec:
        base = load_spec(spec.pop("preset"))
        spec = {**base, **spec}
    return spec


def build(spec: dict, out: str | Path | None = None) -> Path:
    out = Path(out) if out else ROOT / "assets" / "characters" / spec.get("name", "character")
    ch = Character(spec)
    for w in check_look(spec, ch):
        print(f"   look check: {w}")
    return ch.build(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--preset", help="Name of a preset in characters/")
    ap.add_argument("--spec", help="Path to a character JSON file")
    ap.add_argument("--set", nargs="*", default=[], metavar="KEY=VALUE", help="Override spec keys")
    ap.add_argument("--out", help="Output rig folder")
    ap.add_argument("--list", action="store_true", help="List presets")
    a = ap.parse_args()
    if a.list:
        for p in sorted(PRESETS.glob("*.json")):
            print(p.stem)
        return
    if not (a.preset or a.spec):
        ap.error("give --preset or --spec")
    spec = load_spec(a.spec or a.preset)
    for kv in a.set:
        k, v = kv.split("=", 1)
        spec[k] = json.loads(v) if v in ("true", "false") or v.replace(".", "").isdigit() else v
    out = build(spec, a.out)
    print(f"Built '{spec.get('name')}' -> {out}")


if __name__ == "__main__":
    sys.exit(main())
