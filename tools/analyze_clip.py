"""Clip analyzer: finds camera cuts, the people on screen, who is talking when, and the beat.

    python tools/analyze_clip.py clip.mp4 -o drafts/myclip [--people 3]

Writes into the output folder:
    analysis.json   shots, people (left-to-right position), talking turns, music beats
    people.png      a face snapshot of each person found (person1, person2, ...)
    scene.json      a ready-to-render draft scene: swap each "character" for a real one
                    (python scene.py clip.mp4 drafts/myclip/scene.json -o out.mp4)

How it decides:
  * camera cuts       PySceneDetect (content changes between frames)
  * faces             MediaPipe face landmarks, sampled ~8 times a second
  * same person?      face + hair colour match across shots; two faces seen at the same
                      moment are always different people
  * who is talking    during speech, the face whose mouth is moving the most; off-screen or
                      unclear moments keep the previous speaker
  * beats             librosa beat tracking, only when the audio has a steady musical pulse

Every part is optional: without MediaPipe there are no faces (one speaker is assumed), without
PySceneDetect the clip is one shot, without librosa there is no beat. Needs: opencv-python,
mediapipe, scenedetect, librosa (pip install -r requirements-extra.txt).
"""
import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
FACE_MODEL = ROOT / "bin" / "models" / "face_landmarker.task"
FACE_MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/face_landmarker/"
                  "face_landmarker/float16/latest/face_landmarker.task")


# ------------------------------------------------------------------ audio

def load_audio(video: Path, out_dir: Path, sr: int = 22050):
    from pipeline.deps import ffmpeg_exe
    wav = out_dir / "audio.wav"
    subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(video), "-ac", "1", "-ar", str(sr), str(wav)], check=True)
    import numpy as np
    import wave
    with wave.open(str(wav)) as w:
        y = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768.0
    return y, sr


def speech_segments(y, sr, top_db=32):
    """Stretches of sound (speech or vocals), merged across short gaps."""
    try:
        import librosa
        iv = librosa.effects.split(y, top_db=top_db, frame_length=2048, hop_length=512)
        segs = [[a / sr, b / sr] for a, b in iv]
    except ImportError:  # plain loudness gate
        import numpy as np
        hop = int(0.05 * sr)
        rms = np.array([np.sqrt((y[i:i + hop] ** 2).mean()) for i in range(0, len(y) - hop, hop)])
        on = rms > max(0.01, rms.max() * 10 ** (-top_db / 20))
        segs, start = [], None
        for i, v in enumerate(on):
            if v and start is None:
                start = i * 0.05
            if not v and start is not None:
                segs.append([start, i * 0.05]); start = None
        if start is not None:
            segs.append([start, len(on) * 0.05])
    merged = []
    for a, b in segs:
        if merged and a - merged[-1][1] < 0.35:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    return [[round(a, 2), round(b, 2)] for a, b in merged if b - a >= 0.25]


def music_beats(y, sr):
    """(is_music, tempo, beat_times). Music = a clear repeating pulse in the onsets."""
    try:
        import librosa
        import numpy as np
    except ImportError:
        return False, None, []
    o = librosa.onset.onset_strength(y=y, sr=sr)
    ac = librosa.autocorrelate(o - o.mean())
    ac = ac / (ac[0] + 1e-9)
    lo, hi = int(0.3 * sr / 512), int(1.2 * sr / 512)
    pulse = float(ac[lo:hi].max())
    tempo, beats = librosa.beat.beat_track(onset_envelope=o, sr=sr, units="time")
    tempo = float(np.atleast_1d(tempo)[0])
    return pulse > 0.25, round(tempo, 1), [round(float(b), 3) for b in beats]


# ------------------------------------------------------------------ shots

def find_shots(video: Path, duration: float):
    try:
        from scenedetect import ContentDetector, detect
        sl = detect(str(video), ContentDetector(threshold=27, min_scene_len=10))
        shots = [[round(a.seconds, 2), round(b.seconds, 2)] for a, b in sl]
    except Exception:
        shots = []
    if not shots:
        shots = [[0.0, round(duration, 2)]]
    shots[-1][1] = max(shots[-1][1], round(duration, 2))
    return shots


