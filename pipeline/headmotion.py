"""Layer 1 of the animation upgrade: the head moves on its own.

The head, face parts (eyes, brows, mouth) and anything behind the head (long hair)
are drawn as one group that turns on a neck pivot, separately from the torso.
Motion comes from the audio, so no input is needed:
  - idle sway: a slow, slight side-to-side tilt at all times
  - phrase tilt: each new phrase settles into a fresh head angle
  - nods: a quick dip on each emphasised syllable (sudden jump in loudness)
  - lean-in: the head grows a touch when the voice is loud, like leaning toward the camera
"""
import math
import random

from PIL import Image


def generate_head_motion(volumes: list[float], mouths: list[str], fps: int = 30, seed: int = 7,
                         energy: float = 1.0) -> list[tuple[float, float, float]]:
    """Per frame (angle_degrees, dy_pixels_at_1080p, scale). energy scales everything."""
    rng = random.Random(seed)
    n = len(volumes)
    out = []
    tilt, target = 0.0, 0.0
    silent_run = 0
    nod_t = None          # frames since the current nod started
    cooldown = 0
    lean = 0.0
    phase = rng.uniform(0, 6.28)
    side = rng.choice((-1, 1))
    for f in range(n):
        v = volumes[f]
        talking = mouths[f] != "X" if f < len(mouths) else v > 0.08
        # new phrase after a pause: pick a fresh tilt, alternating sides most of the time
        if talking and silent_run >= int(0.35 * fps):
            side = -side if rng.random() < 0.75 else side
            target = side * rng.uniform(2.5, 6.0)
        silent_run = 0 if talking else silent_run + 1
        if silent_run > int(1.2 * fps):
            target *= 0.97  # drift back toward upright when quiet for a while
        tilt += (target - tilt) * 0.07
        # nods on emphasis
        prev = volumes[f - 3] if f >= 3 else 0.0
        if cooldown <= 0 and v > 0.45 and v - prev > 0.22:
            nod_t, cooldown = 0, int(0.45 * fps)
        cooldown -= 1
        dy = 0.0
        nod_tilt = 0.0
        if nod_t is not None:
            p = nod_t / (0.32 * fps)
            if p >= 1:
                nod_t = None
            else:
                dy = 11 * math.sin(math.pi * p)          # dip down and back up
                nod_tilt = -1.2 * math.sin(math.pi * p) * side
                nod_t += 1
        lean += ((v if talking else 0.0) - lean) * 0.12
        sway = 1.1 * math.sin(2 * math.pi * f / (fps * 4.3) + phase)
        angle = (tilt + nod_tilt + sway) * energy
        out.append((angle, dy * energy, 1.0 + 0.035 * lean * energy))
    return out


class HeadGroup:
    """Builds the head+face image once per (mood, blink, mouth) and turns it per frame."""

    def __init__(self, rig):
        self.rig = rig
        self.cache = {}

    def compose(self, parts, mood: str, blink: bool, mouth: str, gaze: int = 0):
        key = (mood, blink, mouth, gaze)
        if key not in self.cache:
            eyes = parts["eyes_blink" if blink else "eyes_open"]
            base = self.rig.parts["neutral"]
            if gaze and not blink and parts["eyes_open"] is base["eyes_open"]:  # mood keeps normal eyes
                eyes = base.get("eyes_left" if gaze < 0 else "eyes_right") or eyes
            layers = [parts["head"], eyes]
            if parts["brows"] is not None:
                layers.append(parts["brows"])
            rest = parts.get("mouth_rest")
            layers.append(rest if rest is not None and mouth in ("X", "A") else self.rig.mouths[mouth])
            x0 = min(L.x for L in layers)
            y0 = min(L.y for L in layers)
            x1 = max(L.x + L.img.width for L in layers)
            y1 = max(L.y + L.img.height for L in layers)
            img = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0))
            for L in layers:
                img.alpha_composite(L.img, (L.x - x0, L.y - y0))
            self.cache[key] = (img, x0, y0)
        return self.cache[key]


class TransformCache:
    """Reuses turned/scaled head images. Angles are rounded to 0.25 degrees and scales to
    0.5%, which is invisible but lets most frames reuse an earlier result."""

    def __init__(self, limit: int = 600):
        self.limit, self.store = limit, {}

    def get(self, key, img, x0, y0, pivot, angle, sx, sy, new_pivot, fast=False):
        a = round(angle * 4) / 4
        qx, qy = round(sx * 200) / 200, round(sy * 200) / 200
        k = (key, a, qx, qy)
        hit = self.store.get(k)
        if hit is None:
            timg, tx, ty = transform(img, x0, y0, pivot, a, qx, qy, pivot, fast=fast)
            hit = (timg, tx - pivot[0], ty - pivot[1])   # offset relative to the pivot
            if len(self.store) >= self.limit:
                self.store.pop(next(iter(self.store)))
            self.store[k] = hit
        timg, ox, oy = hit
        return timg, round(new_pivot[0] + ox), round(new_pivot[1] + oy)


