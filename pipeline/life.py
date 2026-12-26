"""Phase 2 "life": small secondary motion between the lines.

    breath_timeline  slow chest rise that follows the mood (faster when excited, slower and
                     deeper when sad), with a continuous phase so a mood change never jumps
    chain_swing      a neck chain follows the head's turn and the body's bounce a beat late,
                     then settles (a damped spring), in degrees about its pin at the neck
    emphasis_beats   the few moments worth a slow camera push: the strongest jump in loudness
                     or the start of a big mood, at most one every ~12 seconds

Everything is tuned low on purpose: a still character should barely move.
"""
import math

# breathing period (seconds) and depth (x the normal 3 px bob) per mood
BREATH = {"neutral": (3.6, 1.0), "happy": (3.0, 1.05), "laugh": (2.4, 1.2), "angry": (2.6, 1.2),
          "surprised": (2.8, 1.15), "scared": (2.3, 1.15), "sad": (4.6, 1.3), "sleepy": (5.0, 1.35),
          "smug": (3.8, 1.0), "confused": (3.4, 1.0), "disgusted": (3.2, 1.0)}

EMOTIONAL = {"surprised", "scared", "laugh", "angry", "sad"}
REACTION = {"surprised", "scared", "laugh"}   # big reactions: hold a beat before the push


def breath_timeline(n: int, fps: int, moods: list[str] | None = None, phase: float = 0.0) -> list[float]:
    """Per frame: breathing offset in units of the normal bob (about -1.35..1.35)."""
    out, ph = [], phase
    per, amp = BREATH["neutral"]
    for f in range(n):
        m = moods[f] if moods and f < len(moods) else "neutral"
        tp, ta = BREATH.get(m, BREATH["neutral"])
        per += (tp - per) * 0.03          # ease rate and depth toward the mood's (no jumps)
        amp += (ta - amp) * 0.03
        ph += 2 * math.pi / (per * fps)
        out.append(math.sin(ph) * amp)
    return out


def chain_swing(head_angles: list[float], dys: list[float], fps: int, size_k: float = 1.0) -> list[float]:
    """Swing angle (degrees) for a chain pinned at the neck. Follows 40% of the head's turn and
    gets a small kick from the body's vertical speed; stiffness/damping give ~0.5 s to settle."""
    out, x, v = [], 0.0, 0.0
    prev = dys[0] if dys else 0.0
    st = 0.12 * 30 / fps
    dmp = 0.84 ** (30 / fps)
    for i, a in enumerate(head_angles):
        vy = (dys[i] - prev) / max(1e-6, size_k)
        prev = dys[i]
        target = 0.4 * a
        v = (v + (target - x) * st + vy * 0.05) * dmp
        x += v
        out.append(max(-6.0, min(6.0, x)))
    return out


def emphasis_beats(volumes: list[float], fps: int, moods: list[str] | None = None,
                   gap: float = 12.0, min_score: float = 0.4) -> list[tuple[int, float]]:
    """[(frame, delay_s)] for slow emphasis pushes: score each frame by how sharply loudness
    jumps over the last half second, plus a bonus where a big mood begins; then keep the best
    peaks greedily with at least `gap` seconds between them. Big reactions get a 0.3 s hold."""
    n = len(volumes)
    win = max(1, int(0.5 * fps))
    score = [0.0] * n
    for f in range(n):
        base = min(volumes[max(0, f - win):f] or [volumes[f]])
        s = max(0.0, volumes[f] - base) * (0.5 + volumes[f])
        if moods and 0 < f < len(moods) and moods[f] != moods[f - 1] and moods[f] in EMOTIONAL:
            s += 0.45
        score[f] = s
    order = sorted(range(n), key=lambda f: -score[f])
    picked = []
    for f in order:
        if score[f] < min_score:
            break
        if f < 1.5 * fps:                    # let the opening settle first
            continue
        if all(abs(f - p) >= gap * fps for p in picked):
            picked.append(f)
    out = []
    for f in sorted(picked):
        react = bool(moods and f < len(moods) and moods[f] in REACTION and f > 0 and moods[f - 1] != moods[f])
        out.append((f, 0.3 if react else 0.0))
    return out