# ------------------------------------------------------------------ faces

def _landmarker(image_mode=False):
    try:
        import mediapipe  # noqa: F401
        from mediapipe.tasks.python import BaseOptions, vision
    except Exception as e:
        print(f"   (face tracking off: {e})")
        return None
    if not FACE_MODEL.exists():
        try:
            import urllib.request
            FACE_MODEL.parent.mkdir(parents=True, exist_ok=True)
            print("   First run: downloading the face tracking model (one time, 4 MB)...")
            urllib.request.urlretrieve(FACE_MODEL_URL, FACE_MODEL)
        except Exception as e:
            print(f"   (face tracking off: could not download the model: {e})")
            return None
    try:
        opts = vision.FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(FACE_MODEL)), running_mode=vision.RunningMode.IMAGE if image_mode else vision.RunningMode.VIDEO,
            num_faces=6, output_face_blendshapes=True,
            min_face_detection_confidence=0.3, min_face_presence_confidence=0.3, min_tracking_confidence=0.3)
        return vision.FaceLandmarker.create_from_options(opts)
    except Exception as e:  # e.g. missing system graphics libraries
        print(f"   (face tracking off: {e})")
        return None


class _Pt:
    __slots__ = ("x", "y")

    def __init__(self, x, y):
        self.x, self.y = x, y


TILES = [(0, 0, .55, .6), (.45, 0, .55, .6), (0, .3, .55, .6), (.45, .3, .55, .6), (.25, .1, .5, .6)]


def _face_record(pts, blend, t, fr, lab):
    """Features of one detected face; pts are landmarks in full-frame 0..1 coordinates."""
    import numpy as np
    H, W = fr.shape[:2]
    xs, ys = [p.x for p in pts], [p.y for p in pts]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    w, h = x1 - x0, y1 - y0
    if w <= 0 or h <= 0:
        return None
    mouth = abs(pts[14].y - pts[13].y) / h          # inner lip gap, face-size independent
    jaw = next((b.score for b in blend if b.category_name == "jawOpen"), 0.0) if blend else 0.0
    # appearance: colour of a few spots on the face itself (skin, hair/hat, beard,
    # mustache), so the background never counts
    spots = [(pts[50].x, pts[50].y), (pts[280].x, pts[280].y),                      # cheeks
             (pts[10].x, pts[10].y - 0.12 * h), (pts[10].x, pts[10].y - 0.22 * h),  # hair / hat
             (pts[152].x, pts[152].y - 0.03 * h), (pts[0].x, pts[0].y - 0.03 * h),  # chin, upper lip
             (pts[234].x - 0.04 * w, pts[234].y), (pts[454].x + 0.04 * w, pts[454].y)]  # sides
    r = max(2, int(0.035 * h * H))
    feat = []
    for sx, sy in spots:
        px, py = int(sx * W), int(sy * H)
        patch = lab[max(0, py - r):py + r, max(0, px - r):px + r]
        feat += list(patch.reshape(-1, 3).mean(0)) if patch.size else [128.0, 128.0, 128.0]
    bx0, bx1 = int(max(0, (x0 - 0.15 * w) * W)), int(min(W, (x1 + 0.15 * w) * W))
    by0, by1 = int(max(0, (y0 - 0.45 * h) * H)), int(min(H, (y1 + 0.15 * h) * H))
    return dict(t=round(t, 3), cx=(x0 + x1) / 2, cy=(y0 + y1) / 2, w=w, h=h, mouth=float(mouth), jaw=float(jaw),
                hist=np.array(feat, dtype="float32"), img=fr[by0:by1, bx0:bx1].copy())


