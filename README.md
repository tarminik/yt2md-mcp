# yt2md-mcp

MCP server: give your agent a YouTube video URL — get a markdown transcript
with timecode links. The transcript is written to a cache file, so the agent
reads/greps it directly instead of blowing up its context window.

The idea and pipeline are borrowed from
[yt-kb-app](https://github.com/ftg-agency/yt-kb-app) (a macOS menu bar app),
but without the UI, tracked channels, and background polling: ad-hoc
transcripts on the agent's demand only. The markdown file format is
compatible with yt-kb.

## Tools

| Tool | What it does |
|---|---|
| `get_video_info(url)` | Metadata without downloading a transcript: title, channel, duration, date, views, available subtitle languages (manual/auto) |
| `get_transcript(url, language?)` | Downloads subtitles, renders markdown to `~/.cache/yt2md-mcp/VIDEOID.md`, returns metadata + file path + timecode table of contents + preview. Repeated calls are served instantly from the cache |
| `list_channel_videos(channel_url, limit?)` | Channel video list. `limit` 1–15 (default 15): latest videos via the RSS feed (~200 ms, no yt-dlp). `limit` > 15 or `limit=0` (= all videos): walks the channel's /videos tab via yt-dlp; lists longer than 50 are also written to a JSON file in the cache and the response returns the first 50 + the file path |

Each `.md` file contains: YAML frontmatter (title, channel, video_id, url,
published, duration, view_count, language, source), the video description
under `<details>`, and the transcript in 150-second chunks with clickable
`[HH:MM:SS](https://youtube.com/watch?v=...&t=Ns)` links.

## Installation

Requires [uv](https://docs.astral.sh/uv/).

Claude Code:

```bash
claude mcp add yt2md -- uvx --from git+https://github.com/tarminik/yt2md-mcp yt2md-mcp
```

Claude Desktop / any MCP client (`mcpServers` in the config):

```json
{
  "mcpServers": {
    "yt2md": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/tarminik/yt2md-mcp", "yt2md-mcp"],
      "env": { "YT2MD_COOKIES_BROWSER": "chrome" }
    }
  }
}
```

From a local clone:

```bash
claude mcp add yt2md -- uv run --directory /path/to/yt2md-mcp yt2md-mcp
```

## Configuration (env)

| Variable | Value | Default |
|---|---|---|
| `YT2MD_COOKIES_BROWSER` | Browser to take cookies from: `chrome`, `firefox`, `safari`, `brave`, `edge`. Needed when YouTube triggers its bot check | unset |
| `YT2MD_CACHE_DIR` | Transcript cache directory | `~/.cache/yt2md-mcp` |
| `YT2MD_LANG_PRIORITY` | Comma-separated language priority: codes (`ru`) and tokens `@original`, `@english`, `@any` | `@original,@english,@any` |

## How it works

- **Cascading fetch (3 layers)**, inherited from yt-kb-app: plain call →
  drop cookies on "Requested format is not available" → aggressive mode
  (`player_client=web_safari,web,android`).
- **Language planner**: the video's original language → English → any; for
  each language both auto and manual subtitles are tried.
- Subtitles are downloaded in the **json3** format via direct URLs from the
  metadata; rolling auto-captions are deduplicated.

## Limitations

- **Bot check.** YouTube may demand "Sign in to confirm you're not a bot" —
  set `YT2MD_COOKIES_BROWSER` and make sure you are logged into YouTube in
  that browser.
- **Fresh videos.** Auto-captions don't appear right after publishing —
  sometimes it takes hours or days. If there are no subs, try again later.
- **JS runtime.** Recent yt-dlp needs a JavaScript runtime for YouTube.
  The server automatically uses any installed one of: deno, node, bun.

## Development

```bash
uv sync
uv run pytest

# Before pushing: prove a *fresh* dependency resolution still works.
# uv.lock is gitignored and consumers always resolve from scratch, so a green
# pytest against a stale lock proves nothing about them — that is exactly how
# an SDK major once shipped a startup crash to every user.
uvx --refresh --from . yt2md-mcp < /dev/null
```

## License

MIT
