"""Locate (or fetch) FFmpeg and Rhubarb so users don't have to install them by hand."""
import os
import platform
import shutil
import urllib.request
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BIN = PROJECT_ROOT / "bin"
RHUBARB_VERSION = "1.14.0"


def ffmpeg_exe() -> str:
    """FFmpeg bundled with the imageio-ffmpeg pip package, else one on PATH."""
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        found = shutil.which("ffmpeg")
        if found:
            return found
        raise RuntimeError("FFmpeg not found. Run: python -m pip install imageio-ffmpeg")


def _find_rhubarb() -> str | None:
    env = os.environ.get("RHUBARB_PATH")
    if env and Path(env).is_file():
        return env
    name = "rhubarb.exe" if os.name == "nt" else "rhubarb"
    for candidate in BIN.glob(f"*/{name}"):
        if candidate.is_file():
            return str(candidate)
    return shutil.which("rhubarb")


def rhubarb_exe(auto_download: bool = True) -> str | None:
    """Find Rhubarb; on first use, download the right build into ./bin."""
    found = _find_rhubarb()
    if found or not auto_download:
        return found
    system = {"Windows": "Windows", "Darwin": "macOS", "Linux": "Linux"}.get(platform.system())
    if system is None:
        return None
    url = (f"https://github.com/DanielSWolf/rhubarb-lip-sync/releases/download/"
           f"v{RHUBARB_VERSION}/Rhubarb-Lip-Sync-{RHUBARB_VERSION}-{system}.zip")
    BIN.mkdir(exist_ok=True)
    zip_path = BIN / "rhubarb.zip"
    try:
        print("   First run: downloading Rhubarb Lip Sync (one time, ~50 MB)...")
        urllib.request.urlretrieve(url, zip_path)
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(BIN)
    except Exception as e:
        print(f"   Could not download Rhubarb ({e}). Using simpler volume-based lip sync.")
        return None
    finally:
        zip_path.unlink(missing_ok=True)
    found = _find_rhubarb()
    if found and os.name != "nt":
        os.chmod(found, 0o755)
    return found
