"""Colour grading: one look laid over the finished frame (set and character together).

Each preset is a per-channel tone curve (shadow tint, highlight tint, contrast,
gamma) baked into a 768-entry lookup table, plus a saturation change. Applying it
is one Image.point() call a frame (about 2 ms at 1080x1920). The saturation change is
baked into the set and character layers once at load instead (compositing is
linear, so the result matches grading the frame). Captions are drawn after the
grade, so they stay clean.

    none   no change
    warm   golden afternoon: happy, nostalgic, cosy
    cool   blue-grey daylight: news, serious talk, debates
    muted  low saturation, soft contrast: tragedy, bad news
    night  deep blue shadows, warm highlights from practical lights
    neon   magenta shadows, punchy colour: bars and clubs
    auto   picked from the story's moods, else the set's own suggestion
"""
from PIL import Image, ImageEnhance

#            gain (highlight tint)   lift (shadow tint)      contrast gamma  saturation
PRESETS = {
    "warm":  ((1.03, 1.00, 0.945),  (0.020, 0.010, 0.000),  1.03,    1.00,  1.04),
    "cool":  ((0.95, 0.99, 1.05),   (0.000, 0.012, 0.035),  1.04,    1.00,  0.94),
    "muted": ((0.96, 0.96, 0.97),   (0.045, 0.045, 0.055),  0.90,    1.04,  0.70),
    "night": ((1.00, 0.95, 0.88),   (0.000, 0.018, 0.070),  1.05,    1.06,  0.92),
    "neon":  ((0.96, 0.98, 1.06),   (0.060, 0.000, 0.075),  1.07,    1.02,  1.18),
}
CHOICES = ["none", "auto"] + sorted(PRESETS)


def _lut(preset):
    gain, lift, contrast, gamma, _ = preset
    out = []
    for ch in range(3):
        for v in range(256):
            y = (v / 255) ** gamma
            y = (y - 0.5) * contrast + 0.5
            y = y * gain[ch] + lift[ch] * (1 - y)
            out.append(int(max(0, min(255, round(y * 255)))))
    return out


class Grade:
    def __init__(self, name: str):
        self.name = name
        p = PRESETS[name]
        self.lut = _lut(p)
        self.sat = p[4]

    def __call__(self, frame: Image.Image) -> Image.Image:
        """Per-frame part: the tone curve. Saturation must already be baked in (see saturate)."""
        return frame.point(self.lut)


def saturate(img: Image.Image, sat: float) -> Image.Image:
    """Saturation change on an RGB or RGBA image (alpha kept)."""
    if abs(sat - 1) < 1e-3:
        return img
    if img.mode == "RGBA":
        out = ImageEnhance.Color(img.convert("RGB")).enhance(sat).convert("RGBA")
        out.putalpha(img.getchannel("A"))
        return out
    return ImageEnhance.Color(img.convert("RGB")).enhance(sat)


def pick(choice: str | None, moods: list[str] | None = None, set_grade: str | None = None) -> "Grade | None":
    """Resolve a --grade choice to a Grade (or None for no grading)."""
    name = choice or "none"
    if name == "auto":
        name = mood_grade(moods) or set_grade or "none"
    if name in (None, "none") or name not in PRESETS:
        return None
    return Grade(name)


def mood_grade(moods: list[str] | None) -> str | None:
    """Mostly sad or scared leans muted; mostly happy or laughing leans warm; otherwise no opinion."""
    if not moods:
        return None
    n = len(moods)
    sad = sum(m in ("sad", "scared") for m in moods) / n
    happy = sum(m in ("happy", "laugh") for m in moods) / n
    if sad >= 0.3 and sad >= happy:
        return "muted"
    if happy >= 0.35:
        return "warm"
    return None