def scan_faces(video: Path, sample_fps: float = 8.0):
    """Per sampled frame: (t, faces). Frames with no face found are searched again in zoomed
    tiles, which finds the small faces of wide shots."""
    import cv2
    lm = _landmarker()
    if lm is None:
        return [], None
    tile_lm = _landmarker(image_mode=True)
    import mediapipe as mp

    def mpimg(a):
        return mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(a, cv2.COLOR_BGR2RGB))

    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    step = max(1, round(fps / sample_fps))
    frames, idx = [], 0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        if idx % step == 0:
            t = idx / fps
            H, W = fr.shape[:2]
            if W < 960:  # small videos: upscale so small faces are found
                fr = cv2.resize(fr, (960, int(H * 960 / W)))
                H, W = fr.shape[:2]
            lab = cv2.cvtColor(fr, cv2.COLOR_BGR2LAB)
            res = lm.detect_for_video(mpimg(fr), int(t * 1000))
            faces = []
            for i, pts in enumerate(res.face_landmarks):
                f = _face_record(pts, res.face_blendshapes[i] if res.face_blendshapes else None, t, fr, lab)
                if f:
                    faces.append(f)
            if not faces and tile_lm is not None:
                for tx, ty, tw, th in TILES:
                    x0, y0 = int(tx * W), int(ty * H)
                    crop = fr[y0:y0 + int(th * H), x0:x0 + int(tw * W)]
                    crop = cv2.resize(crop, (crop.shape[1] * 2, crop.shape[0] * 2))
                    r2 = tile_lm.detect(mpimg(crop))
                    for i, pts in enumerate(r2.face_landmarks):
                        full = [_Pt(tx + tw * p.x, ty + th * p.y) for p in pts]
                        f = _face_record(full, r2.face_blendshapes[i] if r2.face_blendshapes else None, t, fr, lab)
                        if f:
                            faces.append(f)
            # drop duplicate detections of the same face
            faces.sort(key=lambda f: -f["h"])
            keep = []
            for f in faces:
                if all(abs(f["cx"] - k_["cx"]) > 0.6 * max(f["w"], k_["w"]) for k_ in keep):
                    keep.append(f)
            frames.append((t, keep))
        idx += 1
    cap.release()
    for x in (lm, tile_lm):
        try:
            x.close()
        except Exception:
            pass
    return frames, fps


def build_tracks(frames, shots):
    """Follow each face through a shot by position. Returns tracks with their samples."""
    tracks = []
    for si, (s0, s1) in enumerate(shots):
        live = []
        for t, faces in frames:
            if not (s0 <= t < s1):
                continue
            used = set()
            for f in faces:
                best, bd = None, 1e9
                for tr in live:
                    if id(tr) in used:
                        continue
                    last = tr["samples"][-1]
                    d = abs(last["cx"] - f["cx"]) + abs(last["cy"] - f["cy"])
                    if d < max(0.12, 1.2 * f["w"]) and d < bd:
                        best, bd = tr, d
                if best is None:
                    best = dict(shot=si, samples=[])
                    live.append(best)
                    tracks.append(best)
                best["samples"].append(f)
                used.add(id(best))
    import numpy as np
    out = []
    for tr in tracks:
        sm = tr["samples"]
        if len(sm) < 3 and len(sm) < 0.5 * max(1, sum(1 for t, _f in frames if shots[tr["shot"]][0] <= t < shots[tr["shot"]][1])):
            continue
        tr["cx"] = float(np.mean([s["cx"] for s in sm]))
        tr["size"] = float(np.mean([s["h"] for s in sm]))
        tr["hist"] = np.mean([s["hist"] for s in sm], axis=0).astype("float32")
        out.append(tr)
    return out


