from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .bed import write_bed
from .render import Poem, plan, render, text_to_stanzas


def _poem_from_args(a) -> Poem:
    if a.spec:
        return Poem.from_dict(json.loads(Path(a.spec).read_text(encoding="utf-8")))
    text = Path(a.text_file).read_text(encoding="utf-8") if a.text_file else sys.stdin.read()
    return Poem(title=a.title or "", author=a.author or "", lang=a.lang, stanzas=text_to_stanzas(text),
                credit=[a.credit] if a.credit else [])


def main(argv: list[str] | None = None) -> int:
    try:
        return _main(argv)
    except (LookupError, ValueError, FileNotFoundError, RuntimeError) as e:
        print(f"versereel: {e}", file=sys.stderr)
        return 1


def _main(argv: list[str] | None) -> int:
    p = argparse.ArgumentParser(prog="versereel", description="Calm text-only poem videos with original ambient music.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("render", help="render a poem to a 1080x1920 MP4")
    r.add_argument("spec", nargs="?", help="JSON spec file (title, author, lang, stanzas, credit)")
    r.add_argument("--text-file", help="plain text; a blank line starts a new stanza (default: read stdin)")
    r.add_argument("--title"); r.add_argument("--author"); r.add_argument("--credit")
    r.add_argument("--lang", default="en", help="language code; ur/ar/fa/he render right to left")
    r.add_argument("-o", "--out", required=True)
    r.add_argument("--no-music", action="store_true"); r.add_argument("--music-db", type=float, default=-7.0)
    r.add_argument("--font"); r.add_argument("--seed")
    r.add_argument("--dry-run", action="store_true", help="print the planned length and font, do not render")

    b = sub.add_parser("bed", help="write an ambient music bed as WAV")
    b.add_argument("-o", "--out", required=True); b.add_argument("--seconds", type=float, default=30)
    b.add_argument("--seed", default="versereel"); b.add_argument("--db", type=float, default=-7.0)

    f = sub.add_parser("fetch", help="fetch a poem from Wikisource and print it as a JSON spec")
    f.add_argument("title"); f.add_argument("--lang", default="en"); f.add_argument("--author", default="")

    a = p.parse_args(argv)
    if a.cmd == "bed":
        print(write_bed(a.out, a.seconds, a.seed, a.db))
    elif a.cmd == "fetch":
        from .sources import fetch_wikisource
        print(json.dumps(fetch_wikisource(a.title, a.lang).as_poem_dict(a.author), ensure_ascii=False, indent=1))
    else:
        poem = _poem_from_args(a)
        if a.dry_run:
            t = plan(poem, a.font)
            print(f"{t['seconds']:.1f}s, font size {t['font_size']}, {len(t['pages'])} page(s), font {t['font']}")
            return 0
        print(render(poem, a.out, music=not a.no_music, music_db=a.music_db, font=a.font, seed=a.seed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
