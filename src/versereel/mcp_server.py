"""MCP server (stdio). Install with `pip install "versereel[mcp]"`, run `versereel-mcp`."""
from __future__ import annotations

import shutil
from pathlib import Path

from .bed import write_bed
from .render import Poem, plan, render


def _hints(read_only: bool, destructive: bool = False, idempotent: bool = True, open_world: bool = False) -> dict:
    """Explicit MCP tool annotations (all four hints) so hosts can warn users before a call."""
    return {"readOnlyHint": read_only, "destructiveHint": destructive,
            "idempotentHint": idempotent, "openWorldHint": open_world}


def build_server():
    try:                                         # mcp >= 2
        from mcp.server.mcpserver import MCPServer as _Server
    except ImportError:                          # mcp 1.x
        from mcp.server.fastmcp import FastMCP as _Server

    mcp = _Server("versereel")

    @mcp.tool(annotations=_hints(read_only=True))
    def check_environment() -> dict:
        """Report whether ffmpeg and the fonts needed for English and Urdu are available."""
        from .fonts import find_font
        info = {"ffmpeg": shutil.which("ffmpeg")}
        for lang in ("en", "ur"):
            try:
                info[f"font_{lang}"] = find_font(lang)
            except FileNotFoundError as e:
                info[f"font_{lang}"] = f"MISSING: {e}"
        return info

    @mcp.tool(annotations=_hints(read_only=True))
    def plan_poem(title: str, stanzas: list[list[str]], lang: str = "en") -> dict:
        """Estimate the video length and layout of a poem without rendering. Use it to check it fits in a Short (<= 58 s)."""
        t = plan(Poem(title=title, stanzas=stanzas, lang=lang))
        return {"seconds": round(t["seconds"], 1), "pages": len(t["pages"]), "font_size": t["font_size"], "fits_short": t["seconds"] <= 58}

    # writes (or overwrites) output_path, never deletes anything else
    @mcp.tool(annotations=_hints(read_only=False, destructive=True))
    def render_poem(title: str, stanzas: list[list[str]], output_path: str, author: str = "", lang: str = "en",
                    credit: list[str] | None = None, music: bool = True, seed: str = "") -> str:
        """Render a poem or quote to a vertical 1080x1920 MP4 with original ambient music. `lang` ur/ar/fa/he renders right to left.
        Put attribution (source, licence) in `credit`; it is shown at the end. Returns the video path."""
        poem = Poem(title=title, stanzas=stanzas, author=author, lang=lang, credit=credit or [])
        return str(render(poem, Path(output_path).expanduser(), music=music, seed=seed or None))

    @mcp.tool(annotations=_hints(read_only=False, destructive=True))
    def make_music_bed(output_path: str, seconds: float = 30.0, seed: str = "versereel", db: float = -7.0) -> str:
        """Synthesise royalty-free ambient music (WAV). Nothing sampled, nothing to license. Same seed, same piece."""
        return str(write_bed(Path(output_path).expanduser(), seconds, seed, db))

    @mcp.tool(annotations=_hints(read_only=True, open_world=True))
    def fetch_poem(title: str, lang: str = "en") -> dict:
        """Fetch a poem from Wikisource. Returns stanzas, url and a credit line. Check the author's public-domain status before publishing."""
        from .sources import fetch_wikisource
        f = fetch_wikisource(title, lang)
        return {"title": f.title, "stanzas": f.stanzas, "url": f.url, "lang": f.lang, "credit": f.credit}

    return mcp


def main() -> None:
    build_server().run()


if __name__ == "__main__":
    main()