def transform(img, x0: int, y0: int, pivot: tuple[float, float], angle: float,
              sx: float, sy: float, new_pivot: tuple[float, float], fast: bool = False):
    """Rotate `img` (placed at x0,y0) about `pivot`, scale it, and move the pivot to
    new_pivot. Returns (image, x, y) for pasting."""
    px, py = pivot[0] - x0, pivot[1] - y0
    if abs(sx - 1) > 0.002 or abs(sy - 1) > 0.002:
        img = img.resize((max(1, round(img.width * sx)), max(1, round(img.height * sy))), Image.BILINEAR)
        px, py = px * sx, py * sy
    if abs(angle) > 0.05:
        # pad so corners survive the turn, then rotate about the (padded) pivot
        pad = int(max(img.width, img.height) * 0.12) + 4
        padded = Image.new("RGBA", (img.width + 2 * pad, img.height + 2 * pad), (0, 0, 0, 0))
        padded.paste(img, (pad, pad))
        img = padded.rotate(angle, resample=Image.NEAREST if fast else Image.BILINEAR, center=(px + pad, py + pad))
        px, py = px + pad, py + pad
    return img, round(new_pivot[0] - px), round(new_pivot[1] - py)


MOOD_POSES = {
    "angry": ("point", "fist", "punch", "point_l", "finger_wag"),
    "happy": ("open", "wave", "thumbs_up", "celebrate", "clap"),
    "sad": ("shrug", "cross", "facepalm"),
    "surprised": ("open", "hands_up", "shrug"),
    "smug": ("steeple", "hips", "thumbs_up", "chin"),
    "scared": ("hands_up", "facepalm", "open"),
    "confused": ("head_scratch", "shrug", "chin"),
    "disgusted": ("facepalm", "hands_up", "cross"),
    "sleepy": ("chin", "cross"),
    "laugh": ("clap", "facepalm", "point"),
    "neutral": ("point", "open", "fist", "point_l", "shrug", "count", "steeple"),
}
FRONT_POSES = ("facepalm", "salute", "chin", "head_scratch")


def is_front(name):
    """Arm image names are a pose or pose_s1..s4 (in-betweens)."""
    if not name:
        return False
    base = name[:-3] if name[-3:] in ("_s1", "_s2", "_s3", "_s4") else name
    return base in FRONT_POSES


RISE = ["s1", "s2", "s3", "s4"]     # in-between images on the way up (s4 = overshoot)
FALL = ["s3", "s2", "s1"]


GESTURE_RATES = {  # (seconds between auto gestures, loudness needed, jump needed)
    "calm": (11.0, 0.8, 0.45),
    "normal": (7.0, 0.7, 0.38),
    "lively": (2.5, 0.6, 0.3),
}


def generate_gestures(volumes, mouths, fps=30, seed=11, poses=None, moods=None, timed=None, auto=True, rate="calm"):
    """Per frame: an arm image name (e.g. "point_s2", "point") or None.

    Auto: on strong emphasis while talking, a pose that suits the mood rises in, holds
    ~1-1.6 s and drops away; at least ~2 s between gestures, never the same twice in a row.
    timed: [(seconds, pose, hold_seconds)] placed exactly, overriding auto around them."""
    rng = random.Random(seed)
    n = len(volumes)
    have = set(poses or [])
    holding = "hold" in have
    have.discard("hold")
    timed_ok = set(have)
    if holding:  # right hand is busy with a prop: auto gestures use the free hand / both open
        have &= {"point_l", "open", "shrug"}
    runs = []   # (start_frame, hold_frames, pose)
    for t, pose, hold in (timed or []):
        if pose in timed_ok:
            runs.append((int(t * fps), int(hold * fps), pose))
    if auto:
        taken = [(a, a + h) for a, h, _ in runs]
        cool, last, f = int(1.0 * fps), None, 0
        while f < n:
            v = volumes[f]
            talking = f < len(mouths) and mouths[f] != "X"
            base = min(volumes[max(0, f - int(0.4 * fps)):f] or [0.0])
            gap_s, need_v, need_jump = GESTURE_RATES.get(rate, GESTURE_RATES["calm"])
            if cool <= 0 and talking and v > need_v and v - base > need_jump:
                hold = int(rng.uniform(1.0, 1.6) * fps)
                if all(f + hold + 8 < a or f > b + 8 for a, b in taken):
                    mood = moods[f] if moods else "neutral"
                    pool = [p for p in MOOD_POSES.get(mood, MOOD_POSES["neutral"]) if p in have and p != last]
                    if pool:
                        pose = rng.choice(pool)
                        runs.append((f, hold, pose))
                        last = pose
                        f += hold
                        cool = int(gap_s * fps)
                        continue
            cool -= 1
            f += 1
    out = ["hold" if holding else None] * n
    for a, hold, pose in sorted(runs):
        seq = [f"{pose}_{s_}" for s_ in RISE] + [pose] * max(1, hold - len(RISE) - len(FALL)) + [f"{pose}_{s_}" for s_ in FALL]
        for k, name in enumerate(seq):
            if 0 <= a + k < n:
                out[a + k] = name
    return out
