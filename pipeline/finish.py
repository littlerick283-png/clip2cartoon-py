"""Phase 2 finishing pass.

    vignette  corners about 10% darker, a soft oval
    grain     fine luma film grain that changes every frame: invisible in motion, visible paused
    (both run inside the FFmpeg encoder, in its own process, so drawing doesn't slow down)

Bloom on bright set lights is baked into the layered set (bloom.png) and drawn by the
backdrop; caption polish lives in captions.py (CaptionStyle.polish).
"""
import numpy as np
from PIL import Image


def vignette_mask(size: tuple[int, int], strength: float = 0.10) -> Image.Image:
    """Multiply mask: 255 in the middle, falling to (1 - strength) in the corners, soft oval."""
    W, H = size
    y, x = np.ogrid[0:H, 0:W]
    nx, ny = (x - W / 2) / (W / 2), (y - H / 2) / (H / 2)
    r = np.sqrt((nx * nx + ny * ny) * 0.9)
    t = np.clip((r - 0.55) / 0.75, 0, 1)
    t = t * t * (3 - 2 * t)
    m = (255 * (1 - strength * t)).astype(np.uint8)
    return Image.fromarray(np.dstack([m, m, m]), "RGB")


def encoder_finish(size: tuple[int, int], workdir: str, input_index: int, grain: int = 5,
                   strength: float = 0.10) -> tuple[list[str], list[str]]:
    """FFmpeg arguments that apply the vignette and grain inside the encoder (its own process,
    in parallel with drawing, so it costs the Python side nothing).
    Returns (extra input args, filter/map args for video). The raw video must be input 0."""
    from pathlib import Path
    mask = str(Path(workdir) / "vignette.png")
    vignette_mask(size, strength).save(mask)
    graph = (f"[0:v]format=gbrp[f];[{input_index}:v]format=gbrp[m];"
             f"[f][m]blend=all_mode=multiply:shortest=1,format=yuv420p"
             + (f",noise=c0s={grain}:c0f=t" if grain > 0 else "") + "[v]")
    return ["-loop", "1", "-i", mask], ["-filter_complex", graph, "-map", "[v]"]


def bloom_layer(flat: Image.Image, radius: float, threshold: int = 236, strength: float = 0.5) -> Image.Image | None:
    """Soft glow around the brightest pixels of a set (lamps, windows, neon), as an RGBA layer."""
    from PIL import ImageFilter
    rgb = np.asarray(flat.convert("RGB")).astype(np.float32)
    mask = np.clip((rgb.max(axis=2) - threshold) / (255 - threshold), 0, 1)
    if mask.max() <= 0:
        return None
    blur = ImageFilter.GaussianBlur(radius)
    a = np.asarray(Image.fromarray((mask * 255).astype(np.uint8)).filter(blur)).astype(np.float32) / 255
    pm = [np.asarray(Image.fromarray((rgb[..., c] * mask).astype(np.uint8)).filter(blur)).astype(np.float32) for c in range(3)]
    col = np.dstack([p / np.maximum(a, 1e-3) for p in pm])          # un-premultiply: the light's own colour
    alpha = np.clip(a * strength * 2.0, 0, 1) * 255
    return Image.fromarray(np.dstack([np.clip(col, 0, 255), alpha]).astype(np.uint8), "RGBA")
