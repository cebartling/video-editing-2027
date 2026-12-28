"""Read, measure and write sound. Sound is an array of samples by channels, from -1 to 1."""
import re
import subprocess
from pathlib import Path

import numpy as np

RATE = 48000
PEAK = .84  # about -1.5 dB, which leaves room for the encoders that sites use


class SongError(Exception):
    """A problem with a song or the settings."""


def ffmpeg(arguments, sound=None):
    result = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", *arguments], capture_output=True,
                            input=b"" if sound is None else sound.astype("<f4").tobytes())
    if result.returncode:
        raise SongError(f"ffmpeg failed: {result.stderr.decode(errors='replace').strip()}")
    return result


def raw(channels=2, rate=RATE):
    return ["-f", "f32le", "-ar", str(rate), "-ac", str(channels)]


def read(path, channels=2, rate=RATE):
    path = Path(path)
    if not path.is_file():
        raise SongError(f"{path.name} not found")
    output = ffmpeg(["-v", "error", "-i", str(path), "-map", "0:a:0", *raw(channels, rate), "-"]).stdout
    return np.frombuffer(output, "<f4").reshape(-1, channels).copy()


def write(path, sound):
    ffmpeg(["-v", "error", "-y", *raw(sound.shape[1]), "-i", "-", "-c:a", "pcm_s24le", str(path)], sound)


def loudness(sound):
    """How loud it sounds, in LUFS, the unit video sites use."""
    report = ffmpeg([*raw(), "-i", "-", "-af", "ebur128=framelog=quiet", "-f", "null", "-"], sound).stderr.decode()
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", report)[-1])


def level(sound):
    """The average level in dB."""
    return float(20 * np.log10(np.sqrt((sound ** 2).mean()) + 1e-6)) if len(sound) else -120.0


def change(sound, decibels):
    return sound * 10 ** (decibels / 20)


def limit(sound):
    """Hold back the peaks that are too high, and leave the rest alone."""
    softer = ffmpeg([*raw(), "-i", "-", "-af", f"alimiter=limit={PEAK}:attack=5:release=80:level=false:latency=true",
                     *raw(), "-"], sound).stdout
    return np.frombuffer(softer, "<f4").reshape(-1, 2)
