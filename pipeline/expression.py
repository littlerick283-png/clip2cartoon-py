"""Mood-driven overrides on top of lip sync and head motion.

Laugh: while the mood is "laugh" the mouth ignores phonemes and alternates between a
wide-open laughing mouth (on each loud burst) and a big toothy grin (between bursts);
the head tips back and shakes in quick chuckles that follow the loudness.
"""
import math


def laugh_mouths(mouths, moods, volumes, available=None):
    """Replace mouth shapes during laugh frames. Needs rig shapes K and L."""
    if not moods or (available is not None and not {"K", "L"} <= set(available)):
        return list(mouths)
    out = list(mouths)
    for f, m in enumerate(moods):
        if m == "laugh" and f < len(out):
            v = volumes[f] if f < len(volumes) else 0.0
            out[f] = "L" if v > 0.22 else "K"
    return out


def laugh_motion(hmotion, moods, volumes, fps=30):
    """Head goes back (up) and bobs ~7 times a second while laughing out loud."""
    if not hmotion or not moods:
        return hmotion
    out, amt = [], 0.0
    for f, (ang, dy, sc) in enumerate(hmotion):
        on = f < len(moods) and moods[f] == "laugh"
        amt += ((1.0 if on else 0.0) - amt) * 0.15          # ease in and out
        v = volumes[f] if f < len(volumes) else 0.0
        bob = math.sin(2 * math.pi * 7.0 * f / fps) * (4 + 10 * v)
        out.append((ang + amt * 2.5 * math.sin(2 * math.pi * f / (fps * 1.7)),
                    dy + amt * (-14 + bob),
                    sc + amt * 0.025))
    return out


def listen_plan(n, fps, me, who, xs, seed=0):
    """Conversation body language for one character in a scene.

    who: per-frame name of the current speaker (or None); xs: {name: x position 0..1}.
    Returns per-frame (gaze, d_angle, dx, dy):
      gaze  -1/0/+1  eyes look left / at the camera / right
      d_angle        extra head tilt toward whoever they're looking at (degrees)
      dx, dy         head shift at 1080p scale (turn toward the speaker, listening nods)
    Listeners look at the speaker, glancing back to the camera now and then, and give an
    occasional small double nod. Speakers mostly face the camera, glancing at the others."""
    import random
    rng = random.Random(seed)
    mx = xs.get(me, 0.5)
    others = [k for k in xs if k != me]
    gaze, ang, dxs, dys = [0] * n, [0.0] * n, [0.0] * n, [0.0] * n
    turn = 0.0
    next_glance = int(rng.uniform(2, 5) * fps)
    glance_end = -1
    glance_dir = 0
    next_nod = int(rng.uniform(1.5, 3.5) * fps)
    nod_t = None
    for f in range(n):
        spk = who[f] if f < len(who) else None
        target = 0
        if spk and spk != me and spk in xs:          # listening: look at the speaker
            d = xs[spk] - mx
            target = (d > 0.02) - (d < -0.02)
            if f == next_glance:                      # brief look back to the camera
                glance_end, glance_dir = f + int(rng.uniform(0.7, 1.3) * fps), 0
                next_glance = glance_end + int(rng.uniform(3.5, 7) * fps)
            if f < glance_end:
                target = glance_dir
            if f >= next_nod and nod_t is None:
                nod_t, next_nod = 0, f + int(rng.uniform(2.8, 6.0) * fps)
        elif spk == me and others:                    # talking: mostly to camera, glances at others
            if f == next_glance:
                o = rng.choice(others)
                d = xs[o] - mx
                glance_end, glance_dir = f + int(rng.uniform(0.6, 1.1) * fps), (d > 0.02) - (d < -0.02)
                next_glance = glance_end + int(rng.uniform(4, 8) * fps)
            if f < glance_end:
                target = glance_dir
        else:
            if f >= next_glance:
                next_glance = f + int(rng.uniform(2, 5) * fps)
        if f > next_glance + 10 * fps:
            next_glance = f + int(rng.uniform(2, 5) * fps)
        turn += (target - turn) * 0.09
        gaze[f] = target
        ang[f] = -turn * 3.0
        dxs[f] = turn * 10.0
        if nod_t is not None:                         # small double nod over 0.6 s
            p = nod_t / (0.6 * fps)
            if p >= 1:
                nod_t = None
            else:
                dys[f] = 6.0 * abs(math.sin(2 * math.pi * p))
                nod_t += 1
    return gaze, ang, dxs, dys


