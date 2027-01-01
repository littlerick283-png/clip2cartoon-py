"""Cartoon Studio: a point-and-click page for making cartoon videos. Started by 'Cartoon Studio.bat'.

It runs a small web server on this computer only (127.0.0.1) and opens the page in your browser.
Nothing is sent anywhere: clips, transcripts and videos stay in the studio_work folder.

    python studio.py            # opens http://127.0.0.1:8765
    python studio.py --port 9000 --no-browser
"""
import argparse
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from studio_catalog import HIDDEN, ROOMS  # noqa: E402

UI = ROOT / "ui"
WORK = ROOT / "studio_work"
INPUTS, OUTPUTS, JOBS_DIR = WORK / "clips", WORK / "videos", WORK / "jobs"
for d in (INPUTS, OUTPUTS, JOBS_DIR):
    d.mkdir(parents=True, exist_ok=True)

SHAPES = {"landscape": (None, "1280x720"), "vertical": ("1080x1920", "720x1280"), "square": ("1080x1080", "720x720")}
MOODS = ["neutral", "happy", "angry", "sad", "surprised", "smug", "scared", "confused", "disgusted", "sleepy", "laugh"]
JOBS: dict[str, dict] = {}
_whisper = {}


# ---------------------------------------------------------------- helpers

def ffmpeg() -> str:
    from pipeline.deps import ffmpeg_exe
    return ffmpeg_exe()


