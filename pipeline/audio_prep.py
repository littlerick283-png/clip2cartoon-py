"""Audio normalization (FFmpeg) and per-frame volume curve (NumPy)."""
import math
import subprocess
import wave

import numpy as np

from pipeline.deps import ffmpeg_exe


def normalize_audio(input_path: str, output_wav: str) -> str:
    """Convert any audio file to 16kHz mono 16-bit WAV for Rhubarb."""
    cmd = [
        ffmpeg_exe(), "-y", "-loglevel", "error", "-i", input_path,
        "-ac", "1", "-ar", "16000", "-sample_fmt", "s16",
        output_wav,
    ]
    subprocess.run(cmd, check=True)
    return output_wav


CLEAN_FILTERS = {
    # old TV / phone / room recordings: cut rumble and hiss, remove clicks, reduce steady
    # background noise, then even out quiet and loud speakers and set a standard loudness
    "clean": "highpass=f=80,lowpass=f=12000,adeclick,afftdn=nr=12:nf=-35:tn=1,"
             "dynaudnorm=f=250:g=15:p=0.9,loudnorm=I=-16:TP=-1.5:LRA=11",
    # old tape / film / vinyl: strong click and pop removal in two passes, repair clipped
    # peaks, cut the hiss above speech, heavier noise reduction, then even out and set loudness
    "restore": "highpass=f=90,adeclick=w=40:o=75:t=2:b=2,adeclick=w=80:o=75:t=3:b=4,adeclip=t=8,"
               "lowpass=f=9000,afftdn=nr=18:nf=-32:tn=1,dynaudnorm=f=250:g=15:p=0.9,"
               "loudnorm=I=-16:TP=-1.5:LRA=11",
    # music or already-good audio: only rumble cut and standard loudness
    "light": "highpass=f=60,loudnorm=I=-16:TP=-1.5:LRA=11",
}


def clean_audio(input_path: str, output_wav: str, level: str = "clean") -> str:
    """Cleaned copy of the clip's audio, used for both the lip sync and the finished video.
    level: clean | light | off. Falls back to the original audio if FFmpeg can't apply it."""
    if level not in CLEAN_FILTERS:
        return input_path
    cmd = [ffmpeg_exe(), "-y", "-loglevel", "error", "-i", input_path, "-vn",
           "-af", CLEAN_FILTERS[level], "-ar", "48000", "-ac", "2", output_wav]
    try:
        subprocess.run(cmd, check=True)
        return output_wav
    except Exception as e:  # never block a render on the cleanup
        print(f"   (audio cleanup skipped: {e})")
        return input_path


def get_frame_volumes(
    wav_path: str,
    fps: int = 30,
    attack: float = 0.6,
    release: float = 0.15,
) -> tuple[list[float], float]:
    """Return a smoothed, normalized volume (0.0-1.0) per video frame and the duration.

    Raw per-frame RMS is jittery, so it is passed through an attack/release
    envelope follower: it rises fast when speech starts and falls off gently.
    """
    with wave.open(wav_path, "rb") as wf:
        sample_rate = wf.getframerate()
        n_samples = wf.getnframes()
        audio = np.frombuffer(wf.readframes(n_samples), dtype=np.int16).astype(np.float32)

    duration = n_samples / sample_rate
    # ceil, so the last partial frame of audio still gets a video frame
    total_frames = max(1, math.ceil(duration * fps))
    spf = sample_rate / fps  # float: avoids drift at fps that don't divide the rate

    rms = np.zeros(total_frames, dtype=np.float32)
    for i in range(total_frames):
        chunk = audio[int(i * spf): int((i + 1) * spf)]
        if chunk.size:
            rms[i] = np.sqrt(np.mean(chunk ** 2))

    # Normalize against the 98th percentile so a single loud pop doesn't flatten everything
    ref = float(np.percentile(rms, 98)) if rms.any() else 1.0
    norm = np.clip(rms / (ref or 1.0), 0.0, 1.0)

    smoothed, env = [], 0.0
    for v in norm:
        k = attack if v > env else release
        env += (v - env) * k
        smoothed.append(float(env))
    return smoothed, duration
