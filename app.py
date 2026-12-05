"""Cartoon Maker: a simple window for making cartoon videos. Started by 'Cartoon Maker.bat'.

Pick a voice clip, pick a character, click Make video. The video is saved next to
the clip as <name>_cartoon.mp4 and opens when it's done.
"""
import json
import os
import queue
import subprocess
import sys
import threading
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# Characters that are only scenery or extras for scenes; not offered on their own.
HIDDEN = {"interrogation_set", "staffer_a", "staffer_b"}
FORMATS = {"Landscape (YouTube)": None, "Vertical (TikTok / Reels / Shorts)": "1080x1920", "Square": "1080x1080"}
MOODS = {"Normal": "neutral", "Fired up (angry)": "angry", "Happy": "happy", "Sad": "sad", "Surprised": "surprised",
         "Smug": "smug", "Scared": "scared", "Confused": "confused", "Disgusted": "disgusted", "Sleepy": "sleepy", "Laughing": "laugh"}
FACES = {"Keep the character's own": None, "Round": "round", "Oval": "oval", "Square jaw": "square", "Long": "long",
         "Wide": "wide", "Heart": "heart", "Jowly": "jowly"}
FAST_CANVAS = {None: "1280x720", "1080x1920": "720x1280", "1080x1080": "720x720"}
AUDIO_TYPES = [("Audio or video", "*.mp3 *.wav *.m4a *.aac *.ogg *.flac *.mp4 *.mov *.mkv *.webm"), ("All files", "*.*")]


def character_choices() -> dict[str, str]:
    """Friendly name -> character id (preset name, or a folder path for your own art)."""
    out = {}
    if (HERE / "my_character" / "body.png").exists():
        out["My own character (my_character folder)"] = str(HERE / "my_character")
    if (HERE / "character.json").exists():
        out["My custom character (character.json)"] = str(HERE / "character.json")
    for p in sorted((HERE / "characters").glob("*.json")):
        if p.stem not in HIDDEN:
            out[p.stem.replace("_", " ").title()] = p.stem
    return out


def find_script(media: Path) -> Path | None:
    for ext in (".srt", ".txt"):
        if media.with_suffix(ext).exists():
            return media.with_suffix(ext)
    return None


def with_face(character: str, face: str | None) -> str:
    """A spec that is `character` with a different face shape (saved under my_variants/)."""
    if not face or Path(character).is_dir():
        return character
    base = Path(character).stem
    var = HERE / "my_variants"
    var.mkdir(exist_ok=True)
    p = var / f"{base}_{face}.json"
    p.write_text(json.dumps({"preset": character, "name": f"{base}_{face}", "face": face}, indent=1), encoding="utf-8")
    return str(p)


def make_video(media: str, character: str, canvas: str | None, captions: bool, mood: str,
               script: str | None, log=print, face: str | None = None, beat_sync: bool = False,
               fast: bool = False) -> Path:
    """Everything the Make video button does; usable without the window too.
    fast: smaller video (720p) at 24 fps, roughly twice as quick on slower computers."""
    from main import build_avatar_video, resolve_character
    media_p = Path(media)
    out = media_p.with_name(media_p.stem + "_cartoon.mp4")
    if fast:
        canvas = FAST_CANVAS.get(canvas, canvas)
    rig = resolve_character(with_face(character, face), canvas)
    build_avatar_video(str(media_p), str(rig), str(out), transcript_path=script, fps=24 if fast else 30,
                       captions=captions, base_mood=mood, beat_sync=beat_sync,
                       clean="light" if beat_sync else "clean")
    return out


def analyze(media: str) -> tuple[Path, dict]:
    """Analyze button: camera cuts, people, who talks, music beat (needs Install Extras)."""
    sys.path.insert(0, str(HERE / "tools"))
    from analyze_clip import analyze as run
    out = HERE / "drafts" / Path(media).stem
    return out, run(media, str(out))


def open_file(path: Path) -> None:
    try:
        if os.name == "nt":
            os.startfile(path)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except Exception:
        pass


class QueueWriter:
    """Sends print() output from the worker thread to the window's log box."""

    def __init__(self, q):
        self.q = q

    def write(self, text):
        if text:
            self.q.put(text)

    def flush(self):
        pass


