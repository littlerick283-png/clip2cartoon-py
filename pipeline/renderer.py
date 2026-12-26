"""Layered puppet compositor streaming raw frames into FFmpeg over stdin.

Rig folder:
    body.png  eyes_open.png  eyes_blink.png  [brows.png]  [background.png]
    mouths/A..H,X.png
    [expressions/<mood>/{body,eyes_open,eyes_blink,brows}.png]   any subset, per mood
    [foreground.png]   drawn over the character (podium, desk, crowd); doesn't bounce
    [chain.png]        neck chain, drawn over the body; pinned at rig.json "chain_pivot"
All PNGs share one canvas size. Each layer is cropped to its visible pixels on
load, so per-frame work is one big paste (body) plus a few small ones.
"""
import subprocess
from pathlib import Path

from PIL import Image

from pipeline.animator import calculate_squash, calculate_y_offset
from pipeline.deps import ffmpeg_exe

SHAPES = ["A", "B", "C", "D", "E", "F", "G", "H", "X", "K", "L"]
SHAPE_FALLBACK = {"G": "B", "H": "C", "X": "A", "K": "B", "L": "D"}   # K, L: laughing mouths
SQUASH_STEPS = 8


def drop_shadow(img, blur, opacity=0.32):
    """Soft shadow from a layer's silhouette (cast down-right, light from the top-left)."""
    from PIL import ImageFilter
    a = img.getchannel("A").point(lambda v: int(v * opacity)).filter(ImageFilter.GaussianBlur(blur))
    sh = Image.new("RGBA", img.size, (12, 10, 20, 0))
    sh.putalpha(a)
    return sh


class Layer:
    """A cropped RGBA image plus its position on the full canvas."""

    def __init__(self, img: Image.Image):
        box = img.getbbox() or (0, 0, 1, 1)
        self.img = img.crop(box)
        self.x, self.y = box[0], box[1]


class Rig:
    def __init__(self, rig_dir: str):
        root = Path(rig_dir)
        self.root = root
        meta = root / "rig.json"
        import json as _json
        meta_d = _json.loads(meta.read_text(encoding="utf-8")) if meta.exists() else {}
        self.head_pivot = tuple(meta_d["head_pivot"]) if "head_pivot" in meta_d else None
        self.chain_pivot = tuple(meta_d["chain_pivot"]) if "chain_pivot" in meta_d else None
        body = Image.open(root / "body.png").convert("RGBA")
        self.size = body.size

        def load(p: Path) -> Layer | None:
            if not p.exists():
                return None
            img = Image.open(p).convert("RGBA")
            if img.size != self.size:
                raise ValueError(f"{p} is {img.size}, body.png is {self.size}; all layers must match.")
            return Layer(img)

        base = {
            "body": Layer(body),
            "eyes_open": load(root / "eyes_open.png"),
            "eyes_blink": load(root / "eyes_blink.png"),
            "brows": load(root / "brows.png"),
            "head": load(root / "head.png"),            # separate head (Layer 1); None for older rigs
            "head_back": load(root / "head_back.png"),  # hair that hangs behind the shoulders
            "eyes_left": load(root / "eyes_left.png"),   # glancing (optional)
            "eyes_right": load(root / "eyes_right.png"),
        }
        if base["eyes_open"] is None or base["eyes_blink"] is None:
            raise FileNotFoundError("Rig needs eyes_open.png and eyes_blink.png")
        self.parts = {"neutral": base}
        exp = root / "expressions"
        if exp.is_dir():
            for d in sorted(exp.iterdir()):
                if d.is_dir():
                    parts = dict(base)
                    for name in ("body", "eyes_open", "eyes_blink", "brows", "mouth_rest"):
                        layer = load(d / f"{name}.png")
                        if layer is not None:
                            parts[name] = layer
                    self.parts[d.name.lower()] = parts

        self.chain = load(root / "chain.png")   # neck chain on its own layer (swings with life on)
        fg = load(root / "foreground.png")  # drawn in front of the character (podium, desk, crowd)
        self.foreground = fg
        self.arms = {q.stem: Layer(Image.open(q).convert("RGBA")) for q in sorted((root / "arms").glob("*.png"))} \
            if (root / "arms").is_dir() else {}
        self.mouths: dict[str, Layer] = {}
        for s in SHAPES:
            layer = load(root / "mouths" / f"{s}.png")
            if layer:
                self.mouths[s] = layer
        for s in SHAPES:
            if s not in self.mouths:
                alt = SHAPE_FALLBACK.get(s)
                if alt not in self.mouths:
                    raise FileNotFoundError(f"Rig is missing mouths/{s}.png (and fallback {alt}.png)")
                self.mouths[s] = self.mouths[alt]

    @property
    def moods(self) -> set[str]:
        return set(self.parts)


