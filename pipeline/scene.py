"""Multi-character scenes: several rigs in one frame, each lip-syncing only its own lines.

Scene file (JSON):
{
  "canvas": "1920x1080",
  "background": "masked_wrestler",            # a character whose background.png to use, or an image path
  "characters": [                              # drawn in this order: first = furthest back
    {"name": "manager", "character": "manager", "x": 0.52, "scale": 0.78, "enter": 30.0},
    {"name": "wrestler", "character": "masked_wrestler", "x": 0.27, "scale": 0.92},
    {"name": "interviewer", "character": "interviewer", "x": 0.76, "scale": 0.86, "base_mood": "neutral"}
  ],
  Optional per character: "actions": [[6.6, "lunge"], [6.7, "knockback"], [30, "enter_left"]]
  (see pipeline/motion.py), "gestures": [[seconds, pose, hold]], "moods_at": [[seconds, mood]],
  "beats": "auto" at the top level (music videos) makes everyone nod on the beat; per character
  "beat": "groove" also dips the body on each beat, "beat": "none" opts out.
  "idle": "cross" holds a resting pose between gestures (cross, hips, steeple, chin...),
  "react": false turns off listening body language (looking at the speaker, head turns, nods),
  and "ambient": "growl" keeps them going in random bursts (mouth snapping
  open, bouncing, angry face, not dimmed) whenever it isn't their turn, between
  "ambient_from" and "ambient_to" seconds.
  "speakers": "speakers.txt",                  # or an inline list of [start, end, name]
  "foreground": "interrogation_set",           # optional: a character whose foreground.png (e.g. a
                                               # shared table) is drawn over everyone
  "camera": {"style": "auto", "shake": false, "cuts": true},  # optional; style auto|calm|wild|off
  "monitor": {"video": "clip.mp4", "box": [x, y, w, h],        # optional: a TV on the wall playing a
              "crop": [x, y, w, h], "start": 0.0},             # video (crop in source pixels, e.g. to
                                                               # drop black bars), placed by hand per set
  "layout": "closeups"                         # optional: vertical one-speaker-at-a-time cuts instead
}                                              # of everyone in one frame ("closeup_scale", default 1.0;
                                               # per character "background" for their own shot)
Per character "lit": true keeps them at full brightness when they aren't speaking (a hype man).
"sets": "layered" (the default) draws the background character's set in depth layers for this canvas
(parallax, depth blur, the set's light on everyone); sets without a layered version stay flat.
"sets": "flat" keeps the legacy single background image.
"grade": "auto" | "warm" | "cool" | "muted" | "night" | "neon" colour-grades the frame (auto follows
the speakers' moods, else the set's suggestion). "auto" is the default; "none" turns it off.
"life": true adds mood-aware breathing, swinging neck chains and a camera that opens wide and makes
one slow push per beat. "finish": true adds vignette, film grain, bloom on set lights and caption
polish (shadow, word pop). Both are on by default; set them to false to turn them off.

speakers.txt: one line per turn, "<start> <name>", each turn lasting until the next line.
Times can be seconds (12.5) or m:ss (0:12.5). Lines starting with # are ignored.
"""
import json
import random
import re
import subprocess
from pathlib import Path

from PIL import Image

from pipeline.animator import calculate_y_offset, generate_blink_timeline
from pipeline.captions import mood_timeline
from pipeline.deps import ffmpeg_exe
from pipeline.headmotion import HeadGroup, TransformCache, generate_head_motion
from pipeline.motion import build_track
from pipeline.renderer import Rig, drop_shadow

DIM = 0.72        # brightness of characters who aren't speaking
ENTER_SECONDS = 0.45


def parse_time(s: str) -> float:
    s = s.strip()
    if ":" in s:
        m, sec = s.split(":", 1)
        return int(m) * 60 + float(sec)
    return float(s)


