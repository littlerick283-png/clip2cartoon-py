"""Procedural life: blinks, volume-driven bounce, and squash-and-stretch."""
import math
import random


def generate_blink_timeline(total_frames: int, fps: int = 30, seed: int = 42) -> list[bool]:
    """Natural, randomized blinks every 2.5-5.5 s, with an occasional double blink."""
    rng = random.Random(seed)
    blinks = [False] * total_frames
    blink_len = max(2, round(0.12 * fps))  # ~120 ms

    f = rng.randint(int(1.5 * fps), int(3.5 * fps))
    while f < total_frames:
        for i in range(f, min(f + blink_len, total_frames)):
            blinks[i] = True
        if rng.random() < 0.15:  # double blink
            g = f + blink_len + max(2, round(0.1 * fps))
            for i in range(g, min(g + blink_len, total_frames)):
                blinks[i] = True
        f += rng.randint(int(2.5 * fps), int(5.5 * fps))
    return blinks


def calculate_y_offset(volume: float, frame: int, fps: int = 30,
                       max_bounce_px: int = 12, breathe_px: float = 3.0, breath: float | None = None) -> int:
    """Upward bounce from speech energy, plus a slow idle 'breathing' bob.
    breath: a value from life.breath_timeline (mood-aware) instead of the fixed 3.5 s sine."""
    breathe = (math.sin(2 * math.pi * frame / (fps * 3.5)) if breath is None else breath) * breathe_px
    speech = 0.0 if volume < 0.08 else volume * max_bounce_px
    return -round(speech + breathe)


def calculate_squash(volume: float, amount: float = 0.025) -> tuple[float, float]:
    """(x_scale, y_scale): stretch taller on loud syllables, volume-preserving."""
    sy = 1.0 + volume * amount
    return 1.0 / math.sqrt(sy), sy
