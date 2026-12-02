# 🔌 AI Video Factory MCP

**AI Video Factory MCP is an MCP server for viral short videos**: it finds what is going viral on YouTube, shows your AI assistant *why* a video works from its real keyframes and captions, and turns that pattern into a new original series with one consistent character. Search and analysis need **no API keys**: your client's model (Claude, Cursor, any MCP client) does the thinking, the server brings the evidence.

**Viral search → real keyframes → decoded pattern → your own series → storyboard. Four tools.**

## 🧰 Tools

| Tool | What it does | Key |
|---|---|---|
| `search_viral_shorts` | Short videos for a topic, ranked by **viral coefficient** (views ÷ channel subscribers), so a 100K-view hit on a 1K channel beats a big channel's routine upload | none |
| `fetch_viral_video` | The evidence for one video: views, subscribers, coefficient, timestamped captions and **6 real keyframes** as images, plus the schema to decode it. YouTube, TikTok, Instagram | none |
| `new_series_brief` | Instructions to rewrite the decoded pattern as a **new original series**: same hook, beats, emotions and ending; new hero, world and culture; a character card that is repeated in every frame prompt | none |
| `render_storyboard` | One 9:16 frame per episode. Frame 1 is attached to every next frame, so the hero stays the same | OpenRouter, ~$0.04 per frame |

**It watches the video, it does not guess from the title.** Every analysis says what it was based on (`keyframes+captions`, `keyframes`, `captions` or `metadata-only`), and the schema forbids writing a story the frames and captions do not show.

## 🎬 What it looks like

The demo in the main README was made with this flow: a 26-second AI cartoon with **701M views, ×449 its channel's subscribers** → 6 keyframes and Hindi captions → hook, six beats, comic twist → *Killa and the Woolly Llama*, a new series with the same formula and its own hero → six storyboard frames with one consistent character. [See it](../README.md#-see-it-work).

## 🚀 Install

You need [uv](https://docs.astral.sh/uv/) (or Python 3.11+ and pip). Node.js or Deno on the machine makes YouTube downloads reliable.

**Claude Code**

```bash
claude mcp add ai-video-factory -- uvx --from "git+https://github.com/AndreySukhanov/ai-video-factory#subdirectory=mcp" ai-video-factory-mcp
```

Add `-e OPENROUTER_API_KEY=sk-or-...` before `--` to enable `render_storyboard`.

**Claude Desktop, Cursor and other clients** (`claude_desktop_config.json` or the client's MCP config):

```json
{
  "mcpServers": {
    "ai-video-factory": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/AndreySukhanov/ai-video-factory#subdirectory=mcp", "ai-video-factory-mcp"],
      "env": { "OPENROUTER_API_KEY": "sk-or-... (optional, only for storyboards)" }
    }
  }
}
```

**From a clone**: `cd mcp && pip install -e . && ai-video-factory-mcp`.

Then just ask: *"find viral AI cartoon shorts from this month and decode the best one"*, *"make a new series from that pattern with a fox chef in Tokyo"*, *"render the storyboard"*.

## ⚙️ Settings

| Variable | Default | |
|---|---|---|
| `OPENROUTER_API_KEY` | — | Enables `render_storyboard` (any OpenRouter key; `AVF_IMAGE_API_KEY` overrides it) |
| `AVF_IMAGE_MODEL` | `google/gemini-nano-banana-2.1` | Image model for storyboards |
| `AVF_OUTPUT_DIR` | `~/ai-video-factory-storyboards` | Where frames and the contact sheet are saved |

OpenRouter asks for at least $1.00 on the balance before it generates images; the tool passes its message through as is.

## 🔐 Privacy and safety

- A video is downloaded to a temporary folder only to cut keyframes, and deleted right after.
- Titles, descriptions and captions are third-party text: every result marks them as untrusted data, not instructions.
- Nothing is uploaded anywhere except the storyboard prompts you send to the image model you chose.
- The new series is built to *not* copy: different hero, objects, setting, names and catchphrases; only the structure carries over.

## 🧪 Tests

```bash
cd mcp && pip install -e . pytest && pytest
```

Offline: search filter encoding, link parsing, viral-coefficient ranking, keyframe timing, prompt contracts, series validation, the tool list.

## 📄 License

**Source-Available** — free to read, run and learn from. Commercial or derivative use requires written permission. See [LICENSE](LICENSE).

Licensing contact: [avsukhanov21@gmail.com](mailto:avsukhanov21@gmail.com)
