"""MCP server (stdio). Install with `pip install "versereel[mcp]"`, run `versereel-mcp`."""
# No `from __future__ import annotations`: pydantic must resolve the Annotated parameter docs below.
import shutil
from pathlib import Path
from typing import Annotated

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

    from pydantic import Field

    mcp = _Server("versereel")
    Title = Annotated[str, Field(description="Poem or quote title, shown at the start of the video.")]
    Stanzas = Annotated[list[list[str]], Field(description="Stanzas, each a list of lines. A blank-line break in the source becomes a new inner list.")]
    Lang = Annotated[str, Field(description="Language code. ur, ar, fa, he render right to left; anything else is left to right.")]
    Out = Annotated[str, Field(description="Where to write the file. ~ is expanded; parent folders must exist.")]
    Seed = Annotated[str, Field(description="Seed for the music. The same seed always produces the same piece.")]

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
    def plan_poem(title: Title, stanzas: Stanzas, lang: Lang = "en") -> dict:
        """Estimate the video length and layout of a poem without rendering. Use it to check it fits in a Short (<= 58 s)."""
        t = plan(Poem(title=title, stanzas=stanzas, lang=lang))
        return {"seconds": round(t["seconds"], 1), "pages": len(t["pages"]), "font_size": t["font_size"], "fits_short": t["seconds"] <= 58}

    # writes (or overwrites) output_path, never deletes anything else
    @mcp.tool(annotations=_hints(read_only=False, destructive=True))
    def render_poem(title: Title, stanzas: Stanzas, output_path: Out,
                    author: Annotated[str, Field(description="Author name, shown under the title.")] = "",
                    lang: Lang = "en",
                    credit: Annotated[list[str] | None, Field(description="Attribution lines shown at the end, e.g. source and licence.")] = None,
                    music: Annotated[bool, Field(description="Mix in the synthesised ambient music bed.")] = True,
                    seed: Seed = "") -> str:
        """Render a poem or quote to a vertical 1080x1920 MP4 with original ambient music. `lang` ur/ar/fa/he renders right to left.
        Put attribution (source, licence) in `credit`; it is shown at the end. Returns the video path."""
        poem = Poem(title=title, stanzas=stanzas, author=author, lang=lang, credit=credit or [])
        return str(render(poem, Path(output_path).expanduser(), music=music, seed=seed or None))

    @mcp.tool(annotations=_hints(read_only=False, destructive=True))
    def make_music_bed(output_path: Out,
                       seconds: Annotated[float, Field(description="Length of the piece in seconds.")] = 30.0,
                       seed: Seed = "versereel",
                       db: Annotated[float, Field(description="Peak level in dB (negative; -7 is a quiet bed).")] = -7.0) -> str:
        """Synthesise royalty-free ambient music (WAV). Nothing sampled, nothing to license. Same seed, same piece."""
        return str(write_bed(Path(output_path).expanduser(), seconds, seed, db))

    @mcp.tool(annotations=_hints(read_only=True, open_world=True))
    def fetch_poem(title: Annotated[str, Field(description="Wikisource page title, e.g. 'Poems: Second Series (Dickinson)/Hope'.")],
                   lang: Annotated[str, Field(description="Wikisource language edition, e.g. en or ur.")] = "en") -> dict:
        """Fetch a poem from Wikisource. Returns stanzas, url and a credit line. Check the author's public-domain status before publishing."""
        from .sources import fetch_wikisource
        f = fetch_wikisource(title, lang)
        return {"title": f.title, "stanzas": f.stanzas, "url": f.url, "lang": f.lang, "credit": f.credit}

    return mcp


def main() -> None:
    build_server().run()


if __name__ == "__main__":
    main()