def find_beats(audio_path):
    """Beat times (seconds) when the audio has a steady musical pulse, else [].
    Needs librosa; without it, returns []."""
    try:
        import subprocess
        import tempfile
        import wave
        from pathlib import Path

        import librosa
        import numpy as np

        from pipeline.deps import ffmpeg_exe
    except ImportError:
        return []
    with tempfile.TemporaryDirectory() as tmp:
        wav = str(Path(tmp) / "beat.wav")
        subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(audio_path), "-ac", "1", "-ar", "22050", wav], check=True)
        with wave.open(wav) as w:
            y = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768.0
    sr = 22050
    o = librosa.onset.onset_strength(y=y, sr=sr)
    ac = librosa.autocorrelate(o - o.mean())
    ac = ac / (ac[0] + 1e-9)
    if float(ac[int(0.3 * sr / 512):int(1.2 * sr / 512)].max()) <= 0.25:
        return []  # speech, not music
    _, beats = librosa.beat.beat_track(onset_envelope=o, sr=sr, units="time")
    return [float(b) for b in beats]


def beat_nods(hmotion, beats, fps=30, depth=6.0):
    """Head dips down and back up on every beat (on top of the normal head motion)."""
    if not hmotion or not beats:
        return hmotion
    out = [list(h) for h in hmotion]
    dur = int(0.28 * fps)
    for b in beats:
        f0 = int(b * fps)
        for k in range(dur):
            if 0 <= f0 + k < len(out):
                out[f0 + k][1] += depth * math.sin(math.pi * k / dur)
    return [tuple(h) for h in out]


# ---------------------------------------------------------------- living motion (layer 3)

def idle_darts(n, fps=30, seed=0, every=(3.0, 7.0)):
    """Eye glances: every few seconds the eyes flick left or right for a moment and back.
    Per frame -1 / 0 / +1 (same meaning as the gaze images)."""
    import random
    rng = random.Random(seed)
    out = [0] * n
    f = int(rng.uniform(1.0, every[1]) * fps)
    while f < n:
        d = rng.choice((-1, 1))
        length = int(rng.uniform(0.35, 0.9) * fps)
        for k in range(f, min(n, f + length)):
            out[k] = d
        if rng.random() < 0.3:   # look one way, then the other
            f2 = f + length
            for k in range(f2, min(n, f2 + int(rng.uniform(0.3, 0.6) * fps))):
                out[k] = -d
        f += length + int(rng.uniform(*every) * fps)
    return out


def mood_blinks(blinks, moods, fps=30):
    """Blinks that fit the mood: slow, heavy blinks when sad or sleepy; a quick double blink
    when something surprising happens; a blink on most mood changes (people blink when they
    shift attention)."""
    if not moods:
        return blinks
    out = list(blinks)
    n = len(out)
    # slow blinks: stretch each blink that starts in a sad/sleepy stretch
    f = 0
    while f < n:
        if out[f] and (f == 0 or not blinks[f - 1]) and f < len(moods) and moods[f] in ("sad", "sleepy"):
            for k in range(f, min(n, f + int(0.32 * fps))):
                out[k] = True
            f += int(0.32 * fps)
            continue
        f += 1
    blen, gap = max(2, round(0.11 * fps)), max(2, round(0.09 * fps))
    for f in range(1, min(n, len(moods))):
        if moods[f] != moods[f - 1]:
            seq = [True] * blen
            if moods[f] in ("surprised", "scared"):
                seq += [False] * gap + [True] * blen   # double blink
            for k, v in enumerate(seq):
                if f + k < n:
                    out[f + k] = out[f + k] or v
    return out


def lagged(angles, stiffness=0.09, damping=0.80):
    """Something hanging from the head (long hair, locs, a ponytail) follows the head's turn
    a beat late and swings a little past it."""
    out, x, v = [], 0.0, 0.0
    for a in angles:
        v = (v + (a - x) * stiffness) * damping
        x += v
        out.append(x)
    return out
