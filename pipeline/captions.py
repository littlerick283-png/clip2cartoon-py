"""Transcript handling: subtitles/script parsing, word timing, mood tags, caption drawing.

Word timing without a speech recognizer: Rhubarb tells us which frames have
speech (mouth shape != X). Inside each subtitle segment (or the whole clip, for
a plain script) words are spread across those voiced frames in proportion to
their length. Accurate to a syllable or two, which is plenty for captions.
"""
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from pipeline.deps import ffmpeg_exe

MOODS = ("neutral", "happy", "angry", "surprised", "sad", "smug", "scared", "confused", "disgusted", "sleepy", "laugh")
TAG_RE = re.compile(r"\[(\w+)\]")


@dataclass
class Word:
    text: str
    start: float = 0.0
    end: float = 0.0


@dataclass
class Transcript:
    segments: list[tuple[float | None, float | None, str]]  # (start, end, text); None = untimed
    words: list[Word] = field(default_factory=list)
    mood_marks: list[tuple[int, str]] = field(default_factory=list)  # (word index, mood)

    def plain_text(self) -> str:
        """Text without [mood] tags, for Rhubarb's dialog hint."""
        joined = " ".join(TAG_RE.sub(" ", t) for _, _, t in self.segments)
        return re.sub(r"\s+", " ", joined).strip()


# ---------------------------------------------------------------- loading

def _ts(s: str) -> float:
    h, m, rest = s.strip().replace(",", ".").split(":")
    return int(h) * 3600 + int(m) * 60 + float(rest)


def parse_srt(text: str) -> list[tuple[float, float, str]]:
    segs = []
    for block in re.split(r"\n\s*\n", text.strip().replace("\r", "")):
        lines = [l for l in block.splitlines() if l.strip()]
        for i, line in enumerate(lines):
            if "-->" in line:
                a, b = line.split("-->")
                body = " ".join(lines[i + 1:])
                body = re.sub(r"<[^>]+>|\{[^}]+\}", "", body).strip()  # strip formatting tags
                if body:
                    segs.append((_ts(a), _ts(b.split()[0]), body))
                break
    return segs


