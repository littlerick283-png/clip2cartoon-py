"""Layered sets at render time: parallax, the near layer over the character, twinkling lights,
and the set's light on the character (a soft key shadow plus a coloured rim on the lit side).

Used when a render asks for layered sets (--sets layered, or "sets": "layered" in a scene) and
the character's background has a layered version (tools/sets.py). Anything else keeps the flat
background.png exactly as before.

Parallax: the camera crops the finished frame, so everything drawn into it moves together.
To make a layer move less (far) or more (near) than the character, it is pre-shifted by
(1 - depth) times the camera's offset from centre before the camera is applied.
"""
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parent.parent


class _Piece:
    """A layer cropped to its visible pixels, positioned in padded (margin) coordinates."""

    def __init__(self, img: Image.Image):
        box = img.getbbox() or (0, 0, 1, 1)
        self.img = img.crop(box)
        self.x, self.y = box[0], box[1]


class Backdrop:
    def __init__(self, set_dir: Path, size: tuple[int, int]):
        set_dir = Path(set_dir)
        meta = json.loads((set_dir / "set.json").read_text(encoding="utf-8"))
        self.W, self.H = size
        self.m = int(meta["margin"])
        self.depth = meta["depth"]
        self.light = meta["light"]
        self.kind = meta["kind"]
        self.far = Image.open(set_dir / "far.png").convert("RGB")
        self.mid = _Piece(Image.open(set_dir / "mid.png").convert("RGBA")) if (set_dir / "mid.png").exists() else None
        self.near = _Piece(Image.open(set_dir / "near.png").convert("RGBA")) if (set_dir / "near.png").exists() else None
        self.bloom = None
        self.glows = []
        for i, p in enumerate(sorted(set_dir.glob("glow_*.png"))):
            pc = _Piece(Image.open(p).convert("RGBA"))
            if pc.img.getbbox():
                self.glows.append((pc, pc.img.getchannel("A"), i * math.pi + 0.7 * i, {}))

    def add_bloom(self) -> None:
        """Phase 2 finish: soft glow around the set's brightest lights, on the mid plane."""
        from pipeline.finish import bloom_layer
        flat = self.far.convert("RGBA")
        if self.mid is not None:
            flat.alpha_composite(self.mid.img, (self.mid.x, self.mid.y))
        for pc, _a, _p, _c in self.glows:
            flat.alpha_composite(pc.img, (pc.x, pc.y))
        b = bloom_layer(flat, radius=max(4, min(self.W, self.H) / 1080 * 26))
        self.bloom = _Piece(b) if b is not None and b.getbbox() else None

    def saturate(self, sat: float) -> None:
        """Bake a grade's saturation into the set's layers (cheaper than per frame)."""
        if abs(sat - 1) < 1e-3:
            return
        from pipeline.grade import saturate
        self.far = saturate(self.far, sat)
        for pc in (self.mid, self.near):
            if pc is not None:
                pc.img = saturate(pc.img, sat)
        self.glows = [(pc, a, ph, c) for pc, a, ph, c in self.glows if not setattr(pc, "img", saturate(pc.img, sat))]

    # -------------------------------------------------------------- loading
    @classmethod
    def for_rig(cls, rig_dir, size: tuple[int, int]) -> "Backdrop | None":
        """The layered set for a rig's background at this canvas size, building it if needed."""
        from tools import sets
        rig_dir = Path(rig_dir)
        spec_p = rig_dir / "character.json"
        if not spec_p.exists():
            return None
        spec = json.loads(spec_p.read_text(encoding="utf-8"))
        if spec.get("background") not in sets.LIGHT:
            return None
        W, H = size
        out = rig_dir / f"set_{W}x{H}"
        meta_p = out / "set.json"
        src = Path(sets.__file__)
        stale = True
        if meta_p.exists():
            meta = json.loads(meta_p.read_text(encoding="utf-8"))
            stale = (meta.get("version") != sets.VERSION or meta.get("kind") != spec.get("background")
                     or meta.get("colors") != [spec.get("bg_color"), spec.get("bg_color2")]
                     or meta_p.stat().st_mtime < src.stat().st_mtime)
        if stale:
            print(f"   drawing layered set '{spec['background']}' ({W}x{H})...")
            sets.build_set(spec, W, H, out)
        return cls(out, size)

    # -------------------------------------------------------------- per frame
    def _shift(self, cam, depth):
        if cam is None:
            return 0, 0
        z, cx, cy, sdx, sdy = cam
        k = 1 - depth
        lim = self.m - 1
        sx = max(-lim, min(lim, round(k * (cx + sdx - self.W / 2))))
        sy = max(-lim, min(lim, round(k * (cy + sdy - self.H / 2))))
        return sx, sy

    def base(self, f: int, fps: int, cam=None) -> Image.Image:
        """Far + mid (+ lights) for frame f, as a canvas-size RGB image."""
        m = self.m
        sx, sy = self._shift(cam, self.depth["far"])
        frame = self.far.crop((m - sx, m - sy, m - sx + self.W, m - sy + self.H))
        sx, sy = self._shift(cam, self.depth["mid"])
        if self.mid is not None:
            p = self.mid
            frame.paste(p.img, (p.x - m + sx, p.y - m + sy), p.img)
        t = f / fps
        for pc, alpha, phase, cache in self.glows:
            # slow, uneven twinkle: two sines, 12 brightness steps (cached masks)
            v = 0.8 + 0.13 * math.sin(2 * math.pi * t / 2.3 + phase) + 0.07 * math.sin(2 * math.pi * t / 0.9 + 2 * phase)
            lvl = max(0, min(12, round(v * 12)))
            if lvl not in cache:
                cache[lvl] = alpha.point(lambda a, l_=lvl: a * l_ // 12)
            frame.paste(pc.img, (pc.x - m + sx, pc.y - m + sy), cache[lvl])
        if self.bloom is not None:
            p = self.bloom
            frame.paste(p.img, (p.x - m + sx, p.y - m + sy), p.img)
        return frame

    def draw_near(self, frame: Image.Image, cam=None) -> None:
        """The out-of-focus foreground object, over the character."""
        if self.near is None:
            return
        sx, sy = self._shift(cam, self.depth["near"])
        p = self.near
        frame.paste(p.img, (p.x - self.m + sx, p.y - self.m + sy), p.img)

    @property
    def shadow_dir(self) -> int:
        """Drop shadows fall away from the light: -1 = to the left."""
        return -1 if self.light.get("side") == "right" else 1


# ------------------------------------------------------------------ light on the character

def _pad(a, px, top, right, bottom, left):
    """Pad a 2-D alpha array; sides that touch the canvas edge continue (edge), others are empty."""
    out = np.pad(a, ((px, px), (px, px)), mode="constant")
    if top:
        out[:px, :] = out[px:px + 1, :]
    if bottom:
        out[-px:, :] = out[-px - 1:-px, :]
    if left:
        out[:, :px] = out[:, px:px + 1]
    if right:
        out[:, -px:] = out[:, -px - 1:-px]
    return out


def _light_layer(layer, canvas, cx, half_w, light, px):
    img = layer.img
    if img.width < 4 or img.height < 4:
        return
    W, H = canvas
    arr = np.asarray(img).astype(np.float32)
    rgb, a = arr[..., :3], arr[..., 3]
    side = 1 if light.get("side", "right") == "right" else -1
    # key: soft shadow growing toward the side away from the light (tinted, not grey)
    xs = layer.x + np.arange(img.width, dtype=np.float32)
    t = np.clip((side * (cx - xs) + 0.15 * half_w) / (1.3 * half_w), 0, 1)
    t = t * t * (3 - 2 * t) * 0.30
    sh = np.array(light.get("shadow", (110, 110, 140)), np.float32) / 255
    rgb = rgb * (1 - t[None, :, None]) + rgb * sh[None, None, :] * t[None, :, None]
    # rim: coloured edge on the lit side and the top
    touch = (layer.y <= 0, layer.x + img.width >= W, layer.y + img.height >= H, layer.x <= 0)
    pa = _pad(a, px, *touch)
    dx = px if side > 0 else -px
    shifted = pa[px - px // 2: px - px // 2 + a.shape[0], px + dx: px + dx + a.shape[1]]
    band = np.clip(a - shifted, 0, 255)
    band_img = Image.fromarray(band.astype(np.uint8)).filter(ImageFilter.GaussianBlur(max(1, px * 0.45)))
    band = np.asarray(band_img).astype(np.float32) / 255 * (a / 255) * 0.5
    rc = np.array(light.get("rim", (255, 240, 220)), np.float32)
    lit = 255 - (255 - rgb) * (255 - rc[None, None, :]) / 255
    rgb = rgb + (lit - rgb) * band[..., None]
    arr[..., :3] = np.clip(rgb, 0, 255)
    layer.img = Image.fromarray(arr.astype(np.uint8), "RGBA")


def _saturate(layer, sat):
    from pipeline.grade import saturate
    layer.img = saturate(layer.img, sat)


class _PreparedArms(dict):
    """Arm poses, lit and saturated the first time each one is drawn (most poses never are)."""

    def __init__(self, arms, fn):
        super().__init__(arms)
        self._fn, self._done = fn, set()

    def __getitem__(self, k):
        L = super().__getitem__(k)
        if k not in self._done:
            self._done.add(k)
            self._fn(L)
        return L


def light_rig(rig, light: dict | None = None, sat: float = 1.0) -> None:
    """Prepare a loaded Rig for a layered set and/or a colour grade, in place:
    the set's light on the body, head and hair (and arms), and the grade's saturation on every layer."""
    W, H = rig.size
    neutral = rig.parts["neutral"]
    head = neutral.get("head")
    cx = rig.head_pivot[0] if rig.head_pivot is not None else W / 2
    half_w = (head.img.width / 2) if head is not None else neutral["body"].img.width / 3
    px = max(3, round(min(W, H) / 1080 * 12))
    do_sat = abs(sat - 1) > 1e-3

    def prep(L, lit):
        if light is not None and lit:
            _light_layer(L, (W, H), cx, half_w, light, px)
        if do_sat:
            _saturate(L, sat)

    seen = set()
    for parts in rig.parts.values():
        for key, L in parts.items():
            if L is not None and id(L) not in seen:
                seen.add(id(L))
                prep(L, key in ("body", "head", "head_back"))
    for L in rig.mouths.values():
        if id(L) not in seen:
            seen.add(id(L))
            prep(L, False)
    if rig.chain is not None and id(rig.chain) not in seen:
        seen.add(id(rig.chain))
        prep(rig.chain, False)
    if rig.foreground is not None and id(rig.foreground) not in seen:
        prep(rig.foreground, False)
    if rig.arms and (light is not None or do_sat):
        rig.arms = _PreparedArms(rig.arms, lambda L: prep(L, True))
