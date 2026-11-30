"""Render a poem or quote into a vertical (1080x1920) text-only video with an original ambient bed."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFont

from .background import make_background
from .bed import write_bed
from .fonts import RTL_LANGS, find_font

W, H = 1080, 1920
INK = (58, 44, 38, 255)
SOFT = (110, 92, 80, 255)
MAX_SHORT_SECONDS = 58.0     # YouTube Shorts allow up to 60 s; stay clear of the edge
PAGE_MAX_LINES = 6


@dataclass
class Poem:
    """What to show. `stanzas` is a list of stanzas, each a list of lines."""
    title: str
    stanzas: list[list[str]]
    author: str = ""
    lang: str = "en"
    credit: list[str] = field(default_factory=list)   # small lines at the end, e.g. "Public domain" or the source
    slug: str = ""

    @property
    def rtl(self) -> bool:
        return self.lang.split("-")[0].lower() in RTL_LANGS

    @classmethod
    def from_dict(cls, d: dict) -> "Poem":
        stanzas = d.get("stanzas")
        if stanzas is None and "text" in d:
            stanzas = text_to_stanzas(d["text"])
        if not stanzas:
            raise ValueError("poem needs 'stanzas' (list of list of lines) or 'text'")
        stanzas = [[str(x).strip() for x in s if str(x).strip()] for s in stanzas]
        return cls(title=d.get("title", ""), stanzas=[s for s in stanzas if s], author=d.get("author", ""),
                   lang=d.get("lang", "en"), credit=list(d.get("credit", [])), slug=d.get("slug", ""))


def text_to_stanzas(text: str) -> list[list[str]]:
    """Blank line = new stanza."""
    return [[ln.strip() for ln in block.splitlines() if ln.strip()] for block in re.split(r"\n\s*\n", text.strip()) if block.strip()]


def _slugify(s: str) -> str:
    return re.sub(r"[^\w]+", "-", s, flags=re.UNICODE).strip("-").lower()[:40] or "poem"


class _Text:
    """Measures and draws one line of text, handling right-to-left scripts word by word."""

    def __init__(self, rtl: bool, lang: str):
        self.rtl, self.lang = rtl, lang
        self._probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))

    def _kw(self) -> dict:
        return {"direction": "rtl", "language": self.lang} if self.rtl else {}

    def width(self, text: str, font: ImageFont.FreeTypeFont) -> float:
        if not self.rtl:
            return self._probe.textlength(text, font=font)
        words = text.split()
        return sum(self._probe.textlength(w, font=font, **self._kw()) for w in words) + font.size * 0.42 * max(0, len(words) - 1)

    def draw_lines(self, lines, y, font, fill, lh, centre=W) -> Image.Image:
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        for ln in lines:
            if self.rtl:
                x = (centre + self.width(ln, font)) / 2            # right edge; words are placed right to left with a clear gap
                for w in ln.split():
                    x -= self._probe.textlength(w, font=font, **self._kw())
                    d.text((x, y), w, font=font, fill=fill, **self._kw())
                    x -= font.size * 0.42
            else:
                d.text(((centre - self.width(ln, font)) / 2, y), ln, font=font, fill=fill)
            y += lh
        return img


def plan(poem: Poem, font_path: str | None = None) -> dict:
    """Work out font size, pages and timings without rendering. Returns the timeline summary."""
    text = _Text(poem.rtl, poem.lang)
    fp = find_font(poem.lang, override=font_path)
    size = 66
    while True:
        font = ImageFont.truetype(fp, size)
        if max(text.width(ln, font) for s in poem.stanzas for ln in s) <= 930 or size <= 40:
            break
        size -= 2
    pages, cur, n = [], [], 0
    for s in poem.stanzas:
        if cur and n + len(s) > PAGE_MAX_LINES:
            pages.append(cur)
            cur, n = [], 0
        cur.append(s)
        n += len(s)
    pages.append(cur)
    lead, tail, t = 3.0, 4.0, 3.0
    for pi, page in enumerate(pages):
        for si, s in enumerate(page):
            t += 2.6 + 1.5 * len(s) + (1.6 if si == len(page) - 1 else 0)
        if pi < len(pages) - 1:
            t += 0.6 + 1.4
    return {"font": fp, "font_size": size, "pages": pages, "seconds": t + tail, "lead": lead, "tail": tail}


def render(poem: Poem | dict, out: str | Path, music: bool = True, music_db: float = -7.0, font: str | None = None,
           seed: str | int | None = None, workdir: str | Path | None = None, keep_work: bool = False,
           fps: int = 30, preset: str = "veryfast") -> Path:
    """Render `poem` to an MP4 at `out` and return the path. Raises ValueError if it is too long for a Short."""
    poem = Poem.from_dict(poem) if isinstance(poem, dict) else poem
    ffmpeg = os.environ.get("VERSEREEL_FFMPEG") or shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg not found. Install it, or set VERSEREEL_FFMPEG.")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    seed = seed if seed is not None else (poem.slug or _slugify(poem.title))
    tl = plan(poem, font)
    if tl["seconds"] > MAX_SHORT_SECONDS:
        raise ValueError(f"{tl['seconds']:.0f}s is too long for a Short (max {MAX_SHORT_SECONDS:.0f}s): shorten the poem")

    work = Path(workdir) if workdir else Path(tempfile.mkdtemp(prefix="versereel-"))
    work.mkdir(parents=True, exist_ok=True)
    try:
        text = _Text(poem.rtl, poem.lang)
        fn = ImageFont.truetype(tl["font"], tl["font_size"])
        size = tl["font_size"]
        lh, gap = int(size * 2.25 if poem.rtl else size * 1.55), int(size * 1.1)
        make_background(seed).save(work / "bg.png")

        layers, t = [], tl["lead"]
        for pi, page in enumerate(tl["pages"]):
            height = sum(len(s) for s in page) * lh + gap * (len(page) - 1)
            y = 330 + (1260 - height) // 2 + 40
            items = []
            for si, s in enumerate(page):
                p = work / f"p{pi}s{si}.png"
                items.append((_save(text.draw_lines(s, y, fn, INK, lh), p), t))
                t += 2.6 + 1.5 * len(s) + (1.6 if si == len(page) - 1 else 0)
                y += len(s) * lh + gap
            out_t = t + 0.6 if pi < len(tl["pages"]) - 1 else None
            layers += [(loc, tin, out_t, 1.2) for loc, tin in items]
            if out_t:
                t = out_t + 1.4
        total = tl["seconds"]

        header = []
        if poem.author:
            bold = find_font(poem.lang, bold=True, override=None) if not font else font
            header.append((_save(text.draw_lines([poem.author], 150, ImageFont.truetype(bold, 64), (48, 36, 30, 255), 150), work / "by.png"), 0.5, None, 1.4))
        if poem.title and len(poem.title) < 40:
            header.append((_save(text.draw_lines([poem.title], 290, ImageFont.truetype(tl["font"], 44), SOFT, 100), work / "title.png"), 1.2, None, 1.2))
        credit_lines = poem.credit or []
        credit = []
        if credit_lines:
            img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            cf = ImageFont.truetype(find_font("en"), 28)
            for i, tx in enumerate(credit_lines):
                d.text(((W - d.textlength(tx, font=cf)) / 2, 1700 + i * 44), tx, font=cf, fill=SOFT)
            credit.append((_save(img, work / "credit.png"), total - 3.4, None, 1.2))

        inputs = ["-loop", "1", "-framerate", str(fps), "-t", f"{total:.2f}", "-i", str(work / "bg.png")]
        fc = [f"[0:v]crop={W}:{H}:'110+90*sin(t/9)':'140+90*cos(t/11)',fade=t=in:st=0:d=1.2,"
              f"fade=t=out:st={total - 1.5:.2f}:d=1.5,format=yuv420p[b0]"]
        last = "b0"
        for k, ((path, x, y), t_in, t_out, fade) in enumerate(header + layers + credit, start=1):
            inputs += ["-loop", "1", "-framerate", str(fps), "-t", f"{total:.2f}", "-i", str(path)]
            f = f"[{k}:v]format=rgba,fade=t=in:st={t_in:.2f}:d={fade}:alpha=1"
            if t_out:
                f += f",fade=t=out:st={t_out:.2f}:d=1.0:alpha=1"
            fc += [f + f"[l{k}]", f"[{last}][l{k}]overlay={x}:{y}:format=yuv420[o{k}]"]
            last = f"o{k}"
        fc.append(f"[{last}]format=yuv420p[vout]")
        silent = work / "silent.mp4"
        _run([ffmpeg, "-v", "error", "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[vout]", "-t", f"{total:.2f}",
              "-r", str(fps), "-c:v", "libx264", "-preset", preset, "-crf", "19", "-pix_fmt", "yuv420p", str(silent)])
        if music:
            wav = write_bed(work / "bed.wav", total, seed, music_db)
        else:
            wav = work / "bed.wav"
            sf.write(wav, np.zeros((int(total * 44100), 2), dtype="float32"), 44100)
        _run([ffmpeg, "-v", "error", "-y", "-i", str(silent), "-i", str(wav), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
              "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out)])
    finally:
        if not keep_work and not workdir:
            shutil.rmtree(work, ignore_errors=True)
    return out


def _save(img: Image.Image, path: Path) -> tuple[Path, int, int]:
    """Save only the non-transparent box of a full-frame layer; return (path, x, y) so ffmpeg composites a small image."""
    box = img.getbbox() or (0, 0, 1, 1)
    img.crop(box).save(path)
    return path, box[0], box[1]


def _run(cmd: list[str]) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"ffmpeg failed: {r.stderr.strip()[-600:]}")
