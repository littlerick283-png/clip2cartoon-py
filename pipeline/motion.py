"""Layer 5 of the animation upgrade: characters move around the scene.

A character's "actions" in scene.json: [[seconds, "lunge"], [seconds, "knockback"], ...]
Each action is a short keyframed move; moves add together. Offsets are fractions of the
frame (x of width, y of height). "toward" means toward the middle of the frame.

  lunge      dart toward the middle and back           knockback  thrown away from the middle, recover
  hop        quick jump                                shake      tremble in place
  enter_left / enter_right   walk in from off-screen (hidden until then)
  exit_left / exit_right     walk out and stay gone
  step_in / step_back        move a little and stay there
  fall       drop out of frame and climb back          jump_in    spring up from below (hidden before)
  dodge      duck aside and back                       shove      small push backward
  bounce     excited hops (groove: one small dip, used for music beats)
  bounce     excited hops                              sink / rise   slump down and stay / come back up
  slide_in_left/right, slide_out_left/right   fast slides (no walking bob)
  move       [seconds, "move", x]: hop over to a new spot (x = 0..1 of the frame width) and stay
             there, e.g. an excited hype man changing places
"""
import math

ACTIONS = {
    #               keyframes (t_seconds, x, y) ; x>0 = toward the middle
    "lunge":     [(0, 0, 0), (0.14, 0.10, -0.01), (0.45, 0.10, 0), (0.85, 0, 0)],
    "knockback": [(0, 0, 0), (0.10, -0.13, -0.04), (0.22, -0.15, 0.02), (0.6, -0.12, 0), (1.2, 0, 0)],
    "hop":       [(0, 0, 0), (0.15, 0, -0.07), (0.32, 0, 0)],
    "step_in":   [(0, 0, 0), (0.5, 0.07, 0)],
    "step_back": [(0, 0, 0), (0.5, -0.07, 0)],
    "fall":      [(0, 0, 0), (0.12, 0, -0.03), (0.45, 0.02, 0.75), (1.6, 0.02, 0.75), (2.1, 0, 0)],   # drops out of frame, climbs back
    "jump_in":   [(0, 0, 0.8), (0.3, 0, -0.06), (0.45, 0, 0.02), (0.6, 0, 0)],
    "dodge":     [(0, 0, 0), (0.12, -0.09, 0.02), (0.5, -0.09, 0.02), (0.8, 0, 0)],
    "shove":     [(0, 0, 0), (0.08, -0.05, 0), (0.45, 0, 0)],
    "bounce":    [(0, 0, 0), (0.15, 0, -0.06), (0.3, 0, 0), (0.45, 0, -0.04), (0.6, 0, 0), (0.75, 0, -0.02), (0.9, 0, 0)],
    "groove":    [(0, 0, 0), (0.09, 0, 0.012), (0.26, 0, 0)],   # small dip on a music beat
    "sink":      [(0, 0, 0), (0.8, 0, 0.12)],          # slumps down and stays (defeated)
    "rise":      [(0, 0, 0.12), (0.6, 0, 0)],          # back up from a sink
}
STAYS = {"step_in", "step_back", "sink"}  # these keep their end position afterwards
WALKS = {"enter_left": (-0.75, 0), "enter_right": (0.75, 0), "exit_left": (0, -0.75), "exit_right": (0, 0.75)}
SLIDES = {"slide_in_left": (-0.75, 0), "slide_in_right": (0.75, 0), "slide_out_left": (0, -0.75), "slide_out_right": (0, 0.75)}
WALKS.update(SLIDES)
WALK_TIME = 0.9
MOVE_TIME = 0.75   # a "move" takes this long, in three small hops


def x_at(actions, t, x0):
    """Where a character stands at time t (fraction of the width) after any "move" actions."""
    pos = x0
    for a in sorted((a for a in actions or [] if a[1] == "move" and len(a) > 2), key=lambda a: float(a[0])):
        t0, target = float(a[0]), float(a[2])
        if t < t0:
            break
        rel = t - t0
        pos = pos + (target - pos) * _ease(rel / MOVE_TIME) if rel < MOVE_TIME else target
    return pos


def move_offset(actions, t, x0, W, H):
    """(dx, dy) pixels for "move" actions: sideways travel plus three little hops on the way."""
    dx = (x_at(actions, t, x0) - x0) * W
    dy = 0.0
    for a in actions or []:
        if a[1] == "move":
            rel = t - float(a[0])
            if 0 <= rel < MOVE_TIME:
                dy -= abs(math.sin(rel / MOVE_TIME * math.pi * 3)) * H * 0.035
    return dx, dy


def _ease(p):
    p = max(0.0, min(1.0, p))
    return p * p * (3 - 2 * p)


def _sample(keys, t):
    if t <= keys[0][0]:
        return keys[0][1], keys[0][2]
    for (t0, x0, y0), (t1, x1, y1) in zip(keys, keys[1:]):
        if t <= t1:
            p = _ease((t - t0) / (t1 - t0))
            return x0 + (x1 - x0) * p, y0 + (y1 - y0) * p
    return keys[-1][1], keys[-1][2]


def build_track(actions, n, fps, size, x_frac):
    """Per-frame (dx_pixels, dy_pixels, visible) for one character."""
    W, H = size
    toward = 1 if x_frac < 0.5 else -1
    out = []
    for f in range(n):
        t = f / fps
        dx = dy = 0.0
        visible = True
        for a in actions or []:
            t0, name = float(a[0]), a[1]
            rel = t - t0
            if name in ACTIONS:
                if 0 <= rel <= ACTIONS[name][-1][0]:
                    x, y = _sample(ACTIONS[name], rel)
                    dx += x * toward * W
                    dy += y * H
                    if name in ("step_in", "step_back"):
                        pass
                elif rel > 0 and name in STAYS:
                    dx += ACTIONS[name][-1][1] * toward * W
                    dy += ACTIONS[name][-1][2] * H
                elif rel < 0 and name == "jump_in" and not any(float(b[0]) < t0 for b in actions if b[1] != "jump_in"):
                    visible = False   # hidden until the jump-in
            elif name == "shake":
                if 0 <= rel <= 0.7:
                    dx += math.sin(rel * 2 * math.pi * 11) * W * 0.006 * (1 - rel / 0.7)
        # walks: the most recent walk that has started decides where the character is;
        # before any walk, they're off-screen only if their first walk is an entrance
        walks = sorted((float(a[0]), a[1]) for a in (actions or []) if a[1] in WALKS)
        if walks:
            started = [w for w in walks if w[0] <= t]
            if not started:
                x = WALKS[walks[0][1]][0]
            else:
                t0, name = started[-1]
                start, end = WALKS[name]
                rel = t - t0
                dur = 0.35 if name in SLIDES else WALK_TIME
                if rel < dur:
                    x = start + (end - start) * _ease(rel / dur)
                    if name not in SLIDES:
                        dy -= abs(math.sin(rel * math.pi * 5)) * H * 0.018   # walking bob
                else:
                    x = end
            dx += x * W
            visible = abs(x) < 0.74
        mdx, mdy = move_offset(actions, t, x_frac, W, H)
        dx += mdx
        dy += mdy
        out.append((round(dx), round(dy), visible))
    return out