def cluster_people(tracks, n_people=None):
    """Group tracks into people by appearance (average similarity between all their faces).
    Faces seen at the same moment are always different people."""
    import numpy as np
    wts = np.ones((8, 3), dtype="float32")
    wts[:, 0] = 0.3          # lightness of hair/beard spots shifts with lighting...
    wts[0:2, 0] = 1.0        # ...but skin lightness (cheeks) is a strong identity cue
    n = len(tracks)
    S = np.eye(n, dtype="float32")
    for i in range(n):
        for j in range(i + 1, n):
            d = np.abs(tracks[i]["hist"] - tracks[j]["hist"]).reshape(-1, 3) * wts
            S[i, j] = S[j, i] = math.exp(-float(d.mean()) / 12.0)
    # faces seen at the same moment are different people (same shot alone isn't enough:
    # a person can be lost and picked up again as a new track within one long shot)
    groups = [dict(idx=[i], shots={tracks[i]["shot"]}, times={s["t"] for s in tracks[i]["samples"]}) for i in range(n)]

    def clash(a, b):
        return len(a["times"] & b["times"]) > 1

    def link(a, b):
        return float(np.mean([S[i, j] for i in a["idx"] for j in b["idx"]]))

    def weak(g):  # only seen small or briefly: colours are unreliable
        cnt = sum(len(tracks[i]["samples"]) for i in g["idx"])
        size = sum(tracks[i]["size"] * len(tracks[i]["samples"]) for i in g["idx"]) / max(1, cnt)
        return size < 0.22 or cnt < 12

    def merge(a, b):
        a["idx"] += b["idx"]
        a["shots"] |= b["shots"]
        a["times"] |= b["times"]
        groups.remove(b)

    while len(groups) > 1:
        best, bp = -1.0, None
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                if clash(groups[i], groups[j]):
                    continue
                v = link(groups[i], groups[j])
                if v > best:
                    best, bp = v, (groups[i], groups[j])
        if bp is None or (n_people is None and best < 0.5) or (n_people is not None and len(groups) <= n_people):
            break
        merge(*bp)
    if n_people is None:  # weak leftovers join the most similar person they may join
        for g in sorted([g for g in groups if weak(g)], key=lambda g: len(g["idx"])):
            if g not in groups or len(groups) < 2:
                continue
            cands = [(link(g, o), o) for o in groups if o is not g and not clash(o, g)]
            if cands:
                v, o = max(cands, key=lambda c: c[0])
                if v >= 0.35:
                    merge(o, g)
    return [dict(tracks=[tracks[i] for i in g["idx"]], shots=g["shots"]) for g in groups]


def who_talks(speech, shots, tracks, person_of, step=0.2):
    """Per time step inside speech: the person whose mouth moves most (or None)."""
    import numpy as np
    by_shot = {}
    for tr in tracks:
        by_shot.setdefault(tr["shot"], []).append(tr)
    grid = []
    for a, b in speech:
        t = a
        while t < b:
            si = next((i for i, (s0, s1) in enumerate(shots) if s0 <= t < s1), len(shots) - 1)
            scores = []
            for tr in by_shot.get(si, []):
                win = [s["mouth"] + 0.15 * s["jaw"] for s in tr["samples"] if abs(s["t"] - t) <= 0.45]
                if len(win) >= 2:
                    scores.append((float(np.std(win)) + 0.25 * float(np.mean(win)), person_of[id(tr)]))
            who, sure = None, False
            if scores:
                scores.sort(reverse=True)
                top = scores[0][0]
                if top > 0.012 and (len(scores) == 1 or top > 1.3 * scores[1][0]):
                    who = scores[0][1]
                    sure = len(scores) == 1 or top > 2.0 * scores[1][0]
            grid.append([round(t, 2), round(min(b, t + step), 2), who, sure])
            t += step
    # fill unknowns from the nearest known neighbour in the same stretch of speech
    seen = {round(g[0], 2): g[3] for g in grid}    # time -> mouth evidence was clear
    for k, g in enumerate(grid):
        if g[2] is None:
            for d in range(1, len(grid)):
                for kk in (k - d, k + d):
                    if 0 <= kk < len(grid) and grid[kk][2] is not None and abs(grid[kk][0] - g[0]) < 2.5:
                        g[2] = grid[kk][2]
                        break
                if g[2] is not None:
                    break
    # merge into turns, then absorb blips shorter than 0.5 s
    turns = []
    for a, b, w, _ in grid:
        if turns and turns[-1][2] == w and a - turns[-1][1] < 0.6:
            turns[-1][1] = b
        else:
            turns.append([a, b, w])
    changed = True
    while changed:
        changed = False
        for k, (a, b, w) in enumerate(turns):
            if b - a < 0.5 and len(turns) > 1:
                nb = turns[k - 1] if k > 0 else turns[k + 1]
                if nb[2] != w:
                    turns[k][2] = nb[2]
                    changed = True
        merged = []
        for t_ in turns:
            if merged and merged[-1][2] == t_[2] and t_[0] - merged[-1][1] < 0.6:
                merged[-1][1] = t_[1]
            else:
                merged.append(list(t_))
        turns = merged
    out = []
    for a, b, w in turns:
        if w is None:
            continue
        ev = [v for tt, v in seen.items() if a <= tt < b]
        sure = sum(ev) / max(1, len(ev))
        out.append([a, b, w, "sure" if sure >= 0.5 else "likely" if sure >= 0.2 else "guess"])
    return out