def probe(path: Path) -> dict:
    r = subprocess.run([ffmpeg(), "-hide_banner", "-i", str(path)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    dur = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 0.0
    vid = re.search(r"Video: .*?(\d{2,5})x(\d{2,5})", r.stderr)
    return {"duration": round(dur, 2), "has_video": bool(vid),
            "size": [int(vid[1]), int(vid[2])] if vid else None, "has_audio": "Audio:" in r.stderr}


def safe_name(name: str) -> str:
    stem, ext = os.path.splitext(Path(name).name)
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", stem).strip("_")[:48] or "clip"
    return stem + (ext.lower() if re.fullmatch(r"\.[A-Za-z0-9]{1,5}", ext) else "")


def characters() -> list[dict]:
    out = []
    for p in sorted((ROOT / "characters").glob("*.json")):
        if p.stem in HIDDEN:
            continue
        try:
            spec = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        thumb = UI / "thumbs" / f"{p.stem}.jpg"
        out.append({"id": p.stem, "name": p.stem.replace("_", " ").title(),
                    "thumb": f"/thumbs/{p.stem}.jpg" if thumb.exists() else None,
                    "room": spec.get("background") if isinstance(spec.get("background"), str) else None})
    return out


def has_module(name: str) -> bool:
    import importlib.util
    return importlib.util.find_spec(name) is not None


def srt_time(t: float) -> str:
    t = max(0.0, t)
    h, rem = divmod(int(round(t * 1000)), 3600000)
    m, rem = divmod(rem, 60000)
    s, ms = divmod(rem, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def write_srt(lines: list[dict], path: Path) -> bool:
    rows = [l for l in lines if str(l.get("text", "")).strip()]
    if not rows:
        return False
    with open(path, "w", encoding="utf-8") as f:
        for i, l in enumerate(rows, 1):
            f.write(f"{i}\n{srt_time(float(l['start']))} --> {srt_time(float(l['end']))}\n{l['text'].strip()}\n\n")
    return True


def variant(char: str, room: str | None, tag: str) -> str:
    """A spec that is `char` placed in `room` (kept in my_variants/)."""
    if not room:
        return char
    var = ROOT / "my_variants"
    var.mkdir(exist_ok=True)
    p = var / f"{char}_{room}.json"
    p.write_text(json.dumps({"preset": char, "name": f"{char}_in_{room}", "background": room}, indent=1),
                 encoding="utf-8")
    return str(p)


# ---------------------------------------------------------------- jobs

def new_job(kind: str) -> dict:
    jid = uuid.uuid4().hex[:10]
    job = {"id": jid, "kind": kind, "status": "running", "stage": "Starting", "progress": 0.0,
           "log": [], "result": None, "error": None, "started": time.time(), "proc": None}
    JOBS[jid] = job
    return job


def public(job: dict) -> dict:
    return {k: v for k, v in job.items() if k != "proc"} | {"log": job["log"][-14:],
                                                            "elapsed": round(time.time() - job["started"])}


STAGES = [(r"^1\. Reading audio", "Reading the audio", 0.03), (r"Building character", "Drawing the character", 0.05),
          (r"^2\. Lip sync", "Matching the mouth to the voice", 0.10),
          (r"First run: downloading Rhubarb", "Downloading the lip-sync tool (first time only)", 0.08),
          (r"^3\. ", "Planning moods, moves and captions", 0.18),
          (r"rendering (\w+)'s close-up", "Filming {0}'s close-up", None),
          (r"^4\. Drawing", "Drawing every frame", 0.20)]


def run_render(job: dict, cmd: list[str], output: Path) -> None:
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    try:
        proc = subprocess.Popen(cmd, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        job["proc"] = proc
        buf = b""
        shots_done, shots_total = 0, 1
        while True:
            ch = proc.stdout.read(1)
            if not ch:
                break
            if ch not in (b"\n", b"\r"):
                buf += ch
                continue
            line = buf.decode("utf-8", "replace").strip()
            buf = b""
            if not line:
                continue
            m = re.match(r"frame (\d+)/(\d+)", line)
            if m:
                frac = int(m[1]) / max(1, int(m[2]))
                if job.get("closeups"):
                    frac = (shots_done - 1 + frac) / shots_total if shots_done else frac
                job["progress"] = max(job["progress"], 0.2 + 0.78 * frac)
                continue
            job["log"].append(line)
            m = re.search(r"close-ups: (\d+) shots", line)
            if m:
                shots_total = max(1, int(m[1]))
            for pat, label, prog in STAGES:
                mm = re.search(pat, line)
                if mm:
                    job["stage"] = label.format(*(g.title() for g in mm.groups()))
                    if prog is not None:
                        job["progress"] = max(job["progress"], prog)
                    if "close-up" in pat:
                        shots_done += 1
        proc.wait()
        if job["status"] == "cancelled":
            return
        if proc.returncode == 0 and output.exists():
            job.update(status="done", progress=1.0, stage="Done",
                       result={"video": f"/videos/{output.name}", "path": str(output), "name": output.name})
        else:
            tail = "\n".join(job["log"][-6:])
            job.update(status="error", error=f"The render stopped.\n{tail}")
    except Exception as e:  # noqa: BLE001
        job.update(status="error", error=str(e))


def start_make(req: dict) -> dict:
    clip = INPUTS / safe_name(req["clip"])
    if not clip.exists():
        raise ValueError("That clip is no longer in studio_work/clips. Add it again.")
    shape = req.get("shape", "landscape")
    full, fast = SHAPES.get(shape, SHAPES["landscape"])
    canvas = fast if req.get("fast") else full
    fps = "24" if req.get("fast") else "30"
    cast = req.get("cast") or []
    if not cast:
        raise ValueError("Pick a character first.")
    job = new_job("make")
    jd = JOBS_DIR / job["id"]
    jd.mkdir()
    stamp = time.strftime("%H%M%S")
    output = OUTPUTS / f"{clip.stem}_{'group' if len(cast) > 1 else cast[0]['character']}_{stamp}.mp4"
    lines = req.get("lines") or []
    srt = jd / "captions.srt"
    has_srt = write_srt(lines, srt)
    py = sys.executable
    if len(cast) == 1:
        c = cast[0]
        char = variant(c["character"], c.get("room"), job["id"])
        cmd = [py, "main.py", str(clip), "-c", char, "-o", str(output), "--fps", fps,
               "--camera", req.get("camera", "calm"), "--base-mood", c.get("mood", "neutral"),
               "--caption-pos", req.get("caption_pos", "bottom")]
        if canvas:
            cmd += ["--canvas", canvas]
        if has_srt:
            cmd += ["-t", str(srt)]
        if not req.get("captions", True):
            cmd.append("--no-captions")
        if req.get("moods") == "steady":
            cmd += ["--moods", "off"]
    else:
        W, H = (int(v) for v in (canvas or "1920x1080").split("x"))
        closeups = req.get("layout") == "closeups"
        names = [f"p{i}" for i in range(len(cast))]
        n = len(cast)
        room = req.get("room") or cast[0].get("room")
        chars = []
        for i, c in enumerate(cast):
            spec = variant(c["character"], c.get("room") or room, job["id"]) if closeups else c["character"]
            entry = {"name": names[i], "character": spec, "base_mood": c.get("mood", "neutral")}
            if closeups:
                entry["background"] = spec
            else:
                entry["x"] = round((i + 0.5) / n, 3)
                entry["scale"] = {1: 0.9, 2: 0.82, 3: 0.7, 4: 0.6}.get(n, 0.52) * (1.25 if H > W else 1.0)
            chars.append(entry)
        speakers = []
        spoken = sorted((l for l in lines if l.get("who") is not None), key=lambda l: float(l["start"]))
        for j, l in enumerate(spoken):
            who = int(l["who"])
            if not 0 <= who < n:
                continue
            start, end = float(l["start"]), float(l["end"])
            if speakers and speakers[-1][2] == names[who]:
                speakers[-1][1] = end
            else:
                speakers.append([start, end, names[who]])
        if not speakers:
            speakers = [[0, probe(clip)["duration"] + 1, names[0]]]
        scene = {"canvas": f"{W}x{H}", "characters": chars, "speakers": speakers,
                 "camera": {"style": req.get("camera", "calm"), "cuts": False}}
        if closeups:
            scene["layout"] = "closeups"
        else:
            scene["background"] = variant(cast[0]["character"], room, job["id"]) if room else cast[0]["character"]
        (jd / "scene.json").write_text(json.dumps(scene, indent=1), encoding="utf-8")
        job["closeups"] = closeups
        cmd = [py, "scene.py", str(clip), str(jd / "scene.json"), "-o", str(output), "--fps", fps,
               "--caption-pos", req.get("caption_pos", "bottom")]
        if has_srt:
            cmd += ["-t", str(srt)]
        if not req.get("captions", True):
            cmd.append("--no-captions")
    (jd / "command.txt").write_text(" ".join(f'"{a}"' if " " in a else a for a in cmd), encoding="utf-8")
    threading.Thread(target=run_render, args=(job, cmd, output), daemon=True).start()
    return public(job)


def run_transcribe(job: dict, clip: Path) -> None:
    try:
        import numpy as np
        job["stage"] = "Getting the audio"
        raw = subprocess.run([ffmpeg(), "-loglevel", "error", "-i", str(clip), "-vn", "-ac", "1", "-ar", "16000",
                              "-f", "s16le", "-"], capture_output=True,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        audio = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
        duration = len(audio) / 16000
        job["progress"] = 0.08
        if "model" not in _whisper:
            job["stage"] = "Loading the listening model (first time downloads about 480 MB)"
            from faster_whisper import WhisperModel
            _whisper["model"] = WhisperModel("small", device="cpu", compute_type="int8")
        job["stage"] = "Writing down what's said"
        segs, _info = _whisper["model"].transcribe(audio, vad_filter=True)
        lines = []
        for s in segs:
            lines.append({"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip(), "who": 0})
            job["progress"] = min(0.98, 0.1 + 0.88 * s.end / max(duration, 0.1))
        guess_speakers(audio, lines)
        job.update(status="done", progress=1.0, stage="Done", result={"lines": lines})
    except ImportError:
        job.update(status="error", error="Automatic transcripts need faster-whisper, which isn't installed. "
                                          "Type the lines in by hand instead.")
    except Exception as e:  # noqa: BLE001
        job.update(status="error", error=str(e))


def guess_speakers(audio, lines: list[dict]) -> None:
    """Rough first guess of who says each line, by voice pitch (two groups). Easy to fix by tapping."""
    import numpy as np
    feats = []
    for l in lines:
        seg = audio[int(l["start"] * 16000):int(l["end"] * 16000)]
        if len(seg) < 1600:
            feats.append(None)
            continue
        fr = seg[: len(seg) // 512 * 512].reshape(-1, 512)
        fr = fr[np.abs(fr).mean(1) > np.abs(fr).mean() * 0.6]
        if len(fr) < 3:
            feats.append(None)
            continue
        spec = np.abs(np.fft.rfft(fr * np.hanning(512), axis=1)).mean(0)
        freqs = np.fft.rfftfreq(512, 1 / 16000)
        feats.append(float((spec * freqs).sum() / spec.sum()))
    vals = [f for f in feats if f is not None]
    if len(vals) < 4 or (max(vals) - min(vals)) < 250:
        return
    lo, hi = min(vals), max(vals)
    for _ in range(10):
        a = [v for v in vals if abs(v - lo) <= abs(v - hi)]
        b = [v for v in vals if abs(v - lo) > abs(v - hi)]
        if not a or not b:
            return
        lo, hi = sum(a) / len(a), sum(b) / len(b)
    if abs(hi - lo) < 180:
        return
    first = next(f for f in feats if f is not None)
    for l, f in zip(lines, feats):
        if f is not None:
            l["who"] = 0 if (abs(f - lo) <= abs(f - hi)) == (abs(first - lo) <= abs(first - hi)) else 1


def open_in_folder(path: Path) -> None:
    try:
        if os.name == "nt":
            subprocess.Popen(["explorer", "/select,", str(path)])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path.parent)])
    except Exception:
        pass


# ---------------------------------------------------------------- web server

class Handler(BaseHTTPRequestHandler):
    server_version = "CartoonStudio"

    def log_message(self, *_):
        pass

    def send_json(self, data, code=200):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path: Path):
        if not path.is_file():
            return self.send_error(404)
        size = path.stat().st_size
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        rng = self.headers.get("Range")
        start, end = 0, size - 1
        if rng and (m := re.match(r"bytes=(\d*)-(\d*)", rng)):
            if m[1]:
                start = int(m[1])
                end = int(m[2]) if m[2] else end
            elif m[2]:
                start = size - int(m[2])
            end = min(end, size - 1)
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        with open(path, "rb") as f:
            f.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = f.read(min(1 << 16, left))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    return
                left -= len(chunk)

    def within(self, base: Path, rel: str) -> Path | None:
        p = (base / unquote(rel)).resolve()
        return p if p.is_relative_to(base.resolve()) else None

    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            return self.send_file(UI / "index.html")
        if path == "/api/catalog":
            return self.send_json({
                "characters": characters(), "moods": MOODS,
                "rooms": [{"id": k, "name": v, "thumb": f"/thumbs/rooms/{k}.jpg"} for k, v in ROOMS.items()],
                "can_transcribe": has_module("faster_whisper"),
                "videos": [{"name": p.name, "video": f"/videos/{p.name}", "path": str(p)} for p in
                           sorted(OUTPUTS.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)[:12]]})
        if path.startswith("/api/job/"):
            job = JOBS.get(path.rsplit("/", 1)[1])
            return self.send_json(public(job) if job else {"status": "missing"}, 200 if job else 404)
        for prefix, base in (("/thumbs/", UI / "thumbs"), ("/ui/", UI), ("/videos/", OUTPUTS), ("/clips/", INPUTS)):
            if path.startswith(prefix):
                p = self.within(base, path[len(prefix):])
                return self.send_file(p) if p else self.send_error(403)
        self.send_error(404)

    def read_json(self) -> dict:  # noqa: D401
        n = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(n) or b"{}")

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            if path == "/api/upload":
                name = safe_name(unquote(self.headers.get("X-Filename", "clip.mp4")))
                dst = INPUTS / name
                if dst.exists():
                    dst = INPUTS / f"{Path(name).stem}_{time.strftime('%H%M%S')}{Path(name).suffix}"
                left = int(self.headers.get("Content-Length", 0))
                with open(dst, "wb") as f:
                    while left > 0:
                        chunk = self.rfile.read(min(1 << 20, left))
                        if not chunk:
                            break
                        f.write(chunk)
                        left -= len(chunk)
                info = probe(dst)
                if not info["has_audio"]:
                    dst.unlink(missing_ok=True)
                    return self.send_json({"error": "That file has no sound in it. Pick a clip with a voice."}, 400)
                poster = None
                if info["has_video"]:
                    pp = INPUTS / f"{dst.stem}_poster.jpg"
                    subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-ss", str(min(1.0, info["duration"] / 2)),
                                    "-i", str(dst), "-frames:v", "1", "-vf", "scale=480:-2", str(pp)],
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                    poster = f"/clips/{pp.name}" if pp.exists() else None
                return self.send_json({"clip": dst.name, "url": f"/clips/{dst.name}", "poster": poster, **info})
            if path == "/api/transcribe":
                req = self.read_json()
                clip = INPUTS / safe_name(req["clip"])
                job = new_job("transcribe")
                threading.Thread(target=run_transcribe, args=(job, clip), daemon=True).start()
                return self.send_json(public(job))
            if path == "/api/make":
                return self.send_json(start_make(self.read_json()))
            if path == "/api/cancel":
                job = JOBS.get(self.read_json().get("id", ""))
                if job and job.get("proc") and job["status"] == "running":
                    job["status"] = "cancelled"
                    job["proc"].kill()
                return self.send_json({"ok": True})
            if path == "/api/reveal":
                p = self.within(OUTPUTS, Path(self.read_json().get("name", "")).name)
                if p and p.exists():
                    open_in_folder(p)
                return self.send_json({"ok": True})
        except ValueError as e:
            return self.send_json({"error": str(e)}, 400)
        except Exception as e:  # noqa: BLE001
            return self.send_json({"error": f"Something went wrong: {e}"}, 500)
        self.send_error(404)


def main():
    ap = argparse.ArgumentParser(description="Cartoon Studio")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    port = a.port
    for _ in range(20):
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
            break
        except OSError:
            port += 1
    else:
        sys.exit("No free port found.")
    url = f"http://127.0.0.1:{port}/"
    print(f"Cartoon Studio is open at {url}")
    print("Keep this window open while you use it. Close it to quit.")
    if not a.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
