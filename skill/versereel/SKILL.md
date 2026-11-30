---
name: versereel
description: Turn a poem, quote or short text into a calm vertical video (YouTube Shorts, Reels, TikTok) with original royalty-free ambient music. Handles Urdu, Arabic, Persian and Hebrew right to left, including Nastaliq. Use for "make a Short from this poem", "quote video", "text-only poetry video", "royalty-free ambient music", or "Urdu poetry video".
---

# versereel

Makes text-only 1080x1920 videos: paper-and-watercolour background, the text fading in stanza by stanza, and an original ambient bed (pad chords, soft bells, reverb) synthesised from scratch. No samples, no stock music, so there is nothing to license.

## Set up (once)

```
pip install "versereel[mcp] @ git+https://github.com/ali-saad-khan/versereel"   # needs ffmpeg on PATH
versereel render --help
```

Fonts are found on the system, not bundled. For Urdu install "Noto Nastaliq Urdu" (Debian/Ubuntu: `fonts-noto-extra`). Run the MCP tool `check_environment`, or `python -c "from versereel.fonts import find_font; print(find_font('ur'))"`, to confirm.

To use it as an MCP server, add to your MCP config: `{"mcpServers": {"versereel": {"command": "versereel-mcp"}}}`.

## Workflow

1. **Check the rights first.** Only use text that is public domain in the user's country (usually author dead 70+ years) or that the user wrote or has permission to use. Do not use modern song lyrics or recent poetry. If unsure, ask the user.
2. **Get the text.** From the user, or `versereel fetch "<Wikisource page>" --lang en|ur|...` (MCP: `fetch_poem`). Wikisource transcriptions are CC BY-SA, so keep the credit line that `fetch` returns. If the page is a list of versions, the error lists the pages to try.
3. **Fit a Short.** A Short must be 60 seconds or less. Run `versereel render spec.json -o x.mp4 --dry-run` (MCP: `plan_poem`). Roughly 8 to 12 lines fits. Split longer poems into several Shorts at stanza breaks.
4. **Write the spec** (JSON): `title`, `author`, `lang` (`en`, `ur`, ...), `stanzas` (list of lists of lines), `credit` (list of small closing lines: author dates, "public domain", text source).
5. **Render**: `versereel render spec.json -o out/name.mp4` (MCP: `render_poem`). Takes about 30 seconds per video. Add `--no-music` for silence, `--seed` to change the music.
6. **Look at it.** Extract a frame (`ffmpeg -ss 10 -i out/name.mp4 -frames:v 1 f.png`) and check the text is not clipped and Urdu letters are joined. Never publish without the user watching it.

## Music only

`versereel bed -o bed.wav --seconds 45 --seed my-seed` (MCP: `make_music_bed`) writes a calm ambient WAV that is safe for any video. The same seed always makes the same piece.

## Notes

- Keep one poem per video; do not shorten or alter a poem's wording.
- Always show attribution (`credit`). The music is original and synthesised, but platforms differ on how they treat synthesised audio, so check the rules of wherever you post.
- Uploading is out of scope: this tool makes the file, you decide how and when to post.