# ------------------------------------------------------------------ main

def analyze(video: str, out_dir: str, n_people: int | None = None, sample_fps: float = 8.0) -> dict:
    video, out = Path(video), Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    print("1. Audio: speech and beat...")
    y, sr = load_audio(video, out)
    duration = len(y) / sr
    speech = speech_segments(y, sr)
    is_music, tempo, beats = music_beats(y, sr)
    print(f"   {duration:.1f}s, {len(speech)} speech stretches" + (f", music at ~{tempo:.0f} BPM" if is_music else ", no steady beat (speech)"))
    print("2. Camera cuts...")
    shots = find_shots(video, duration)
    print(f"   {len(shots)} shots")
    print("3. Faces...")
    frames, _ = scan_faces(video, sample_fps)
    tracks = build_tracks(frames, shots) if frames else []
    groups = cluster_people(tracks, n_people) if tracks else []
    # order people left to right by where they stand in shots with several faces
    for g in groups:
        multi = [t for t in g["tracks"] if sum(1 for o in tracks if o["shot"] == t["shot"]) > 1]
        use = multi or g["tracks"]
        g["x"] = sum(t["cx"] * len(t["samples"]) for t in use) / max(1, sum(len(t["samples"]) for t in use))
        g["seen"] = sum(len(t["samples"]) for t in g["tracks"])
    groups.sort(key=lambda g: g["x"])
    person_of = {}
    for k, g in enumerate(groups):
        g["name"] = f"person{k + 1}"
        for t in g["tracks"]:
            person_of[id(t)] = g["name"]
    print(f"   {len(groups)} people found")
    print("4. Who is talking...")
    if groups:
        turns = who_talks(speech, shots, tracks, person_of)
    else:
        turns = [[a, b, "person1"] for a, b in speech]
        groups = [dict(name="person1", x=0.5, seen=0, tracks=[])]
    conf = [t_[3] if len(t_) > 3 else "guess" for t_ in turns]
    turns = [t_[:3] for t_ in turns]
    talk = {g["name"]: round(sum(b - a for a, b, w in turns if w == g["name"]), 1) for g in groups}
    for g in groups:
        print(f"   {g['name']}: x={g['x']:.2f}, talks {talk[g['name']]}s")

    _snapshots(groups, frames, out)
    _review_sheet(video, turns, [c for c in (locals().get("conf") or [])], groups, out)
    xs = _spread([g["x"] for g in groups])
    analysis = dict(clip=str(video), duration=round(duration, 2), shots=shots, speech=speech,
                    music=is_music, tempo=tempo, beats=beats if is_music else [],
                    people=[dict(name=g["name"], x=round(x, 3), talk_seconds=talk[g["name"]],
                                 shots=sorted({t["shot"] for t in g["tracks"]})) for g, x in zip(groups, xs)],
                    turns=turns, turn_confidence=conf)
    (out / "analysis.json").write_text(json.dumps(analysis, indent=1), encoding="utf-8")
    scene = dict(canvas="1920x1080", background="hero",
                 characters=[dict(name=p["name"], character="hero", x=p["x"], scale=0.85 if len(groups) > 1 else 0.95,
                                  base_mood="neutral", auto_gestures=True) for p in analysis["people"]],
                 speakers=turns, camera=dict(style="calm", cuts=len(groups) > 1))
    if is_music:
        scene["beats"] = "auto"
    (out / "scene.json").write_text(json.dumps(scene, indent=1), encoding="utf-8")
    print(f"Done: {out / 'analysis.json'}, {out / 'people.png'}, draft {out / 'scene.json'}")
    return analysis


