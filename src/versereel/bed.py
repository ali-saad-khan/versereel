"""Original ambient music bed: slow pad chords, sparse soft bell notes and a long reverb.

Everything is synthesised from sine waves with numpy. There are no samples and no third-party music,
so the output has nothing to license. The same seed always gives the same piece.
"""
from __future__ import annotations

import zlib
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 44100
# Open voicings: Cmaj7, Am7, Fmaj7, G6-ish (MIDI note numbers).
_CHORDS = [[48, 55, 59, 64], [45, 52, 60, 64], [41, 48, 57, 64], [43, 50, 59, 65]]
_PENTATONIC = [72, 74, 76, 79, 81, 84]


def _one_pole_lowpass(x: np.ndarray, cutoff: float, sr: int) -> np.ndarray:
    a = np.exp(-2 * np.pi * cutoff / sr)
    try:  # fast path when scipy is around
        from scipy.signal import lfilter
        return lfilter([1 - a], [1, -a], x)
    except ImportError:
        y = np.empty_like(x)
        acc = 0.0
        for i in range(len(x)):
            acc = (1 - a) * x[i] + a * acc
            y[i] = acc
        return y


def make_bed(seconds: float, seed: str | int = "versereel", sr: int = SR) -> np.ndarray:
    """Return a stereo float32 array (n, 2) of `seconds` of ambient music, peak-normalised to 1.0."""
    if seconds <= 0:
        raise ValueError("seconds must be positive")
    h = zlib.crc32(str(seed).encode())
    rng = np.random.default_rng(h)
    shift = [0, 2, -3, 3, -5, 5][h % 6]          # transposition, so different seeds sound different
    seg = 8.0 + (h >> 3) % 4                       # seconds per chord
    n = int(seconds * sr)
    t = np.arange(n) / sr
    mid = lambda m: 440 * 2 ** ((m + shift - 69) / 12)

    pad = np.zeros(n)
    for k in range(int(seconds / seg) + 2):
        chord = _CHORDS[k % 4]
        a, b = int(k * seg * sr), min(n, int((k + 1) * seg * sr + 4 * sr))
        if a >= n:
            break
        tt = t[a:b] - k * seg
        env = np.minimum(1, tt / 3.5) * np.minimum(1, (seg + 4 - tt) / 4.0)
        for m in chord:
            for det in (-0.12, 0.0, 0.12):         # gentle detune for a wide, slow chorus
                f = mid(m) * 2 ** (det / 12)
                w = np.sin(2 * np.pi * f * tt) + .35 * np.sin(4 * np.pi * f * tt) + .12 * np.sin(6 * np.pi * f * tt)
                pad[a:b] += w * env * (.5 + .5 * np.sin(2 * np.pi * (.07 + .01 * m % 3) * tt + m))

    bells = np.zeros(n)
    x = min(3.0, seconds / 4)
    while x < seconds - 2:
        f = mid(int(rng.choice(_PENTATONIC)))
        a = int(x * sr)
        length = min(n - a, int(4.5 * sr))
        tt = np.arange(length) / sr
        bells[a:a + length] += (np.sin(2 * np.pi * f * tt) + .25 * np.sin(2 * np.pi * 2.01 * f * tt)) \
            * np.exp(-tt / 1.3) * np.minimum(1, tt / .01)
        x += rng.uniform(3.2, 6.5)

    mix = pad / max(1e-9, np.abs(pad).max()) * .8 + bells / max(1e-9, np.abs(bells).max()) * .28
    ir_len = int(3.2 * sr)                         # reverb: decaying noise impulse, convolved by FFT
    ir = rng.standard_normal(ir_len) * np.exp(-np.arange(ir_len) / (.9 * sr))
    ir /= np.abs(ir).sum() / 8
    nfft = 1 << int(np.ceil(np.log2(n + ir_len)))
    wet = np.fft.irfft(np.fft.rfft(mix, nfft) * np.fft.rfft(ir, nfft))[:n]
    mix = .45 * mix + .55 * wet / max(1e-9, np.abs(wet).max()) * np.abs(mix).max()

    y = _one_pole_lowpass(mix, 2600, sr)
    y *= np.minimum(1, t / 2.0) * np.minimum(1, (seconds - t) / 3.0)   # fade in and out
    y /= max(1e-9, np.abs(y).max())
    delay = int(.012 * sr)                          # tiny Haas delay on one side for width
    return np.stack([y, np.roll(y, delay)], 1).astype("float32")


def write_bed(path: str | Path, seconds: float, seed: str | int = "versereel", db: float = -7.0, sr: int = SR) -> Path:
    """Write a WAV bed. `db` is the peak level in dBFS (negative)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = make_bed(seconds, seed, sr) * float(10 ** (min(db, 0.0) / 20))
    sf.write(path, data, sr)
    return path
