"""Layer 2 of the animation upgrade: a virtual camera over the finished frame.

All moves are planned from the audio up front, then applied per frame as one crop+resize:
  - drift:     the shot is always ~3% zoomed and floats slowly, so it never looks locked off
  - punch-in:  on big emphasis, push in toward the speaker's face, hold, ease back out
  - shake:     short decaying jolt on sudden impact sounds (opt-in: punches, slams)
  - cuts:      in scenes, hard cuts between the wide shot and a close-up of the speaker
Captions are drawn after the camera, so they stay put.
"""
import math
import random

from PIL import Image

STYLES = {
    # drift: size of the slow pans; punch/max zoom: how hard punch-ins push; gap: minimum seconds
    # between punch-ins; pan: seconds for one slow left-right sweep. Less is more: the default
    # ("auto") is a slow sideways drift with rare, gentle push-ins so the mouths stay the focus.
    #        drift  punch  max zoom  gap   pan
    "calm":  (0.5,  0.0,   0.0,      99,   30),
    "auto":  (0.7,  0.5,   0.06,     8.0,  24),
    "lively": (1.0, 1.0,   0.11,     2.6,  13),   # the old default
    "wild":  (1.4,  1.5,   0.16,     2.0,  11),
}


def _ease(p: float) -> float:
    p = max(0.0, min(1.0, p))
    return p * p * (3 - 2 * p)


def plan_camera(volumes: list[float], fps: int, size: tuple[int, int],
                focus=None, style: str = "auto", shake: bool = False,
                shots: list[tuple[float, float, float]] | None = None, seed: int = 3,
                life: bool = False, moods: list[str] | None = None):
    """Per-frame camera: list of (zoom, centre_x, centre_y, shake_dx, shake_dy).

    focus(f) -> (x, y) of the face to push toward (default: upper middle of frame).
    shots: optional [(start_s, zoom, focus_x, focus_y)] hard cuts (from plan_cuts).
    """
    W, H = size
    if style == "off":
        return None
    drift_k, punch_k, punch_max, gap, pan = STYLES.get(style, STYLES["auto"])
    rng = random.Random(seed)
    n = len(volumes)
    focus = focus or (lambda f: (W / 2, H * 0.42))

    # punch-ins: strong emphasis = loud AND a clear jump over the last half second
    punches = []
    cool = 0
    win = int(0.5 * fps)
    for f in range(n):
        v = volumes[f]
        base = min(volumes[max(0, f - win):f] or [0.0])
        if punch_k > 0 and cool <= 0 and v > 0.85 and v - base > 0.45:
            punches.append(f)
            cool = int(gap * fps)
        cool -= 1

    # shakes: very sudden jumps (impacts)
    shakes = []
    if shake:
        cool = 0
        for f in range(2, n):
            if cool <= 0 and volumes[f] > 0.6 and volumes[f] - volumes[f - 2] > 0.45:
                shakes.append(f)
                cool = int(0.3 * fps)
            cool -= 1

    push_max = punch_max * punch_k
    if life and style != "calm":
        # phase 2: one slow, deliberate push per beat (the strongest moment, ~12 s apart),
        # with a short hold before big reactions, instead of a push on every loud jump
        from pipeline.life import emphasis_beats
        punches = [f + round(d * fps) for f, d in emphasis_beats(volumes, fps, moods)]
        push_max = {"auto": 0.07, "lively": 0.09, "wild": 0.12}.get(style, 0.07)

    shot_frames = sorted((int(t * fps), z, fx, fy) for t, z, fx, fy in (shots or []))
    out = []
    si = -1
    for f in range(n):
        t = f / fps
        # base framing: wide, or the current cut
        while si + 1 < len(shot_frames) and shot_frames[si + 1][0] <= f:
            si += 1
        if si >= 0:
            _, z0, fx0, fy0 = shot_frames[si]
        else:
            z0, fx0, fy0 = 1.0, W / 2, H / 2
        # slow, mostly sideways pans; barely any vertical float or zoom breathing
        z = z0 * (1.04 + 0.005 * math.sin(2 * math.pi * t / (pan * 1.7)) * drift_k)
        cx = fx0 + W * 0.014 * drift_k * math.sin(2 * math.pi * t / pan)
        cy = fy0 + H * 0.003 * drift_k * math.sin(2 * math.pi * t / (pan * 1.3) + 1.0)

        # punch-in: snappy for lively/wild; a slow gentle push for auto
        tin, hold, tout = (0.15, 0.45, 0.9) if style in ("lively", "wild") else (0.5, 1.0, 1.6)
        if life:
            tin, hold, tout = (0.8, 1.2, 1.6)
        amt = 0.0
        for p0 in punches:
            d = (f - p0) / fps
            if 0 <= d < tin + hold + tout:
                a = _ease(d / tin) if d < tin else (1.0 if d < tin + hold else 1 - _ease((d - tin - hold) / tout))
                amt = max(amt, a)
        if amt > 0:
            fxp, fyp = focus(f)
            z *= 1 + push_max * amt
            cx += (fxp - cx) * 0.45 * amt
            cy += (fyp - cy) * 0.45 * amt

        if life and si < 0 and t < 2.0:   # story framing: open a touch wider, settle in 2 s
            z = 1 + (z - 1) * _ease(t / 2.0)

        # shake: ~0.35 s, decaying, random direction each frame
        sdx = sdy = 0.0
        for s0 in shakes:
            d = (f - s0) / fps
            if 0 <= d < 0.35:
                amp = (1 - d / 0.35) ** 2 * H * 0.016
                sdx += rng.uniform(-1, 1) * amp
                sdy += rng.uniform(-1, 1) * amp
        out.append((z, cx, cy, sdx, sdy))
    return out


def plan_cuts(turns: list[tuple[float, float, str]], head_points: dict, size: tuple[int, int],
              close_zoom: float = 1.45, min_turn: float = 2.5, max_hold: float = 5.0):
    """Shots for a scene: short turns stay wide; long turns alternate wide/close-up,
    and very long turns are split so no shot holds longer than ~max_hold seconds.
    head_points[name] = (x, y) of that character's face in the wide shot."""
    W, H = size
    shots = []
    close = False
    for a, b, name in turns:
        if b - a < min_turn or name not in head_points:
            shots.append((a, 1.0, W / 2, H / 2))
            close = False
            continue
        t = a
        while t < b - 0.5:
            seg_end = min(b, t + max_hold)
            if close:
                hx, hy = head_points[name]
                shots.append((t, close_zoom, hx, hy + H * 0.06))
            else:
                shots.append((t, 1.0, W / 2, H / 2))
            close = not close
            t = seg_end
    return shots


def apply_camera(frame: Image.Image, cam: tuple) -> Image.Image:
    """Crop the camera's view out of `frame` and scale it back to full size."""
    z, cx, cy, sdx, sdy = cam
    W, H = frame.size
    hw, hh = W / (2 * z), H / (2 * z)
    cx = min(max(cx + sdx, hw), W - hw)   # keep the view inside the picture
    cy = min(max(cy + sdy, hh), H - hh)
    box = (cx - hw, cy - hh, cx + hw, cy + hh)
    return frame.resize((W, H), Image.BILINEAR, box=box)   # ~6x faster than transform()