def _spread(xs, gap=0.17):
    """Keep people at least `gap` apart on screen, inside 0.15..0.85."""
    if not xs:
        return xs
    xs = [min(0.85, max(0.15, x)) for x in xs]
    for k in range(1, len(xs)):
        xs[k] = max(xs[k], xs[k - 1] + gap)
    over = xs[-1] - 0.88
    if over > 0:
        xs = [x - over for x in xs]
    if len(xs) == 1:
        xs = [0.5]
    return xs


def _snapshots(groups, frames, out: Path):
    """people.png: the biggest view of each person's face, labelled."""
    from PIL import Image, ImageDraw
    import cv2
    tiles = []
    for g in groups:
        sm = [s for t in g["tracks"] for s in t["samples"] if s.get("img") is not None and s["img"].size]
        if not sm:
            continue
        s = max(sm, key=lambda s: s["h"])
        im = Image.fromarray(cv2.cvtColor(s["img"], cv2.COLOR_BGR2RGB)).resize((220, 260))
        tiles.append((g["name"], im))
    if not tiles:
        return
    sheet = Image.new("RGB", (230 * len(tiles), 290), (20, 20, 24))
    d = ImageDraw.Draw(sheet)
    for k, (name, im) in enumerate(tiles):
        sheet.paste(im, (5 + k * 230, 25))
        d.text((10 + k * 230, 6), name, fill=(255, 230, 80))
    sheet.save(out / "people.png")


def _review_sheet(video, turns, conf, groups, out: Path):
    """review.png: one row per talking turn: the frame in the middle of the turn, the face of the
    person picked, and how sure the pick is (sure / likely / guess). Check the guesses."""
    import cv2
    from PIL import Image, ImageDraw
    if not turns:
        return
    faces = {}
    for g in groups:
        sm = [s for t in g.get("tracks", []) for s in t["samples"] if s.get("img") is not None and s["img"].size]
        if sm:
            s = max(sm, key=lambda s: s["h"])
            faces[g["name"]] = Image.fromarray(cv2.cvtColor(s["img"], cv2.COLOR_BGR2RGB)).resize((90, 106))
    cap = cv2.VideoCapture(str(video))
    rows = []
    for (a, b, w), c in zip(turns, conf or ["guess"] * len(turns)):
        cap.set(cv2.CAP_PROP_POS_MSEC, (a + b) / 2 * 1000)
        ok, fr = cap.read()
        row = Image.new("RGB", (470, 110), (22, 22, 26))
        if ok:
            im = Image.fromarray(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB))
            im.thumbnail((190, 106))
            row.paste(im, (2, 2))
        if w in faces:
            row.paste(faces[w], (200, 2))
        col = {"sure": (90, 220, 120), "likely": (240, 200, 60), "guess": (240, 90, 80)}.get(c, (200, 200, 200))
        d = ImageDraw.Draw(row)
        d.text((300, 12), f"{a:.1f}s - {b:.1f}s", fill=(240, 240, 240))
        d.text((300, 40), str(w), fill=(255, 230, 80))
        d.text((300, 68), c.upper(), fill=col)
        rows.append(row)
    cap.release()
    cols = 2 if len(rows) > 8 else 1
    nr = (len(rows) + cols - 1) // cols
    sheet = Image.new("RGB", (472 * cols, 112 * nr), (0, 0, 0))
    for i, r in enumerate(rows):
        sheet.paste(r, ((i // nr) * 472, (i % nr) * 112))
    sheet.save(out / "review.png")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("clip")
    ap.add_argument("-o", "--out", help="Output folder (default: drafts/<clip name>)")
    ap.add_argument("--people", type=int, help="How many different people are in the clip, if you know")
    a = ap.parse_args()
    out = a.out or str(ROOT / "drafts" / Path(a.clip).stem)
    analyze(a.clip, out, a.people)


if __name__ == "__main__":
    main()