def growl_frames(n: int, fps: int, volumes: list[float], start: float, end: float, seed: int):
    """Random growl bursts: returns per-frame (mouth shape or None, intensity)."""
    rng = random.Random(seed)
    out = [(None, 0.0)] * n
    t = start + rng.uniform(0.2, 0.8)
    while t < end:
        length = rng.uniform(0.5, 1.3)
        f0, f1 = int(t * fps), min(n, int(min(end, t + length) * fps))
        for f in range(f0, f1):
            v = volumes[f]
            # bigger when the room is loud; flicker between shapes so it looks like snarling
            pool = ["D", "C", "D", "B"] if v > 0.35 else ["C", "B", "D", "B"]
            shape = pool[(f // 3 + rng.randint(0, 1)) % len(pool)] if (f - f0) > 1 else "B"
            out[f] = (shape, 0.35 + 0.6 * v)
        t += length + rng.uniform(0.2, 0.8)
    return out


def load_speakers(spec, base_dir: Path, duration: float) -> list[tuple[float, float, str]]:
    if isinstance(spec, list):
        return [(float(a), float(b), n) for a, b, n in spec]
    lines = (base_dir / spec).read_text(encoding="utf-8").splitlines()
    marks = []
    for line in lines:
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        t, name = re.split(r"\s+", line, maxsplit=1)
        marks.append((parse_time(t), name.strip()))
    marks.sort()
    return [(t, marks[i + 1][0] if i + 1 < len(marks) else duration, n) for i, (t, n) in enumerate(marks)]


class Placed:
    """One rig placed in the scene: scaled about its bottom-centre, moved to x."""

    def __init__(self, rig: Rig, W: int, H: int, x_frac: float, scale: float):
        self.rig, self.W, self.H, self.s = rig, W, H, scale
        rw, rh = rig.size
        self.k = scale * H / rh           # rig pixels -> scene pixels
        self.cx = x_frac * W
        self.rw, self.rh = rw, rh
        self.cache = {}

    def layer(self, layer, dim: bool):
        key = (id(layer), dim)
        if key not in self.cache:
            w, h = layer.img.size
            img = layer.img.resize((max(1, round(w * self.k)), max(1, round(h * self.k))), Image.LANCZOS)
            if dim:
                r, g, b, a = img.split()
                r, g, b = (c.point(lambda v: int(v * DIM)) for c in (r, g, b))
                img = Image.merge("RGBA", (r, g, b, a))
            x = round(self.cx + (layer.x - self.rw / 2) * self.k)
            y = round(self.H + (layer.y - self.rh) * self.k)
            self.cache[key] = (img, x, y)
        return self.cache[key]


def _dimmed(img):
    r, g, b, a = img.split()
    r, g, b = (ch.point(lambda v: int(v * DIM)) for ch in (r, g, b))
    return Image.merge("RGBA", (r, g, b, a))


class _Monitor:
    """A TV on the set playing a video, frame by frame, inside a dark bezel."""

    def __init__(self, cfg, base_dir: Path, fps: int, n: int):
        x, y, w, h = (int(v) for v in cfg["box"])
        self.box, self.n = (x, y, w, h), n
        src = Path(cfg["video"])
        if not src.exists():
            src = base_dir / cfg["video"]
        vf = f"fps={fps},scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"
        if cfg.get("crop"):
            cx, cy, cw, ch = (int(v) for v in cfg["crop"])
            vf = f"crop={cw}:{ch}:{cx}:{cy}," + vf
        self.size = w * h * 3
        self.proc = subprocess.Popen([ffmpeg_exe(), "-loglevel", "error", "-ss", str(float(cfg.get("start", 0))),
                                      "-i", str(src), "-vf", vf, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                     stdout=subprocess.PIPE, bufsize=10 ** 8)
        self.last = None
        pad = max(10, w // 40)
        bez = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
        from PIL import ImageDraw
        dr = ImageDraw.Draw(bez)
        dr.rounded_rectangle([0, 0, w + 2 * pad - 1, h + 2 * pad - 1], pad, fill=(22, 23, 27, 255), outline=(8, 8, 10, 255), width=3)
        self.bezel, self.pad = bez, pad

    def draw(self, frame):
        b = self.proc.stdout.read(self.size)
        if len(b) == self.size:
            self.last = Image.frombytes("RGB", self.box[2:], b)
        x, y, w, h = self.box
        frame.paste(self.bezel, (x - self.pad, y - self.pad), self.bezel)
        if self.last is not None:
            frame.paste(self.last, (x, y))
        else:
            frame.paste((12, 12, 14), (x, y, x + w, y + h))

    def close(self):
        try:
            self.proc.kill()
        except Exception:
            pass


def _open_monitor(cfg, base_dir: Path, fps: int, n: int):
    return _Monitor(cfg, base_dir, fps, n) if cfg and cfg.get("video") and cfg.get("box") else None


def closeup_shots(turns, names, n, fps, min_shot=0.7):
    """One shot per speaking turn for close-up cuts: [(first_frame, end_frame, name)].
    Silence keeps the last shot; shots shorter than min_shot fold into their neighbour."""
    who = [None] * n
    for a, b, name in turns:
        if name in names:
            for f in range(int(a * fps), min(n, int(b * fps))):
                who[f] = name
    cur = next((w for w in who if w), names[0])
    per = []
    for w in who:
        cur = w or cur
        per.append(cur)
    shots = []
    for f, w in enumerate(per):
        if shots and shots[-1][2] == w:
            shots[-1][1] = f + 1
        else:
            shots.append([f, f + 1, w])
    short = int(min_shot * fps)
    changed = True
    while changed and len(shots) > 1:
        changed = False
        for i, sh in enumerate(shots):
            if sh[1] - sh[0] < short:
                if i == 0:
                    shots[1][0] = sh[0]
                else:
                    shots[i - 1][1] = sh[1]
                del shots[i]
                changed = True
                break
        merged = [shots[0]]
        for sh in shots[1:]:
            if sh[2] == merged[-1][2]:
                merged[-1][1] = sh[1]
            else:
                merged.append(sh)
        shots = merged
    return [tuple(sh) for sh in shots]


def render_closeups(scene_path: str, audio_path: str, output_mp4: str, fps: int = 30,
                    resolve_character=None, mouths_global=None, volumes=None, captions=None) -> None:
    """layout "closeups": each character gets their own full-frame shot (rendered solo with a rig
    built at the scene's canvas size) and the video cuts to whoever is talking."""
    import tempfile
    scene_path = Path(scene_path)
    sc = json.loads(scene_path.read_text(encoding="utf-8"))
    canvas = sc.get("canvas", "1080x1920")
    W, H = (int(v) for v in canvas.lower().split("x"))
    n = len(mouths_global)
    turns = load_speakers(sc["speakers"], scene_path.parent, n / fps)
    names = [c.get("name", c["character"]) for c in sc["characters"]]
    shots = closeup_shots(turns, names, n, fps, float(sc.get("min_shot", 0.7)))
    print(f"   close-ups: {len(shots)} shots")
    with tempfile.TemporaryDirectory() as tmp:
        solos = {}
        for c in sc["characters"]:
            name = c.get("name", c["character"])
            solo = {k: v for k, v in sc.items() if k not in ("characters", "layout", "monitor", "foreground")}
            solo["background"] = c.get("background", sc.get("background"))
            if solo["background"] is None:
                solo.pop("background")
            solo["camera"] = {"style": "calm", "cuts": False}
            solo["characters"] = [{**c, "name": name, "x": 0.5, "scale": float(sc.get("closeup_scale", 1.0)),
                                   "lit": True, "react": False}]
            solo["speakers"] = [[a, b, nm] for a, b, nm in turns if nm == name] or [[0, 0.01, name]]
            sp = Path(tmp) / f"{name}.json"
            sp.write_text(json.dumps(solo), encoding="utf-8")
            out = str(Path(tmp) / f"{name}.mp4")
            print(f"   rendering {name}'s close-up...")
            render_scene(str(sp), audio_path, out, fps=fps,
                         resolve_character=lambda ch: resolve_character(ch, canvas),
                         mouths_global=mouths_global, volumes=volumes, captions=None)
            solos[name] = out
        readers = {nm: subprocess.Popen([ffmpeg_exe(), "-loglevel", "error", "-i", p, "-f", "rawvideo",
                                         "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE, bufsize=10 ** 8)
                   for nm, p in solos.items()}
        cmd = [ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-i", audio_path, "-map", "0:v", "-map", "1:a",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
               "-movflags", "+faststart", "-c:a", "aac", "-b:a", "192k", "-shortest", output_mp4]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        size = W * H * 3
        last = {}
        shot_of = [None] * n
        for a, b, nm in shots:
            for f in range(a, min(b, n)):
                shot_of[f] = nm
        for f in range(n):
            for nm, r in readers.items():  # keep every reader in step
                b = r.stdout.read(size)
                if len(b) == size:
                    last[nm] = b
            nm = shot_of[f] or names[0]
            if nm not in last:
                continue
            frame = Image.frombytes("RGB", (W, H), last[nm])
            if captions is not None:
                captions.draw(frame, f)
            proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        code = proc.wait()
        for r in readers.values():
            r.kill()
    if code != 0:
        raise RuntimeError(f"FFmpeg exited with code {code}")


def render_scene(scene_path: str, audio_path: str, output_mp4: str, fps: int = 30,
                 resolve_character=None, wav_path: str | None = None, mouths_global=None,
                 volumes=None, captions=None) -> None:
    scene_path = Path(scene_path)
    sc = json.loads(scene_path.read_text(encoding="utf-8"))
    W, H = (int(v) for v in sc.get("canvas", "1920x1080").lower().split("x"))
    n = len(mouths_global)
    duration = n / fps
    turns = load_speakers(sc["speakers"], scene_path.parent, duration)
    beats = sc.get("beats") or []
    if beats == "auto":  # music videos: find the beat in the audio
        from pipeline.expression import find_beats
        beats = find_beats(audio_path)
        print(f"   beats: {len(beats)} found" if beats else "   beats: no steady beat found (speech?)")

    who = [None] * n
    for a, b, name in turns:
        for f in range(int(a * fps), min(n, int(b * fps))):
            who[f] = name

    chars = []
    for i, c in enumerate(sc["characters"]):
        rig = Rig(str(resolve_character(c["character"])))
        placed = Placed(rig, W, H, float(c.get("x", 0.5)), float(c.get("scale", 0.85)))
        name = c.get("name", c["character"])
        mine = [who[f] == name for f in range(n)]
        mouth = [mouths_global[f] if mine[f] else "X" for f in range(n)]
        vol = [volumes[f] if mine[f] else 0.0 for f in range(n)]
        moods = mood_timeline(None, vol, fps, auto=True, available=rig.moods, base=c.get("base_mood", "neutral"))
        # timed mood changes: "moods_at": [[seconds, mood], ...], each lasting until the next
        marks = sorted((parse_time(str(t)), m) for t, m in c.get("moods_at", []))
        for k_, (t0, m) in enumerate(marks):
            t1 = marks[k_ + 1][0] if k_ + 1 < len(marks) else duration
            for f in range(int(t0 * fps), min(n, int(t1 * fps))):
                moods[f] = m if m in rig.moods else moods[f]
        growling = [False] * n
        lit = [bool(c.get("lit", False))] * n  # never dimmed (the whole ambient window, so they don't flicker)
        if c.get("ambient") == "growl":
            a0, a1 = float(c.get("ambient_from", 0)), float(c.get("ambient_to", duration))
            g = growl_frames(n, fps, volumes, a0, a1, seed=7 + i)
            for f in range(int(a0 * fps), min(n, int(a1 * fps))):
                lit[f] = True
            angry = "angry" if "angry" in rig.moods else moods[0]
            for f, (shape, inten) in enumerate(g):
                if shape and not mine[f]:
                    mouth[f], vol[f], growling[f] = shape, inten, True
                    moods[f] = angry
        from pipeline.expression import laugh_mouths, laugh_motion
        mouth = laugh_mouths(mouth, moods, vol)
        movable = rig.head_pivot is not None and rig.parts["neutral"]["head"] is not None
        hmotion = laugh_motion(generate_head_motion(vol, mouth, fps, seed=31 + i * 13), moods, vol, fps) if movable else None
        beat_style = c.get("beat", "nod") if beats else "none"   # nod | groove | none
        if hmotion is not None and beat_style in ("nod", "groove"):
            from pipeline.expression import beat_nods
            hmotion = beat_nods(hmotion, beats, fps)
        from pipeline.headmotion import generate_gestures
        gest = generate_gestures(vol, mouth, fps, seed=5 + i * 7, poses=[k for k in rig.arms if k[-3:] not in ("_s1", "_s2", "_s3", "_s4")],
                                 moods=moods, timed=[(parse_time(str(t)), p_, float(h)) for t, p_, h in c.get("gestures", [])],
                                 auto=c.get("auto_gestures", True), rate=c.get("gesture_rate", sc.get("gesture_rate", "calm"))) if rig.arms else None
        if gest is not None and c.get("idle") in rig.arms:   # resting pose between gestures
            gest = [c["idle"] if g_ is None else g_ for g_ in gest]
        from pipeline.expression import idle_darts, lagged, listen_plan, mood_blinks
        xs_all = {cc["name"]: float(cc.get("x", 0.5)) for cc in sc["characters"]}
        lp = listen_plan(n, fps, name, who, xs_all, seed=3 + i * 29) if (movable and c.get("react", True) and len(xs_all) > 1) \
            else ([0] * n, [0.0] * n, [0.0] * n, [0.0] * n)
        chars.append(dict(name=name, placed=placed, rig=rig, mouth=mouth, vol=vol, mine=mine, moods=moods, growling=growling, lit=lit, lp=lp,
                          movable=movable, hmotion=hmotion, gest=gest,
                          track=build_track(list(c.get("actions", [])) + ([[b, "groove"] for b in beats] if beat_style == "groove" else []),
                                            n, fps, (W, H), float(c.get("x", 0.5))), hgroup=HeadGroup(rig) if movable else None,
                          tcache=TransformCache(400) if movable else None, hdim={},
                          blinks=mood_blinks(generate_blink_timeline(n, fps, seed=101 + i * 17), moods, fps),
                          darts=idle_darts(n, fps, seed=17 + i * 7, every=(4.0, 9.0)),
                          back_ang=lagged([h[0] + la for h, la in zip(hmotion, lp[1])]) if hmotion else None,
                          enter=float(c.get("enter", 0.0))))
        spoken = sum(mine) / fps
        print(f"   {name}: speaks {spoken:.1f}s" + (f", growls {sum(growling) / fps:.1f}s" if any(growling) else "")
              + (f", enters at {chars[-1]['enter']:.1f}s" if chars[-1]["enter"] else ""))

    bg_spec = sc.get("background")

    def _bg_rig(name):   # the background drawn for this canvas (a tall scene gets the tall layout)
        try:
            return resolve_character(name, f"{W}x{H}")
        except TypeError:
            return resolve_character(name)
    bg = None
    if bg_spec:
        p = Path(bg_spec)
        if not p.exists():
            p = Path(_bg_rig(bg_spec)) / "background.png"
        bg = Image.open(p).convert("RGB")
        scale = max(W / bg.width, H / bg.height)
        bg = bg.resize((round(bg.width * scale), round(bg.height * scale)), Image.LANCZOS)
        l, t = (bg.width - W) // 2, (bg.height - H) // 2
        bg = bg.crop((l, t, l + W, t + H))
    else:
        bg = Image.new("RGB", (W, H), (30, 30, 35))

    # phase 1 looks (opt-in): "sets": "layered" and/or "grade": "auto" | "warm" | ...
    backdrop = None
    if sc.get("sets", "layered") == "layered" and bg_spec and not Path(bg_spec).exists():
        from pipeline.backdrop import Backdrop
        backdrop = Backdrop.for_rig(_bg_rig(bg_spec), (W, H))
        if backdrop is None:
            print("   layered sets: this background has no layered version yet; using the flat one")
        else:
            print(f"   layered set: {backdrop.kind} (parallax, depth blur, set lighting)")
    from pipeline.grade import pick as pick_grade, saturate
    all_moods = [m for c in chars for m, sp in zip(c["moods"], c["mine"]) if sp]
    grader = pick_grade(sc.get("grade", "auto"), all_moods, backdrop.light.get("grade") if backdrop else None)
    sat = grader.sat if grader is not None else 1.0
    if grader is not None:
        print(f"   colour grade: {grader.name}")
    if backdrop is not None or grader is not None:
        from pipeline.backdrop import light_rig
        for c in chars:
            light_rig(c["rig"], backdrop.light if backdrop is not None else None, sat)
        if backdrop is not None:
            backdrop.saturate(sat)
        bg = saturate(bg, sat)
    sdir = backdrop.shadow_dir if backdrop is not None else 1
    life, finish = bool(sc.get("life", True)), bool(sc.get("finish", True))
    if finish and backdrop is not None:
        backdrop.add_bloom()
    if life:   # mood-aware breathing per character; neck chains that swing a beat behind
        from pipeline.life import breath_timeline, chain_swing
        for i, c in enumerate(chars):
            c["breath"] = breath_timeline(n, fps, c["moods"], phase=i * 1.9)
            if c["rig"].chain is not None and c["rig"].chain_pivot is not None:
                dys_ = [calculate_y_offset(c["vol"][f], f, fps, breath=c["breath"][f]) for f in range(n)]
                c["chain_ang"] = chain_swing([h[0] for h in c["hmotion"]] if c["hmotion"] else [0.0] * n, dys_, fps)

    fg_scene = None  # optional full-frame prop layer (a shared table), from a character's foreground.png
    if sc.get("foreground"):
        p = Path(sc["foreground"])
        if not p.exists():
            p = Path(resolve_character(sc["foreground"])) / "foreground.png"
        fg_scene = Image.open(p).convert("RGBA").resize((W, H), Image.LANCZOS)

    monitor = _open_monitor(sc.get("monitor"), scene_path.parent, fps, n)

    # ---- camera (Layer 2): punch-ins toward the speaker, optional shake, wide/close-up cuts
    from pipeline.camera import apply_camera, plan_camera, plan_cuts
    camcfg = sc.get("camera", {})
    faces = {}
    for c in chars:
        pl = c["placed"]
        if c["rig"].head_pivot is not None:
            px, py = c["rig"].head_pivot
        else:
            px, py = pl.rw / 2, pl.rh * 0.45
        faces[c["name"]] = (pl.cx + (px - pl.rw / 2) * pl.k, H + (py - pl.rh) * pl.k - 0.17 * pl.rh * pl.k)
    shots = plan_cuts(turns, faces, (W, H)) if camcfg.get("cuts", len(chars) > 1) else None

    def focus(f):
        return faces.get(who[f], (W / 2, H * 0.42))

    spk_moods = None
    if life:
        by_name = {c["name"]: c["moods"] for c in chars}
        spk_moods = [by_name[who[f]][f] if who[f] in by_name else "neutral" for f in range(n)]
    cam = plan_camera(volumes, fps, (W, H), focus=focus, style=camcfg.get("style", "auto"),
                      shake=bool(camcfg.get("shake", False)), shots=shots, life=life, moods=spk_moods)
    if shots:
        print(f"   camera: {sum(1 for s_ in shots if s_[1] > 1)} close-ups, "
              f"{sum(1 for s_ in shots if s_[1] == 1)} wide shots" + (", shake on" if camcfg.get("shake") else ""))

    import tempfile
    workdir = tempfile.mkdtemp(prefix="c2c_")
    extra_in, vmap = [], ["-map", "0:v"]
    if finish:   # vignette + grain inside the encoder
        from pipeline.finish import encoder_finish
        extra_in, vmap = encoder_finish((W, H), workdir, 2)
    cmd = [ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-i", audio_path, *extra_in, *vmap, "-map", "1:a",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", "-c:a", "aac", "-b:a", "192k", "-shortest", output_mp4]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for f in range(n):
            frame = backdrop.base(f, fps, cam[f] if cam is not None else None) if backdrop is not None else bg.copy()
            t = f / fps
            if monitor is not None:
                monitor.draw(frame)
            for c in chars:
                if t < c["enter"]:
                    continue
                # slide up from below on entrance
                slide = 0
                if c["enter"] and t < c["enter"] + ENTER_SECONDS:
                    p = (t - c["enter"]) / ENTER_SECONDS
                    slide = int((1 - (1 - (1 - p) ** 3)) * H * 0.6)
                dim = not c["mine"][f] and not c["lit"][f] and who[f] is not None
                parts = c["rig"].parts.get(c["moods"][f], c["rig"].parts["neutral"])
                ox, oy, visible = c["track"][f]
                if not visible:
                    continue
                br = c["breath"][f] if "breath" in c else None
                dy = round(calculate_y_offset(c["vol"][f], f + hash(c["name"]) % 50, fps, breath=br) * c["placed"].k) + slide + oy
                pl = c["placed"]
                if c["movable"]:
                    ang, hdy, hs = c["hmotion"][f]
                    gz, la, ldx, ldy = (c["lp"][0][f], c["lp"][1][f], c["lp"][2][f], c["lp"][3][f])
                    if gz == 0 and not c["mine"][f]:
                        gz = c["darts"][f]       # idle glances when not looking at anyone
                    ang += la
                    px, py = c["rig"].head_pivot
                    npx = pl.cx + (px - pl.rw / 2) * pl.k + ox + ldx * pl.k * pl.rh / 1080
                    npy = H + (py - pl.rh) * pl.k + dy + (hdy + ldy) * pl.k * pl.rh / 1080
                    if parts["head_back"] is not None:
                        hb = parts["head_back"]
                        bk = ("back", dim)
                        if bk not in c["hdim"]:
                            c["hdim"][bk] = _dimmed(hb.img) if dim else hb.img
                        img, x, y = c["tcache"].get(bk, c["hdim"][bk], hb.x, hb.y, (px, py), (c["back_ang"][f] * 0.85 if c["back_ang"] else ang * 0.6), pl.k * hs, pl.k * hs, (npx, npy))
                        frame.paste(img, (x, y), img)
                    layers = [parts["body"]]
                else:
                    layers = [parts["body"], parts["eyes_blink" if c["blinks"][f] else "eyes_open"]]
                    if parts["brows"] is not None:
                        layers.append(parts["brows"])
                    layers.append(c["rig"].mouths[c["mouth"][f]])
                for k_, L in enumerate(layers):
                    img, x, y = c["placed"].layer(L, dim)
                    if k_ == 0:
                        skey = ("shadow", id(L), dim)
                        if skey not in c["placed"].cache:
                            c["placed"].cache[skey] = drop_shadow(img, max(4, W // 160))
                        sh = c["placed"].cache[skey]
                        off = max(6, W // 110)
                        frame.paste(sh, (x + ox + sdir * off, y + dy + off // 2), sh)
                    frame.paste(img, (x + ox, y + dy), img)
                    if k_ == 0 and y + img.height >= H and dy < 0:
                        strip = img.crop((0, img.height - 1, img.width, img.height)).resize((img.width, -dy))
                        frame.paste(strip, (x + ox, H + dy), strip)
                if c["rig"].chain is not None:   # neck chain over the body
                    img, x, y = pl.layer(c["rig"].chain, dim)
                    if "chain_ang" in c and c["tcache"] is not None:
                        cpx, cpy = c["rig"].chain_pivot
                        spx, spy = pl.cx + (cpx - pl.rw / 2) * pl.k, H + (cpy - pl.rh) * pl.k
                        img, x, y = c["tcache"].get(("chain", dim), img, x, y, (spx, spy), c["chain_ang"][f], 1.0, 1.0,
                                                    (spx + ox, spy + dy))
                        frame.paste(img, (x, y), img)
                    else:
                        frame.paste(img, (x + ox, y + dy), img)
                from pipeline.headmotion import is_front
                front_arm = None
                gname = (c["gest"][f] or "rest") if c["gest"] is not None else None
                if gname in c["rig"].arms:
                    img, x, y = pl.layer(c["rig"].arms[gname], dim)
                    if is_front(gname):
                        front_arm = (img, x, y)
                    else:
                        frame.paste(img, (x + ox, y + dy), img)
                if c["movable"]:
                    mk = c["moods"][f] if c["moods"][f] in c["rig"].parts else "neutral"
                    gimg, gx, gy = c["hgroup"].compose(parts, mk, c["blinks"][f], c["mouth"][f], gz)
                    gk = (mk, c["blinks"][f], c["mouth"][f], dim, gz)
                    if gk not in c["hdim"]:
                        g_ = _dimmed(gimg) if dim else gimg
                        c["hdim"][gk] = (g_, drop_shadow(g_, max(4, W // 160)))
                    g_, gsh = c["hdim"][gk]
                    off = max(6, W // 110)
                    simg, sx_, sy_ = c["tcache"].get(("sh",) + gk, gsh, gx, gy, (px, py), ang, pl.k * hs, pl.k * hs, (npx, npy), fast=True)
                    frame.paste(simg, (sx_ + sdir * off, sy_ + off // 2), simg)
                    img, x, y = c["tcache"].get(gk, g_, gx, gy, (px, py), ang, pl.k * hs, pl.k * hs, (npx, npy))
                    frame.paste(img, (x, y), img)
                if front_arm is not None:
                    img, x, y = front_arm
                    frame.paste(img, (x + ox, y + dy), img)
                if c["rig"].foreground is not None:  # podium/desk: in front, doesn't bounce or dim
                    img, x, y = c["placed"].layer(c["rig"].foreground, False)
                    frame.paste(img, (x, y + slide), img)
            if fg_scene is not None:
                frame.paste(fg_scene, (0, 0), fg_scene)
            if backdrop is not None:
                backdrop.draw_near(frame, cam[f] if cam is not None else None)
            if cam is not None:
                frame = apply_camera(frame, cam[f])
            if grader is not None:
                frame = grader(frame)
            if captions is not None:
                captions.draw(frame, f)
            proc.stdin.write(frame.tobytes())
            if f % (fps * 5) == 0:
                print(f"   frame {f}/{n}", end="\r", flush=True)
    except BrokenPipeError:
        pass
    finally:
        proc.stdin.close()
        code = proc.wait()
        if monitor is not None:
            monitor.close()
        import shutil
        shutil.rmtree(workdir, ignore_errors=True)
    print(" " * 40, end="\r")
    if code != 0:
        raise RuntimeError(f"FFmpeg exited with code {code}")