def render_video(
    rig_dir: str,
    original_audio: str,
    output_mp4: str,
    mouth_timeline: list[str],
    blink_timeline: list[bool],
    volumes: list[float],
    fps: int = 30,
    bg_color: tuple = (30, 30, 35),
    bg_image: str | None = None,
    squash: bool = True,
    crf: int = 20,
    mood_timeline: list[str] | None = None,
    captions=None,
    bg_schedule: list[tuple[float, "Image.Image"]] | None = None,
    head_motion: bool = True,
    camera: str = "auto",
    shake: bool = False,
    gesture_at: list | None = None,
    gestures_auto: bool = True,
    gesture_rate: str = "calm",
    idle_pose: str | None = None,
    beats: list | None = None,
    sets: str = "layered",
    grade: str | None = "auto",
    life: bool = False,
    finish: bool = False,
):
    rig = Rig(rig_dir)
    backdrop = None
    if sets == "layered" and not bg_image and not bg_schedule:
        from pipeline.backdrop import Backdrop, light_rig
        backdrop = Backdrop.for_rig(rig.root, rig.size)
        if backdrop is None:
            print("   layered sets: this background has no layered version yet; using the flat one")
        else:
            print(f"   layered set: {backdrop.kind} (parallax, depth blur, set lighting)")
    from pipeline.grade import pick as pick_grade, saturate
    grader = pick_grade(grade, mood_timeline, backdrop.light.get("grade") if backdrop else None)
    sat = grader.sat if grader is not None else 1.0
    if grader is not None:
        print(f"   colour grade: {grader.name}")
    if backdrop is not None or grader is not None:
        from pipeline.backdrop import light_rig
        light_rig(rig, backdrop.light if backdrop is not None else None, sat)
        if backdrop is not None:
            backdrop.saturate(sat)
    if finish and backdrop is not None:
        backdrop.add_bloom()
    sdir = backdrop.shadow_dir if backdrop is not None else 1   # drop shadows fall away from the light
    from pipeline.expression import laugh_mouths, laugh_motion
    mouth_timeline = laugh_mouths(mouth_timeline, mood_timeline, volumes)
    from pipeline.expression import idle_darts, lagged, mood_blinks
    blink_timeline = mood_blinks(blink_timeline, mood_timeline, fps)
    darts = idle_darts(len(mouth_timeline), fps, seed=5)
    width, height = rig.size
    if width % 2 or height % 2:
        raise ValueError("Canvas width and height must be even for H.264.")

    bg_path = bg_image or (rig.root / "background.png" if (rig.root / "background.png").exists() else None)
    if bg_path:
        bg = Image.open(bg_path).convert("RGB").resize((width, height))
    else:
        bg = Image.new("RGB", (width, height), tuple(bg_color[:3]))

    # bg_schedule: [(start_seconds, RGB image), ...] -> hard cut to each at its time
    sched = sorted(((t, im.convert("RGB").resize((width, height))) for t, im in (bg_schedule or [])), key=lambda x: x[0])
    if sat != 1.0:
        bg = saturate(bg, sat)
        sched = [(t, saturate(im, sat)) for t, im in sched]

    cx = width / 2
    scaled: dict[tuple[int, int], tuple[Image.Image, int, int]] = {}

    def place(layer: Layer, level: int) -> tuple[Image.Image, int, int]:
        """Layer scaled about the bottom-centre of the canvas (squash-and-stretch)."""
        key = (id(layer), level)
        if key not in scaled:
            if level == 0:
                scaled[key] = (layer.img, layer.x, layer.y)
            else:
                sx, sy = calculate_squash(level / SQUASH_STEPS)
                w, h = layer.img.size
                # Round each edge separately so neighbouring layers stay aligned
                x0, x1 = round(cx + (layer.x - cx) * sx), round(cx + (layer.x + w - cx) * sx)
                y0, y1 = round(height + (layer.y - height) * sy), round(height + (layer.y + h - height) * sy)
                scaled[key] = (layer.img.resize((max(1, x1 - x0), max(1, y1 - y0)), Image.BILINEAR), x0, y0)
        return scaled[key]

    import tempfile
    workdir = tempfile.mkdtemp(prefix="c2c_")
    extra_in, vmap = [], ["-map", "0:v"]
    if finish:   # vignette + grain inside the encoder (its own process)
        from pipeline.finish import encoder_finish
        extra_in, vmap = encoder_finish((width, height), workdir, 2)
    ffmpeg_cmd = [
        ffmpeg_exe(), "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{width}x{height}", "-r", str(fps),
        "-i", "-",
        "-i", original_audio,
        *extra_in,
        *vmap, "-map", "1:a",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf),
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest",
        output_mp4,
    ]
    process = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)

    n = len(mouth_timeline)
    movable = head_motion and rig.head_pivot is not None and rig.parts["neutral"]["head"] is not None
    if movable:
        from pipeline.headmotion import HeadGroup, TransformCache, generate_head_motion
        tcache = TransformCache()
        hmotion = laugh_motion(generate_head_motion(volumes, mouth_timeline, fps), mood_timeline, volumes, fps)
        if beats:
            from pipeline.expression import beat_nods
            hmotion = beat_nods(hmotion, beats, fps)
        back_ang = lagged([h[0] for h in hmotion])   # hanging hair swings a beat behind the head
    dys = None
    chain_ang = None
    if life:   # mood-aware breathing; a neck chain that swings a beat behind
        from pipeline.life import breath_timeline, chain_swing
        breath = breath_timeline(n, fps, mood_timeline)
        dys = [calculate_y_offset(volumes[i], i, fps, breath=breath[i]) for i in range(n)]
        if rig.chain is not None and rig.chain_pivot is not None:
            from pipeline.headmotion import TransformCache as _TC
            chain_cache = _TC(300)
            chain_ang = chain_swing([h[0] for h in hmotion] if movable else [0.0] * n, dys, fps, height / 1080)
    gestures = None
    if rig.arms:
        from pipeline.headmotion import generate_gestures
        gestures = generate_gestures(volumes, mouth_timeline, fps, poses=[k for k in rig.arms if k[-3:] not in ("_s1", "_s2", "_s3", "_s4")],
                                     moods=mood_timeline, timed=gesture_at, auto=gestures_auto, rate=gesture_rate)
        if idle_pose in rig.arms:  # resting pose between gestures
            gestures = [idle_pose if g_ is None else g_ for g_ in gestures]
        hgroup = HeadGroup(rig)
        hshadows = {}
        hscale = height / 1080
    from pipeline.camera import apply_camera, plan_camera
    if rig.head_pivot is not None:   # push toward the face: a bit above the neck pivot
        fpt = (rig.head_pivot[0], rig.head_pivot[1] - height * 0.17)
    else:
        fpt = (width / 2, height * 0.42)
    cam = plan_camera(volumes, fps, (width, height), focus=lambda f: fpt, style=camera, shake=shake,
                      life=life, moods=mood_timeline)
    try:
        for i in range(n):
            if backdrop is not None:
                frame = backdrop.base(i, fps, cam[i] if cam is not None else None)
            elif sched:
                cur = bg
                for t0, im in sched:
                    if i / fps >= t0:
                        cur = im
                frame = cur.copy()
            else:
                frame = bg.copy()
            mood = mood_timeline[i] if mood_timeline else "neutral"
            parts = rig.parts.get(mood, rig.parts["neutral"])
            level = round(volumes[i] * SQUASH_STEPS) if squash else 0
            dy = dys[i] if dys is not None else calculate_y_offset(volumes[i], i, fps)

            if movable:
                ang, hdy, hs = hmotion[i]
                sx, sy = calculate_squash(level / SQUASH_STEPS) if level else (1.0, 1.0)
                px, py = rig.head_pivot
                npx = cx + (px - cx) * sx
                npy = height + (py - height) * sy + dy + hdy * hscale
                # hair behind the shoulders turns with the head, under the torso
                if parts["head_back"] is not None:
                    hb = parts["head_back"]
                    img, x, y = tcache.get(("back", mood), hb.img, hb.x, hb.y, (px, py), back_ang[i] * 0.85, sx * hs, sy * hs, (npx, npy))
                    frame.paste(img, (x, y), img)
            layers = [parts["body"]] if movable else [parts["body"], parts["eyes_blink" if blink_timeline[i] else "eyes_open"]]
            if not movable:
                if parts["brows"] is not None:
                    layers.append(parts["brows"])
                layers.append(rig.mouths[mouth_timeline[i]])

            for k, layer in enumerate(layers):
                img, x, y = place(layer, level)
                if k == 0:
                    skey = ("shadow", id(layer), level)
                    if skey not in scaled:
                        scaled[skey] = (drop_shadow(img, max(4, width // 160)), 0, 0)
                    sh = scaled[skey][0]
                    off = max(6, width // 110)
                    frame.paste(sh, (x + sdir * off, y + dy + off // 2), sh)
                frame.paste(img, (x, y + dy), img)
                if k == 0 and y + img.height >= height and dy < 0:
                    # Body runs off the bottom edge: bouncing up would open a gap, so
                    # stretch its bottom row down to cover it.
                    strip = img.crop((0, img.height - 1, img.width, img.height)).resize((img.width, -dy))
                    frame.paste(strip, (x, height + dy), strip)

            if rig.chain is not None:   # neck chain over the body (swinging when life is on)
                if chain_ang is not None:
                    sxc, syc = calculate_squash(level / SQUASH_STEPS) if level else (1.0, 1.0)
                    cpx, cpy = rig.chain_pivot
                    cimg, cx_, cy_ = chain_cache.get("chain", rig.chain.img, rig.chain.x, rig.chain.y, (cpx, cpy),
                                                     chain_ang[i], sxc, syc,
                                                     (cx + (cpx - cx) * sxc, height + (cpy - height) * syc + dy))
                    frame.paste(cimg, (cx_, cy_), cimg)
                else:
                    cimg, cx_, cy_ = place(rig.chain, level)
                    frame.paste(cimg, (cx_, cy_ + dy), cimg)
            from pipeline.headmotion import is_front
            front_arm = None
            gname = (gestures[i] or "rest") if gestures is not None else None
            if gname in rig.arms:
                al = rig.arms[gname]
                if is_front(gname):
                    front_arm = al
                else:
                    frame.paste(al.img, (al.x, al.y + dy), al.img)
            if movable:
                mood_key = mood if mood in rig.parts else "neutral"
                gimg, gx, gy = hgroup.compose(parts, mood_key, blink_timeline[i], mouth_timeline[i], darts[i])
                skey = (mood_key, blink_timeline[i], mouth_timeline[i], darts[i])
                if skey not in hshadows:
                    hshadows[skey] = drop_shadow(gimg, max(4, width // 160))
                off = max(6, width // 110)
                simg, sx_, sy_ = tcache.get(("shadow",) + skey, hshadows[skey], gx, gy, (px, py), ang, sx * hs, sy * hs, (npx, npy), fast=True)
                frame.paste(simg, (sx_ + sdir * off, sy_ + off // 2), simg)
                img, x, y = tcache.get(skey, gimg, gx, gy, (px, py), ang, sx * hs, sy * hs, (npx, npy))
                frame.paste(img, (x, y), img)
            if front_arm is not None:  # hand over the face (facepalm, salute...)
                frame.paste(front_arm.img, (front_arm.x, front_arm.y + dy), front_arm.img)

            if rig.foreground is not None:
                fgl = rig.foreground
                frame.paste(fgl.img, (fgl.x, fgl.y), fgl.img)
            if backdrop is not None:
                backdrop.draw_near(frame, cam[i] if cam is not None else None)
            if cam is not None:
                frame = apply_camera(frame, cam[i])
            if grader is not None:
                frame = grader(frame)
            if captions is not None:
                captions.draw(frame, i)
            process.stdin.write(frame.tobytes())
            if i % (fps * 5) == 0:
                print(f"   frame {i}/{n}", end="\r", flush=True)
    except BrokenPipeError:
        pass
    finally:
        process.stdin.close()
        code = process.wait()
        import shutil
        shutil.rmtree(workdir, ignore_errors=True)
    print(" " * 40, end="\r")
    if code != 0:
        raise RuntimeError(f"FFmpeg exited with code {code}")
