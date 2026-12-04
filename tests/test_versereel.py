import shutil
import subprocess

import numpy as np
import pytest

from versereel import Poem, make_bed, render
from versereel.render import plan, text_to_stanzas
from versereel.sources import clean_wikitext

HAVE_FFMPEG = shutil.which("ffmpeg") is not None


def test_text_to_stanzas_splits_on_blank_lines():
    assert text_to_stanzas("a\nb\n\nc\n") == [["a", "b"], ["c"]]


def test_bed_is_deterministic_stereo_and_normalised():
    a, b = make_bed(6, "seed-1"), make_bed(6, "seed-1")
    assert a.shape == (6 * 44100, 2)
    assert np.array_equal(a, b)
    assert abs(float(np.abs(a).max()) - 1.0) < 1e-3
    assert not np.array_equal(a, make_bed(6, "seed-2"))


def test_bed_rejects_nonpositive_length():
    with pytest.raises(ValueError):
        make_bed(0)


def test_rtl_languages():
    assert Poem("t", [["x"]], lang="ur").rtl
    assert Poem("t", [["x"]], lang="ar-EG").rtl
    assert not Poem("t", [["x"]], lang="en").rtl


def test_from_dict_requires_text():
    with pytest.raises(ValueError):
        Poem.from_dict({"title": "x"})
    assert Poem.from_dict({"title": "x", "text": "a\n\nb"}).stanzas == [["a"], ["b"]]


def test_plan_pages_and_length():
    p = Poem("t", [["a", "b", "c", "d"], ["e", "f", "g"]])
    t = plan(p)
    assert len(t["pages"]) == 2 and 10 < t["seconds"] < 58


def test_too_long_for_a_short(tmp_path):
    p = Poem("t", [[f"line {i}"] * 4 for i in range(20)])
    with pytest.raises(ValueError, match="too long"):
        render(p, tmp_path / "x.mp4")


def test_clean_wikitext_strips_markup():
    raw = "intro<poem>\n'''Bold''' [[Link|text]] {{tpl}}<br/>\nline two\n</poem>"
    assert clean_wikitext(raw) == "Bold text \nline two"


@pytest.mark.skipif(not HAVE_FFMPEG, reason="needs ffmpeg")
def test_end_to_end_render(tmp_path):
    out = render(Poem("Test", [["One short line."]], author="Someone", credit=["Public domain"]), tmp_path / "t.mp4", preset="ultrafast")
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height,codec_name", "-of", "csv=p=0", str(out)],
                           capture_output=True, text=True).stdout
    assert "h264,1080,1920" in probe and "aac" in probe


def test_html_to_poem_text_stanzas_and_dropcap():
    from versereel.sources import html_to_poem_text
    html = ('<div class="poem">\n<p><style>.x{}</style>HOPE is the thing <br />\nThat perches here, <br />\n</p>\n'
            '<p>And sings a tune <br />\nAnd never stops <br />\n</p>\n</div>')
    assert html_to_poem_text(html) == "Hope is the thing\nThat perches here,\n\nAnd sings a tune\nAnd never stops"


# --- MCP server -----------------------------------------------------------

EXPECTED_TOOLS = {"check_environment", "plan_poem", "render_poem", "make_music_bed", "fetch_poem"}
HINTS = {"readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint"}


def _server_tools():
    pytest.importorskip("mcp")
    import asyncio
    from versereel.mcp_server import build_server
    srv = build_server()
    lister = getattr(srv, "list_tools", None) or srv._tool_manager.list_tools
    res = lister()
    if asyncio.iscoroutine(res):
        res = asyncio.run(res)
    return {t.name: t for t in res}


def test_mcp_server_exposes_all_tools_with_all_four_hints():
    tools = _server_tools()
    assert set(tools) == EXPECTED_TOOLS
    for name, t in tools.items():
        ann = t.annotations
        assert ann is not None, name
        dumped = ann.model_dump(by_alias=True) if hasattr(ann, "model_dump") else dict(ann)
        for h in HINTS:
            assert isinstance(dumped.get(h), bool), f"{name} missing {h}"


def test_mcp_check_environment_and_plan_poem_tools():
    pytest.importorskip("mcp")
    from versereel.mcp_server import build_server
    import asyncio
    srv = build_server()

    def call(name, args):
        r = srv.call_tool(name, args)
        return asyncio.run(r) if asyncio.iscoroutine(r) else r

    env = call("check_environment", {})
    assert env is not None
    p = call("plan_poem", {"title": "T", "stanzas": [["one", "two"]]})
    assert p is not None


def test_mcp_render_make_music_and_fetch_tools_are_registered_callables():
    tools = _server_tools()
    for name in ("render_poem", "make_music_bed", "fetch_poem"):
        assert tools[name].description
