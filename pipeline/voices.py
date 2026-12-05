"""Who is speaking, by voice: groups the clip's speech into voices ("voice1", "voice2", ...).

Each quarter second gets a voice fingerprint (Resemblyzer: a small neural network that ships
inside the pip package, no download). Fingerprints are grouped so that the same voice lands
in the same group, then smoothed into turns.

    from pipeline.voices import voice_turns
    turns, info = voice_turns("clip.mp4", speakers=None)   # None = work out how many

Needs: resemblyzer (+ torch, CPU build is fine) and scikit-learn. Without them, returns None.
"""
import subprocess
import tempfile
import wave
from pathlib import Path

RATE = 4            # fingerprints per second
WIN = 1.6           # seconds of audio behind each fingerprint (Resemblyzer's partial length)


def available() -> bool:
    try:
        import resemblyzer  # noqa: F401
        import sklearn  # noqa: F401
        return True
    except Exception:
        return False


def _load16k(path):
    import numpy as np
    from pipeline.deps import ffmpeg_exe
    with tempfile.TemporaryDirectory() as tmp:
        wav = str(Path(tmp) / "v.wav")
        subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(path), "-ac", "1", "-ar", "16000", wav], check=True)
        with wave.open(wav) as w:
            return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768.0


def fingerprints(path):
    """(times, embeddings, loudness): one 256-number fingerprint per 1/RATE s of audio."""
    import numpy as np
    from resemblyzer import VoiceEncoder
    x = _load16k(path)
    enc = VoiceEncoder("cpu", verbose=False)
    _, parts, splits = enc.embed_utterance(x, return_partials=True, rate=RATE, min_coverage=0.5)
    times = np.array([(s.start + s.stop) / 2 / 16000 for s in splits])
    loud = np.array([float(np.sqrt((x[s.start:s.stop] ** 2).mean() + 1e-12)) for s in splits])
    return times, parts, loud


def voice_turns(path, speakers=None, speech=None, max_speakers=6):
    """Turns [[start, end, "voiceN"], ...] plus info {voices, confidence, uncertain}.
    speakers: how many voices, if known. speech: [[a, b], ...] stretches that contain talking
    (fingerprints outside them are ignored)."""
    if not available():
        return None, {"error": "voice tools not installed"}
    import numpy as np
    from sklearn.cluster import AgglomerativeClustering
    from sklearn.metrics import silhouette_score

    t, E, loud = fingerprints(path)
    keep = loud > max(0.008, np.percentile(loud, 20) * 1.2)
    if speech:
        keep &= np.array([any(a - 0.3 <= ti <= b + 0.3 for a, b in speech) for ti in t])
    idx = np.where(keep)[0]
    if len(idx) < 4:
        return [], {"voices": 0}
    X = E[idx]

    def cluster(k):
        return AgglomerativeClustering(n_clusters=k, metric="cosine", linkage="average").fit_predict(X)

    if speakers:
        k = speakers
        lab = cluster(k)
    else:  # try 1..max voices; keep the split that separates best (1 voice if nothing does)
        k, lab, best = 1, np.zeros(len(X), int), 0.0
        for kk in range(2, min(max_speakers, len(X) - 1) + 1):
            ll = cluster(kk)
            if min(np.bincount(ll)) < 4:            # a "voice" of a few blips is noise
                continue
            sc = silhouette_score(X, ll, metric="cosine")
            if sc > best + 0.02:
                k, lab, best = kk, ll, sc
        if best < 0.08:
            k, lab = 1, np.zeros(len(X), int)

    # confidence per fingerprint: how much closer it is to its own voice than to the next
    cents = np.stack([X[lab == c].mean(0) for c in range(k)])
    cents /= np.linalg.norm(cents, axis=1, keepdims=True)
    sims = X @ cents.T
    srt = np.sort(sims, axis=1)
    margin = srt[:, -1] - (srt[:, -2] if k > 1 else 0.0)
    lab = sims.argmax(1)                              # snap each to its nearest voice

    # smooth: majority over ~1 s, so a voice can't flicker for a single fingerprint
    lab_s = lab.copy()
    for i in range(len(lab)):
        win = lab[max(0, i - 2):i + 3]
        lab_s[i] = np.bincount(win, minlength=k).argmax()

    # order voices by first appearance: voice1 speaks first
    order = {}
    for c in lab_s:
        order.setdefault(int(c), len(order))
    names = [f"voice{order[int(c)] + 1}" for c in lab_s]
    tt = t[idx]
    step = 1.0 / RATE
    turns = []
    for ti, nm in zip(tt, names):
        a, b = ti - step / 2, ti + step / 2
        if turns and turns[-1][2] == nm and a - turns[-1][1] < 0.6:
            turns[-1][1] = b
        else:
            turns.append([a, b, nm])
    if speech:  # clip turns to real speech edges
        clipped = []
        for a, b, nm in turns:
            for sa, sb in speech:
                lo, hi = max(a, sa), min(b, sb)
                if hi - lo > 0.15:
                    clipped.append([lo, hi, nm])
        turns = clipped
    turns = [[round(a, 2), round(b, 2), n] for a, b, n in turns]
    unsure = [[round(float(tt[i]) - 0.5, 2), round(float(tt[i]) + 0.5, 2)] for i in range(len(tt)) if k > 1 and margin[i] < 0.03]
    merged = []
    for a, b in unsure:
        if merged and a <= merged[-1][1]:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    talk = {f"voice{v + 1}": round(sum(b - a for a, b, n in turns if n == f"voice{v + 1}"), 1) for v in range(k)}
    return turns, {"voices": k, "talk_seconds": talk, "confidence": round(float(np.median(margin)), 3) if k > 1 else 1.0,
                   "uncertain": [m for m in merged if m[1] - m[0] >= 1.0]}
