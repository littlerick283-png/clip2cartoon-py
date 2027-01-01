"""Make the picture cards for the Cartoon Studio window (ui/thumbs).

    python tools/make_thumbs.py            # characters + rooms, skips ones already made
    python tools/make_thumbs.py --force
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from PIL import Image  # noqa: E402

from studio_catalog import HIDDEN, ROOMS  # noqa: E402

OUT = ROOT / "ui" / "thumbs"


def character_thumb(name: str, force: bool) -> None:
    dst = OUT / f"{name}.jpg"
    if dst.exists() and not force:
        return
    from main import resolve_character
    from pipeline.renderer import Rig
    from preview_rig import frame
    rig_dir = resolve_character(name)
    rig = Rig(str(rig_dir))
    W, H = rig.size
    bgp = Path(rig_dir) / "background.png"
    bg = Image.open(bgp).convert("RGB") if bgp.exists() else Image.new("RGB", (W, H), (30, 30, 35))
    im = frame(rig, bg, "neutral", False, "X")
    side = min(W, H)
    l = (W - side) // 2
    im.crop((l, 0, l + side, side)).resize((320, 320), Image.LANCZOS).save(dst, quality=86)
    print("  character", name)


def room_thumb(kind: str, force: bool) -> None:
    dst = OUT / "rooms" / f"{kind}.jpg"
    if dst.exists() and not force:
        return
    from tools.build_character import DEFAULTS, background
    im = background({**DEFAULTS, "background": kind}, 960, 540)
    im.resize((384, 216), Image.LANCZOS).save(dst, quality=86)
    print("  room", kind)


def main() -> None:
    force = "--force" in sys.argv
    (OUT / "rooms").mkdir(parents=True, exist_ok=True)
    for kind in ROOMS:
        room_thumb(kind, force)
    shard = next((a.split("=")[1] for a in sys.argv if a.startswith("--shard=")), "0/1")
    i, n = (int(v) for v in shard.split("/"))
    for j, p in enumerate(sorted((ROOT / "characters").glob("*.json"))):
        if j % n == i and p.stem not in HIDDEN and p.stem != "README":
            try:
                character_thumb(p.stem, force)
            except Exception as e:  # a broken spec shouldn't stop the rest
                print("  skipped", p.stem, e)


if __name__ == "__main__":
    main()
