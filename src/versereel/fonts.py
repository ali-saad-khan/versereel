"""Find fonts without bundling any. Override with the `font` argument or VERSEREEL_FONT / VERSEREEL_FONT_BOLD."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

RTL_LANGS = {"ur", "ar", "fa", "he", "ps", "sd", "yi"}

_PREFS = {
    "ur": ["Noto Nastaliq Urdu", "Jameel Noori Nastaleeq", "Noto Naskh Arabic"],
    "ar": ["Noto Naskh Arabic", "Amiri", "DejaVu Sans"],
    "fa": ["Noto Naskh Arabic", "Vazirmatn", "DejaVu Sans"],
    "he": ["Noto Serif Hebrew", "DejaVu Serif"],
    "default": ["Noto Serif", "Georgia", "Liberation Serif", "DejaVu Serif"],
}


def _fc_match(family: str, bold: bool) -> str | None:
    if not shutil.which("fc-match"):
        return None
    pattern = f"{family}:weight=bold" if bold else f"{family}:style=Regular"
    try:
        out = subprocess.run(["fc-match", "-f", "%{family}|%{file}", pattern], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    fam, _, file = out.partition("|")
    # fc-match always answers; accept only a real match of the family we asked for.
    return file if file and family.lower() in fam.lower() and Path(file).exists() else None


def find_font(lang: str = "en", bold: bool = False, override: str | None = None) -> str:
    """Return a font file path for `lang`. Raises FileNotFoundError with install advice if none is found."""
    explicit = override or os.environ.get("VERSEREEL_FONT_BOLD" if bold else "VERSEREEL_FONT")
    if explicit:
        if not Path(explicit).exists():
            raise FileNotFoundError(f"font not found: {explicit}")
        return explicit
    for family in _PREFS.get(lang, []) + _PREFS["default"]:
        found = _fc_match(family, bold)
        if found:
            return found
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
              "/System/Library/Fonts/Supplemental/Georgia.ttf", "C:/Windows/Fonts/georgia.ttf"):
        if Path(p).exists():
            return p
    hint = " Install 'Noto Nastaliq Urdu' (fonts-noto-extra on Debian/Ubuntu)." if lang == "ur" else ""
    raise FileNotFoundError(f"no usable font for lang={lang!r}.{hint} Or pass font=/path/to/font.ttf")