def run_app():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    from PIL import Image, ImageTk

    root = tk.Tk()
    root.title("Cartoon Maker")
    root.geometry("760x840")
    root.minsize(640, 560)
    pad = {"padx": 10, "pady": 6}

    chars = character_choices()
    media_var = tk.StringVar()
    script_var = tk.StringVar()
    char_var = tk.StringVar(value=next((k for k in chars if "Alien Cowboy" in k), next(iter(chars))))
    fmt_var = tk.StringVar(value=next(iter(FORMATS)))
    mood_var = tk.StringVar(value="Normal")
    cap_var = tk.BooleanVar(value=True)
    face_var = tk.StringVar(value=next(iter(FACES)))
    beat_var = tk.BooleanVar(value=False)
    fast_var = tk.BooleanVar(value=False)
    show_var = tk.StringVar(value="No")
    status = tk.StringVar(value="Pick a voice clip to start.")

    frm = ttk.Frame(root)
    frm.pack(fill="both", expand=True)
    frm.columnconfigure(1, weight=1)

    # 1. clip
    ttk.Label(frm, text="1. Voice clip").grid(row=0, column=0, sticky="w", **pad)
    ttk.Entry(frm, textvariable=media_var).grid(row=0, column=1, sticky="ew", **pad)

    def pick_media():
        f = filedialog.askopenfilename(title="Choose your voice clip", filetypes=AUDIO_TYPES)
        if f:
            media_var.set(f)
            sc = find_script(Path(f))
            script_var.set(str(sc) if sc else "")
            status.set("Ready. Found a script next to the clip." if sc else "Ready.")

    ttk.Button(frm, text="Browse...", command=pick_media).grid(row=0, column=2, **pad)

    # 2. character + preview
    ttk.Label(frm, text="2. Character").grid(row=1, column=0, sticky="w", **pad)
    ttk.Combobox(frm, textvariable=char_var, values=list(chars), state="readonly").grid(row=1, column=1, sticky="ew", **pad)
    preview_lbl = ttk.Label(frm)
    preview_lbl.grid(row=2, column=0, columnspan=3, **pad)
    preview_cache = {}

    def show_preview(*_):
        key = char_var.get()

        def work():
            try:
                from main import resolve_character
                from pipeline.renderer import Rig
                rig_dir = Path(resolve_character(chars[key]))
                rig = Rig(str(rig_dir))
                bgp = rig_dir / "background.png"
                img = Image.open(bgp).convert("RGB") if bgp.exists() else Image.new("RGB", rig.size, (40, 40, 46))
                parts = rig.parts["neutral"]
                for L in ([parts["head_back"]] if parts.get("head_back") else []) + [parts["body"]] + \
                         ([parts["head"]] if parts.get("head") else []) + [parts["eyes_open"]] + \
                         ([parts["brows"]] if parts["brows"] else []) + [rig.mouths["C"]]:
                    img.paste(L.img, (L.x, L.y), L.img)
                if rig.foreground is not None:
                    img.paste(rig.foreground.img, (rig.foreground.x, rig.foreground.y), rig.foreground.img)
                img.thumbnail((440, 260))
                preview_cache[key] = img
                root.after(0, lambda: set_preview(key))
            except Exception as e:
                root.after(0, lambda: status.set(f"Couldn't preview: {e}"))

        if key in preview_cache:
            set_preview(key)
        else:
            status.set("Drawing the character preview (first time takes a few seconds)...")
            threading.Thread(target=work, daemon=True).start()

    def set_preview(key):
        if key != char_var.get():
            return
        photo = ImageTk.PhotoImage(preview_cache[key])
        preview_lbl.configure(image=photo)
        preview_lbl.image = photo
        if status.get().startswith("Drawing"):
            status.set("Ready." if media_var.get() else "Pick a voice clip to start.")

    char_var.trace_add("write", show_preview)

    # 3. options
    ttk.Label(frm, text="3. Shape").grid(row=3, column=0, sticky="w", **pad)
    ttk.Combobox(frm, textvariable=fmt_var, values=list(FORMATS), state="readonly").grid(row=3, column=1, sticky="ew", **pad)
    ttk.Label(frm, text="   Mood").grid(row=4, column=0, sticky="w", **pad)
    ttk.Combobox(frm, textvariable=mood_var, values=list(MOODS), state="readonly").grid(row=4, column=1, sticky="ew", **pad)
    opts = ttk.Frame(frm)
    opts.grid(row=5, column=1, columnspan=2, sticky="w")
    ttk.Checkbutton(opts, text="Captions (when the clip has subtitles or a script)", variable=cap_var).grid(row=0, column=0, columnspan=2, sticky="w", padx=10, pady=2)
    ttk.Checkbutton(opts, text="Music video: nod to the beat", variable=beat_var).grid(row=1, column=0, sticky="w", padx=10, pady=2)
    ttk.Checkbutton(opts, text="Fast mode (smaller video, for slower PCs)", variable=fast_var).grid(row=1, column=1, sticky="w", padx=10, pady=2)
    ttk.Label(opts, text="Before/after video").grid(row=3, column=0, sticky="w", padx=10, pady=2)
    ttk.Combobox(opts, textvariable=show_var, values=["No", "Stacked (TikTok)", "Side by side", "Picture in picture", "Wipe reveal"],
                 state="readonly", width=24).grid(row=3, column=1, sticky="w", padx=10, pady=2)
    ttk.Label(opts, text="Face shape").grid(row=2, column=0, sticky="w", padx=10, pady=2)
    ttk.Combobox(opts, textvariable=face_var, values=list(FACES), state="readonly", width=24).grid(row=2, column=1, sticky="w", padx=10, pady=2)
    ttk.Label(frm, text="   Script").grid(row=6, column=0, sticky="w", **pad)
    ttk.Entry(frm, textvariable=script_var).grid(row=6, column=1, sticky="ew", **pad)

    def pick_script():
        f = filedialog.askopenfilename(title="Optional: the words that are spoken",
                                       filetypes=[("Script", "*.txt *.srt"), ("All files", "*.*")])
        if f:
            script_var.set(f)

    ttk.Button(frm, text="Browse...", command=pick_script).grid(row=6, column=2, **pad)

    # 4. go
    make_btn = ttk.Button(frm, text="Make video")
    make_btn.grid(row=7, column=1, sticky="ew", **pad)
    an_btn = ttk.Button(frm, text="Analyze clip")
    an_btn.grid(row=7, column=2, **pad)
    ttk.Label(frm, textvariable=status).grid(row=8, column=0, columnspan=3, sticky="w", **pad)
    logbox = tk.Text(frm, height=8, state="disabled", font=("Consolas", 9))
    logbox.grid(row=9, column=0, columnspan=3, sticky="nsew", **pad)
    frm.rowconfigure(9, weight=1)
    q: queue.Queue = queue.Queue()

    def pump():
        try:
            while True:
                text = q.get_nowait().replace("\r", "\n")
                logbox.configure(state="normal")
                logbox.insert("end", text)
                logbox.see("end")
                logbox.configure(state="disabled")
        except queue.Empty:
            pass
        root.after(200, pump)

    def on_make():
        media = media_var.get().strip().strip('"')
        if not media or not Path(media).exists():
            messagebox.showinfo("Cartoon Maker", "Pick a voice clip first (step 1).")
            return
        make_btn.state(["disabled"])
        status.set("Working... the first video takes a few extra minutes while it downloads its tools.")
        args = (media, chars[char_var.get()], FORMATS[fmt_var.get()], cap_var.get(),
                MOODS[mood_var.get()], script_var.get() or None, print, FACES[face_var.get()], beat_var.get(), fast_var.get())

        def work():
            old = sys.stdout
            sys.stdout = QueueWriter(q)
            try:
                out = make_video(*args)
                lay = {"Stacked (TikTok)": "stack", "Side by side": "side", "Picture in picture": "pip", "Wipe reveal": "wipe"}.get(show_var.get())
                if lay:
                    sys.path.insert(0, str(HERE / "tools"))
                    from showcase import build as showcase
                    out = showcase(media, str(out), str(out.with_name(out.stem + f"_{lay}.mp4")), lay)
                    out = Path(out)
                root.after(0, lambda: status.set(f"Done! Saved as {out.name} next to your clip."))
                open_file(out)
            except Exception:
                q.put("\n" + traceback.format_exc())
                root.after(0, lambda: status.set("Something went wrong. Copy the text below and send it to Claude."))
            finally:
                sys.stdout = old
                root.after(0, lambda: make_btn.state(["!disabled"]))

        threading.Thread(target=work, daemon=True).start()

    make_btn.configure(command=on_make)

    def on_analyze():
        media = media_var.get().strip().strip('"')
        if not media or not Path(media).exists():
            messagebox.showinfo("Cartoon Maker", "Pick a clip first (step 1).")
            return
        an_btn.state(["disabled"])
        status.set("Analyzing the clip (cuts, faces, who talks, beat)...")

        def work():
            old = sys.stdout
            sys.stdout = QueueWriter(q)
            try:
                out, a = analyze(media)
                ppl = ", ".join(f"{p['name']} talks {p['talk_seconds']}s" for p in a["people"])
                msg = f"{len(a['shots'])} shots; {ppl}" + ("; music: tick 'Music video'" if a["music"] else "")
                root.after(0, lambda: status.set(msg))
                if a["music"]:
                    root.after(0, lambda: beat_var.set(True))
                if (out / "people.png").exists():
                    open_file(out / "people.png")
                q.put(f"\nDraft scene saved in {out}. Send that folder to Claude to turn it into a multi-person video.\n")
            except Exception:
                q.put("\n" + traceback.format_exc())
                root.after(0, lambda: status.set("Analyze needs the extras: double-click 'Install Extras.bat' first."))
            finally:
                sys.stdout = old
                root.after(0, lambda: an_btn.state(["!disabled"]))

        threading.Thread(target=work, daemon=True).start()

    an_btn.configure(command=on_analyze)
    pump()
    show_preview()
    root.mainloop()


if __name__ == "__main__":
    if len(sys.argv) > 1:  # a file was dragged onto the launcher: use the drag-and-drop flow
        import easy
        sys.exit(easy.main())
    try:
        run_app()
    except ImportError:
        print("The window needs tkinter, which this Python doesn't have.")
        print("Drag your clip onto 'Make Video.bat' instead.")
        input("Press Enter to close.")
