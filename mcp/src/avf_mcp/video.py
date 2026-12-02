"""Everything that touches YouTube/TikTok/Instagram: search, metadata, download, keyframes, captions.

No API keys. yt-dlp runs as `python -m yt_dlp` from this environment, so it is always the installed
module and never a missing binary on PATH; ffmpeg comes from imageio-ffmpeg.
"""
from __future__ import annotations

import base64
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from urllib.parse import quote, quote_plus

log = logging.getLogger("avf_mcp")

PERIODS = {"today": 2, "week": 3, "month": 4, "year": 5, "any": None}
MAX_SHORT_SEC = 180


class VideoError(Exception):
    """A readable failure: shown to the client as is, never with a traceback."""


def search_filter(period: str) -> str:
    """YouTube `sp` value: sort by view count, short videos, optional upload window.

    The value is a tiny protobuf: field 1 = sort (3 = views); field 2 = filters, where
    filter field 1 = upload date (2 today .. 5 year) and filter field 3 = duration (1 = under 4 min).
    """
    if period not in PERIODS:
        raise VideoError(f"period must be one of {', '.join(PERIODS)}")
    filters = b""
    if PERIODS[period] is not None:
        filters += bytes([0x08, PERIODS[period]])
    filters += bytes([0x18, 0x01])
    raw = bytes([0x08, 0x03, 0x12, len(filters)]) + filters
    return base64.b64encode(raw).decode()


def video_id(url: str) -> str | None:
    m = re.search(r"(?:shorts/|watch\?v=|youtu\.be/|embed/)([A-Za-z0-9_-]{11})", url)
    return m.group(1) if m else None


def _js_runtime_args() -> list[str]:
    # YouTube needs a JS runtime for its challenges; yt-dlp enables only deno by default.
    if shutil.which("deno"):
        return []
    for rt in ("node", "bun"):
        if shutil.which(rt):
            return ["--js-runtimes", rt]
    return []


def js_runtime_note() -> str:
    if shutil.which("deno") or shutil.which("node") or shutil.which("bun"):
        return ""
    return ("No JavaScript runtime (Node.js, Deno or Bun) found: YouTube may refuse some formats. "
            "Install Node.js if downloads fail.")


def _ytdlp(args: list[str], timeout: int = 120) -> str:
    cmd = [sys.executable, "-m", "yt_dlp", *_js_runtime_args(), "--no-warnings", *args]
    try:
        # stdin=DEVNULL: under an MCP stdio server our stdin is the protocol stream, never hand it to a child
        r = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise VideoError("yt-dlp timed out") from None
    if r.returncode != 0:
        err = r.stderr.decode("utf-8", "replace").strip().splitlines()
        raise VideoError("yt-dlp: " + (err[-1] if err else f"exit code {r.returncode}")[:300])
    return r.stdout.decode("utf-8", "replace")


@dataclass
class VideoStats:
    url: str
    title: str = ""
    channel: str = ""
    views: int | None = None
    likes: int | None = None
    subscribers: int | None = None
    duration_sec: float | None = None
    upload_date: str | None = None
    width: int | None = None
    height: int | None = None
    description: str = ""
    viral_coef: float | None = None
    extra: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        d = asdict(self)
        d.pop("extra")
        return d


def _stats_from_json(d: dict, url: str) -> VideoStats:
    views, subs = d.get("view_count"), d.get("channel_follower_count")
    up = d.get("upload_date")
    return VideoStats(
        url=d.get("webpage_url") or url,
        title=d.get("title") or "",
        channel=d.get("channel") or d.get("uploader") or "",
        views=views,
        likes=d.get("like_count"),
        subscribers=subs,
        duration_sec=d.get("duration"),
        upload_date=f"{up[:4]}-{up[4:6]}-{up[6:]}" if up and len(up) == 8 else up,
        width=d.get("width"),
        height=d.get("height"),
        description=(d.get("description") or "")[:600],
        viral_coef=(round(views / subs, 1) if views / subs >= 10 else round(views / subs, 3)) if views and subs else None,
    )


