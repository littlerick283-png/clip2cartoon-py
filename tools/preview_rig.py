"""Contact sheet of a rig: every mood, a blink and a few mouths. Used to eyeball a character.

    python tools/preview_rig.py RIG_DIR [more rigs...] -o preview.png
"""
import argparse
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pipeline.captions import load_font  # noqa: E402
from pipeline.renderer import Rig  # noqa: E402

CELLS = [("neutral", False, "X"), ("happy", False, "C"), ("angry", False, "B"),
         ("surprised", False, "D"), ("sad", False, "E"), ("neutral", True, "A"), ("neutral", False, "F")]


def frame(rig: Rig, bg: Image.Image, mood: str, blink: bool, mouth: str) -> Image.Image:
    f = bg.copy()
    parts = rig.parts.get(mood, rig.parts["neutral"])
    layers = ([parts["head_back"]] if parts.get("head_back") else []) + [parts["body"]] + \
             ([rig.chain] if rig.chain is not None else []) + \
             ([parts["head"]] if parts.get("head") else []) + [parts["eyes_blink" if blink else "eyes_open"]]
    if parts["brows"] is not None:
        layers.append(parts["brows"])
    layers.append(rig.mouths[mouth])
    for L in layers:
        f.paste(L.img, (L.x, L.y), L.img)
    return f


def sheet(rigs: list[str], out: str, cell_w: int = 400):
    rows = []
    for r in rigs:
        rig = Rig(r)
        W, H = rig.size
        bgp = Path(r) / "background.png"
        bg = Image.open(bgp).convert("RGB") if bgp.exists() else Image.new("RGB", (W, H), (30, 30, 35))
        cell_h = round(cell_w * H / W)
        row = Image.new("RGB", (cell_w * len(CELLS), cell_h + 34), (20, 20, 24))
        d = ImageDraw.Draw(row)
        font = load_font(20)
        for i, (mood, blink, mouth) in enumerate(CELLS):
            row.paste(frame(rig, bg, mood, blink, mouth).resize((cell_w, cell_h), Image.LANCZOS), (i * cell_w, 34))
            label = f"{Path(r).name}: {mood}{' blink' if blink else ''} [{mouth}]" if i == 0 else f"{mood}{' blink' if blink else ''} [{mouth}]"
            d.text((i * cell_w + 8, 6), label, fill=(230, 230, 230), font=font)
        rows.append(row)
    out_img = Image.new("RGB", (max(r.width for r in rows), sum(r.height for r in rows)))
    y = 0
    for r in rows:
        out_img.paste(r, (0, y))
        y += r.height
    out_img.save(out)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("rigs", nargs="+")
    ap.add_argument("-o", "--out", default="preview.png")
    a = ap.parse_args()
    print(sheet(a.rigs, a.out))
