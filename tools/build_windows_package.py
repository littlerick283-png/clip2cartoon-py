"""Build the ready-to-run Windows zip: the app, its own Python, every package and the lip-sync tool.

    python tools/build_windows_package.py                 # -> dist/CartoonStudio-Windows.zip
    python tools/build_windows_package.py --cache DIR     # reuse downloads kept in DIR

Nothing needs installing on the PC: unzip, double-click "Cartoon Studio.bat".
"""
import argparse
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY_VER = "3.12.8"
PY_URL = f"https://www.python.org/ftp/python/{PY_VER}/python-{PY_VER}-embed-amd64.zip"
RHUBARB_URL = ("https://github.com/DanielSWolf/rhubarb-lip-sync/releases/download/v1.14.0/"
               "Rhubarb-Lip-Sync-1.14.0-Windows.zip")
PACKAGES = ["numpy", "Pillow", "imageio-ffmpeg", "faster-whisper", "colorama", "msvc-runtime"]
APP = ["main.py", "scene.py", "studio.py", "character.json", "README.md", "LICENSE",
       "pipeline", "tools", "characters", "ui", "scenes"]
SKIP = {"__pycache__", ".lock"}


def fetch(url: str, dst: Path) -> Path:
    if not dst.exists():
        print("downloading", url)
        urllib.request.urlretrieve(url, dst)
    return dst


def copy_app(dst: Path) -> None:
    for name in APP:
        src = ROOT / name
        if src.is_dir():
            shutil.copytree(src, dst / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.lock"))
        elif src.exists():
            shutil.copy2(src, dst / name)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default=str(ROOT / "dist" / "cache"))
    ap.add_argument("--out", default=str(ROOT / "dist"))
    a = ap.parse_args()
    cache, out = Path(a.cache), Path(a.out)
    wheels = cache / "wheels"
    wheels.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, "-m", "pip", "download", "--quiet", "--dest", str(wheels), "--only-binary=:all:",
                    "--platform", "win_amd64", "--python-version", "3.12", "--implementation", "cp", *PACKAGES],
                   check=True)
    py_zip = fetch(PY_URL, cache / f"python-{PY_VER}-embed-amd64.zip")
    rh_zip = fetch(RHUBARB_URL, cache / "rhubarb-windows.zip")

    pkg = out / "CartoonStudio"
    if pkg.exists():
        shutil.rmtree(pkg)
    pkg.mkdir(parents=True)
    copy_app(pkg)

    # Python, with the app folder and site-packages on its path
    py = pkg / "runtime" / "python"
    with zipfile.ZipFile(py_zip) as z:
        z.extractall(py)
    (py / "python312._pth").write_text("python312.zip\n.\nLib\\site-packages\n..\\..\nimport site\n", encoding="utf-8")
    site = py / "Lib" / "site-packages"
    site.mkdir(parents=True)
    for whl in sorted(wheels.glob("*.whl")):
        with zipfile.ZipFile(whl) as z:
            for info in z.infolist():
                parts = Path(info.filename).parts
                if len(parts) > 2 and parts[0].endswith(".data") and parts[1] == "data":
                    if "Scripts" in parts:
                        continue
                    target = py.joinpath(*parts[2:])          # DLLs such as msvcp140.dll go next to python.exe
                elif parts[0].endswith(".data"):
                    continue
                else:
                    target = site / info.filename
                if info.is_dir():
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as s, open(target, "wb") as d:
                    shutil.copyfileobj(s, d)

    # Rhubarb: just the program and its speech models
    with zipfile.ZipFile(rh_zip) as z:
        for info in z.infolist():
            rel = Path(info.filename)
            if info.is_dir() or len(rel.parts) < 2 or rel.parts[1] in ("tests", "extras"):
                continue
            target = pkg / "bin" / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as s, open(target, "wb") as d:
                shutil.copyfileobj(s, d)

    for name in ("Cartoon Studio.bat", "READ ME FIRST.txt"):
        shutil.copy2(ROOT / "packaging" / name, pkg / name)

    zpath = out / "CartoonStudio-Windows.zip"
    zpath.unlink(missing_ok=True)
    print("zipping", zpath)
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in sorted(pkg.rglob("*")):
            if f.is_file() and not any(p in SKIP for p in f.parts):
                z.write(f, Path("CartoonStudio") / f.relative_to(pkg))
    print(f"done: {zpath} ({zpath.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