def embedded_subtitles(media_path: str) -> list[tuple[float, float, str]] | None:
    """Pull the first subtitle track out of a video file, if it has one."""
    r = subprocess.run([ffmpeg_exe(), "-loglevel", "error", "-i", media_path,
                        "-map", "0:s:0", "-f", "srt", "-"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0 or "-->" not in r.stdout:
        return None
    return parse_srt(r.stdout) or None


def load_transcript(path: str | None = None, text: str | None = None,
                    media_path: str | None = None) -> Transcript | None:
    """Priority: explicit file/text (.srt keeps its timing), else subtitles inside the media."""
    if path:
        raw = Path(path).read_text(encoding="utf-8-sig")
        if path.lower().endswith((".srt", ".vtt")) or "-->" in raw:
            return Transcript(parse_srt(raw.replace("WEBVTT", "")))
        return Transcript([(None, None, raw)])
    if text:
        return Transcript([(None, None, text)])
    if media_path:
        subs = embedded_subtitles(media_path)
        if subs:
            return Transcript(subs)
        return auto_transcribe(media_path)
    return None


def auto_transcribe(media_path: str, model: str = "base") -> Transcript | None:
    """Speech-to-text for captions when there's no script or subtitles (needs faster-whisper)."""
    try:
        import numpy as np
        from faster_whisper import WhisperModel
    except ImportError:
        return None
    print("   transcribing speech for captions...")
    # decode with ffmpeg ourselves: faster-whisper's own decoder breaks on some files
    raw = subprocess.run([ffmpeg_exe(), "-loglevel", "error", "-i", str(media_path), "-f", "s16le",
                          "-ac", "1", "-ar", "16000", "-"], capture_output=True).stdout
    if not raw:
        return None
    audio = np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0
    segs, _ = WhisperModel(model, device="cpu", compute_type="int8").transcribe(audio, word_timestamps=True)
    words = [(w.start, w.end, w.word.strip()) for seg in segs for w in (seg.words or []) if w.word.strip()]
    return Transcript(words) if words else None


# ---------------------------------------------------------------- timing

def time_words(tr: Transcript, mouth_timeline: list[str], fps: int) -> None:
    """Fill tr.words (with times) and tr.mood_marks from the transcript."""
    n = len(mouth_timeline)
    duration = n / fps
    voiced = [m != "X" for m in mouth_timeline]

    for seg_start, seg_end, text in tr.segments:
        s = 0.0 if seg_start is None else seg_start
        e = duration if seg_end is None else min(seg_end, duration)
        tokens = text.split()
        words = []
        for tok in tokens:
            # tags may be glued to words: "[angry]Hello" or standalone "[angry]"
            for tag in TAG_RE.findall(tok):
                if tag.lower() in MOODS:
                    tr.mood_marks.append((len(tr.words) + len(words), tag.lower()))
            clean = TAG_RE.sub("", tok).strip()
            if clean:
                words.append(Word(clean))
        if not words:
            continue

        f0, f1 = int(s * fps), max(int(s * fps) + 1, min(n, round(e * fps)))
        frames = [f for f in range(f0, f1) if voiced[f]] or list(range(f0, f1))
        weights = [len(w.text) + 1 for w in words]
        total = sum(weights)
        acc = 0
        for w, wt in zip(words, weights):
            a = frames[min(len(frames) - 1, int(acc / total * len(frames)))]
            acc += wt
            b = frames[min(len(frames) - 1, max(0, int(acc / total * len(frames)) - 1))] + 1
            w.start, w.end = a / fps, max(b, a + 1) / fps
        tr.words.extend(words)


# ---------------------------------------------------------------- moods

def mood_timeline(tr: Transcript | None, volumes: list[float], fps: int,
                  auto: bool = True, available: set[str] | None = None,
                  min_hold: float = 0.4, base: str = "neutral") -> list[str]:
    """Per-frame mood. [mood] tags win; otherwise auto rules (if enabled):
    lines ending in '!' -> surprised, very loud bursts -> surprised."""
    n = len(volumes)
    base = base if base in MOODS else "neutral"
    moods = [base] * n
    tagged = bool(tr and tr.mood_marks)

    if tagged:
        marks = sorted(tr.mood_marks)
        for k, (wi, mood) in enumerate(marks):
            if wi >= len(tr.words):
                continue
            start = int(tr.words[wi].start * fps)
            end = n
            if k + 1 < len(marks) and marks[k + 1][0] < len(tr.words):
                end = int(tr.words[marks[k + 1][0]].start * fps)
            for f in range(start, min(end, n)):
                moods[f] = base if mood == "neutral" else mood
    elif auto and base not in ("laugh", "angry", "scared"):  # loud = part of these moods, not surprise
        if tr and tr.words:
            # sentence-level: words of a sentence that ends with "!"
            sent = []
            for w in tr.words:
                sent.append(w)
                if w.text.endswith(("!", ".", "?")):
                    if w.text.endswith("!"):
                        for f in range(int(sent[0].start * fps), min(n, int(sent[-1].end * fps) + fps // 3)):
                            moods[f] = "surprised"
                    sent = []
        hold = 0
        for f, v in enumerate(volumes):  # loud bursts
            if v > 0.92:
                hold = int(0.6 * fps)
            if hold > 0:
                moods[f] = "surprised"
                hold -= 1

    if available is not None:
        moods = [m if m in available else ("neutral" if base not in available else base) for m in moods]

    # remove flicker: any run shorter than min_hold takes the previous mood
    min_len = max(1, int(min_hold * fps))
    i = 0
    while i < n:
        j = i
        while j < n and moods[j] == moods[i]:
            j += 1
        if j - i < min_len and i > 0:
            for f in range(i, j):
                moods[f] = moods[i - 1]
        i = j
    return moods


# ---------------------------------------------------------------- caption drawing

FONT_CANDIDATES = [
    "C:/Windows/Fonts/ariblk.ttf", "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/segoeuib.ttf",
    "/System/Library/Fonts/Supplemental/Arial Black.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "/usr/share/fonts/opentype/inter/InterDisplay-Black.otf", "/usr/share/fonts/opentype/inter/InterDisplay-Bold.otf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
]


def load_font(size: int, font_path: str | None = None):
    for p in ([font_path] if font_path else []) + FONT_CANDIDATES:
        if p and Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                pass
    return ImageFont.load_default(size)


@dataclass
class CaptionStyle:
    max_words: int = 4
    max_chars: int = 22
    position: str = "bottom"       # bottom | middle | top
    uppercase: bool = True
    color: tuple = (255, 255, 255)
    highlight: tuple = (255, 216, 77)
    stroke: tuple = (0, 0, 0)
    font_path: str | None = None
    polish: bool = False            # phase 2: soft shadow under the words, small pop on each new word


def build_pages(words: list[Word], style: CaptionStyle) -> list[list[int]]:
    """Group word indices into short caption 'pages', breaking at punctuation and pauses."""
    pages, cur, chars = [], [], 0
    for i, w in enumerate(words):
        gap = (w.start - words[i - 1].end) if i else 0
        full = len(cur) >= style.max_words or chars + len(w.text) > style.max_chars
        # Let a sentence-ending word squeeze onto a full line rather than strand it alone
        squeeze = (w.text.endswith((".", "!", "?")) and len(cur) <= style.max_words
                   and chars + len(w.text) <= style.max_chars + 8)
        if cur and (gap > 0.6 or (full and not squeeze)):
            pages.append(cur)
            cur, chars = [], 0
        cur.append(i)
        chars += len(w.text) + 1
        next_ends = i + 1 < len(words) and words[i + 1].text.endswith((".", "!", "?"))
        if w.text.endswith((".", "!", "?")) or (w.text.endswith(",") and len(cur) >= 2 and not next_ends):
            pages.append(cur)
            cur, chars = [], 0
    if cur:
        pages.append(cur)
    return pages


class CaptionRenderer:
    def __init__(self, words: list[Word], size: tuple[int, int], fps: int, style: CaptionStyle | None = None):
        self.words, self.fps = words, fps
        self.style = style or CaptionStyle()
        self.W, self.H = size
        self.pages = build_pages(words, self.style)
        self.font_size = int(min(self.H * 0.065, self.W * 0.07))
        self.font = load_font(self.font_size, self.style.font_path)
        self.stroke = max(2, self.font_size // 9)
        self.cache: dict[tuple[int, int], tuple[Image.Image, tuple[int, int]]] = {}
        # frame -> (page, active word) lookup
        n = round(max((w.end for w in words), default=0) * fps) + fps
        self.lookup: list[tuple[int, int] | None] = [None] * n
        for p, idxs in enumerate(self.pages):
            first, last = words[idxs[0]], words[idxs[-1]]
            nxt = words[self.pages[p + 1][0]].start if p + 1 < len(self.pages) else last.end + 1.0
            end = min(nxt, last.end + 1.0)  # linger a moment, but clear during long pauses
            for f in range(int(first.start * fps), min(n, int(end * fps))):
                t = f / fps
                active = idxs[0]
                for wi in idxs:
                    if words[wi].start <= t:
                        active = wi
                self.lookup[f] = (p, active)

    def _txt(self, w: Word) -> str:
        return w.text.upper() if self.style.uppercase else w.text

    POP = (1.08, 1.05, 1.02)   # active word scale on its first frames, then 1.0

    def _render(self, page: int, active: int, step: int = 99):
        idxs = self.pages[page]
        font, sp = self.font, self.font_size * (0.36 if self.style.polish else 0.28)
        widths = [font.getlength(self._txt(self.words[i])) for i in idxs]
        total = sum(widths) + sp * (len(idxs) - 1)
        # wrap to two lines if too wide
        lines = [list(range(len(idxs)))]
        if total > self.W * 0.9 and len(idxs) > 1:
            half = len(idxs) // 2
            lines = [list(range(half)), list(range(half, len(idxs)))]
        line_h = int(self.font_size * 1.2)
        pad = self.stroke * 2
        img_w = int(min(self.W, max(sum(widths[k] for k in ln) + sp * (len(ln) - 1) for ln in lines) + pad * 2))
        img = Image.new("RGBA", (img_w, line_h * len(lines) + pad * 2), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        pop = None
        for li, ln in enumerate(lines):
            lw = sum(widths[k] for k in ln) + sp * (len(ln) - 1)
            x = (img_w - lw) / 2
            for k in ln:
                wi = idxs[k]
                col = self.style.highlight if wi == active else self.style.color
                if self.style.polish and wi == active and step < len(self.POP):
                    bb = font.getbbox(self._txt(self.words[wi]), stroke_width=self.stroke)
                    pop = (x + (bb[0] + bb[2]) / 2, pad + li * line_h + (bb[1] + bb[3]) / 2, wi, col)
                else:
                    d.text((x, pad + li * line_h), self._txt(self.words[wi]), font=font, fill=col,
                           stroke_width=self.stroke, stroke_fill=self.style.stroke)
                x += widths[k] + sp
        if self.style.polish:
            img = self._polish(img, pop, step)
        yfrac = {"bottom": 0.80, "middle": 0.55, "top": 0.12}.get(self.style.position, 0.80)
        pos = ((self.W - img.width) // 2, int(self.H * yfrac - img.height / 2))
        return img, pos

    def _polish(self, img, pop, step):
        """Pad the caption, draw the popping word bigger, and lay a soft shadow under it all."""
        from PIL import ImageFilter
        m = self.stroke * 4
        big = Image.new("RGBA", (img.width + 2 * m, img.height + 2 * m), (0, 0, 0, 0))
        big.paste(img, (m, m))
        if pop is not None:
            cx, cy, wi, col = pop
            f2 = load_font(int(self.font_size * self.POP[step]), self.style.font_path)
            txt = self._txt(self.words[wi])
            bb = f2.getbbox(txt, stroke_width=self.stroke)   # centre the bigger word on the same spot
            ImageDraw.Draw(big).text((cx + m - (bb[0] + bb[2]) / 2, cy + m - (bb[1] + bb[3]) / 2), txt, font=f2,
                                     fill=col, stroke_width=self.stroke, stroke_fill=self.style.stroke)
        a = big.getchannel("A").filter(ImageFilter.GaussianBlur(self.stroke * 1.4)).point(lambda v: v * 115 // 255)
        sh = Image.new("RGBA", big.size, (0, 0, 0, 0))
        sh.putalpha(a)
        out = Image.new("RGBA", big.size, (0, 0, 0, 0))
        out.paste(sh, (0, self.stroke))
        out.alpha_composite(big)
        return out

    def draw(self, frame: Image.Image, f: int) -> None:
        if f >= len(self.lookup) or self.lookup[f] is None:
            return
        key = self.lookup[f]
        if self.style.polish:
            step = f - int(self.words[key[1]].start * self.fps)
            key = key + (min(step, 99) if step < len(self.POP) else 99,)
        if key not in self.cache:
            self.cache[key] = self._render(*key)
        img, pos = self.cache[key]
        frame.paste(img, pos, img)