def video_info(url: str) -> VideoStats:
    out = _ytdlp(["--skip-download", "--dump-json", "--no-playlist", url], timeout=90)
    return _stats_from_json(json.loads(out.splitlines()[0]), url)


def rank(videos: list[VideoStats]) -> list[VideoStats]:
    """Viral coefficient first (views per subscriber), then raw views for channels that hide subscribers."""
    return sorted(videos, key=lambda v: (v.viral_coef is not None, v.viral_coef or 0, v.views or 0), reverse=True)


def search_shorts(query: str, period: str = "month", max_results: int = 8) -> list[VideoStats]:
    max_results = max(1, min(int(max_results), 15))
    url = ("https://www.youtube.com/results?search_query=" + quote_plus(query)
           + "&sp=" + quote(search_filter(period), safe=""))
    out = _ytdlp(["--flat-playlist", "--dump-json", "--playlist-end", str(max_results * 3), url], timeout=120)
    log.warning("search %r: %d raw results", query, len(out.splitlines()))
    found = []
    for line in out.splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        dur = d.get("duration")
        if dur is not None and dur > MAX_SHORT_SEC:
            continue
        link = d.get("url") or d.get("webpage_url")
        if link:
            found.append((d.get("view_count") or 0, link))
    found.sort(reverse=True)
    links = [link for _, link in found[:max_results]]

    def one(link: str) -> VideoStats | None:
        try:
            return video_info(link)
        except VideoError as e:
            log.warning("metadata failed for %s: %s", link, e)
            return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        stats = [s for s in pool.map(one, links) if s]
    return rank(stats)


def download(url: str, out_dir: str) -> str:
    # Shorts come as separate video and audio streams; keyframes need the video stream only.
    template = os.path.join(out_dir, "video.%(ext)s")
    _ytdlp(["-f", "bv*[height<=720]/b", "-o", template, "--no-playlist", url], timeout=240)
    for name in os.listdir(out_dir):
        if name.startswith("video."):
            return os.path.join(out_dir, name)
    raise VideoError("download finished but no video file was written")


def keyframe_times(duration: float, n: int) -> list[float]:
    n = max(1, n)
    return [round((i + 0.5) * duration / n, 2) for i in range(n)]


def keyframes(path: str, duration: float, n: int = 6, width: int = 540) -> list[tuple[float, bytes]]:
    import imageio_ffmpeg

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    frames = []
    with tempfile.TemporaryDirectory() as tmp:
        for i, t in enumerate(keyframe_times(duration, n)):
            out = os.path.join(tmp, f"f{i}.jpg")
            subprocess.run([ffmpeg, "-nostdin", "-loglevel", "error", "-ss", str(t), "-i", path, "-frames:v", "1",
                            "-vf", f"scale={width}:-2", "-q:v", "4", "-y", out],
                           capture_output=True, stdin=subprocess.DEVNULL, timeout=60)
            if os.path.exists(out):
                frames.append((t, open(out, "rb").read()))
    return frames


def captions(url: str, max_chars: int = 6000) -> tuple[str | None, str]:
    """YouTube captions (manual first, then auto). Returns (text with timestamps, note)."""
    vid = video_id(url)
    if not vid:
        return None, "captions: only YouTube links have them here"
    try:
        from youtube_transcript_api import YouTubeTranscriptApi

        api = YouTubeTranscriptApi()
        listing = api.list(vid)
        chosen = None
        for t in listing:
            if not t.is_generated:
                chosen = t
                break
        if chosen is None:
            chosen = next(iter(listing))
        fetched = chosen.fetch()
        lines = [f"[{s.start:.1f}s] {s.text}" for s in fetched.snippets]
        text = "\n".join(lines)[:max_chars]
        kind = "auto-generated" if chosen.is_generated else "manual"
        return text, f"captions: {chosen.language_code}, {kind}"
    except Exception as e:  # no captions, disabled, blocked
        return None, f"captions: none ({type(e).__name__})"
