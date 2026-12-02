"""Storyboard frames for a series, one consistent character: frame 1 is generated first and then
attached to every other frame as the reference. Image model on any OpenRouter-compatible endpoint."""
from __future__ import annotations

import base64
import io
import json
import os
import re
import time
import urllib.error
import urllib.request

DEFAULT_MODEL = "google/gemini-nano-banana-2.1"
API = "https://openrouter.ai/api/v1/chat/completions"


class StoryboardError(Exception):
    pass


def validate(series: dict) -> list[dict]:
    if not isinstance(series, dict):
        raise StoryboardError("series must be a JSON object")
    missing = [k for k in ("anchor_prompt", "hero", "episodes") if not series.get(k)]
    if missing:
        raise StoryboardError("series is missing: " + ", ".join(missing))
    card = (series.get("hero") or {}).get("character_card")
    if not card:
        raise StoryboardError("series.hero.character_card is required: it keeps the character the same")
    eps = [e for e in series["episodes"] if isinstance(e, dict) and (e.get("frame_prompt") or e.get("synopsis"))]
    if not eps:
        raise StoryboardError("series.episodes needs at least one item with frame_prompt")
    return eps


def frame_prompt(series: dict, ep: dict, with_reference: bool) -> str:
    text = ("Create one cinematic still frame, vertical 9:16, for an animated short series.\n"
            f"Style and setting: {series['anchor_prompt']}\n"
            f"Main character (must look exactly the same in every frame): {series['hero']['character_card']}\n"
            f"This frame: {ep.get('frame_prompt') or ep.get('synopsis')}\n"
            "Polished feature-animation quality, rich lighting, no text, no logos, no watermark, no real people.")
    if with_reference:
        text += ("\nThe attached image is frame 1 of the same series: keep the character, the clothes, "
                 "the companions and the art style identical.")
    return text


def _call(key: str, model: str, content: list) -> tuple[bytes, float]:
    body = {"model": model, "messages": [{"role": "user", "content": content}],
            "modalities": ["image", "text"], "image_config": {"aspect_ratio": "9:16"},
            # without a cap OpenRouter reserves the cost of the longest possible answer (HTTP 402 on small balances)
            "max_tokens": 2048}
    req = urllib.request.Request(API, data=json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        r = json.load(urllib.request.urlopen(req, timeout=240))
    except urllib.error.HTTPError as e:
        try:  # OpenRouter explains itself, e.g. "requires at least $1.00 in balance for image output"
            msg = json.loads(e.read().decode("utf-8", "replace"))["error"]["message"][:240]
        except Exception:
            msg = ""
        raise StoryboardError(f"image model HTTP {e.code}" + (f": {msg}" if msg else "")) from None
    except urllib.error.URLError as e:
        raise StoryboardError(f"image model unreachable ({type(e.reason).__name__})") from None
    imgs = (r.get("choices") or [{}])[0].get("message", {}).get("images") or []
    if not imgs:
        raise StoryboardError("the image model returned no image")
    data = imgs[0]["image_url"]["url"].split(",", 1)[1]
    return base64.b64decode(data), float((r.get("usage") or {}).get("cost") or 0)


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "series"


def render(series: dict, out_dir: str, key: str, max_frames: int = 6, model: str = DEFAULT_MODEL) -> dict:
    eps = validate(series)[: max(1, min(int(max_frames), 8))]
    os.makedirs(out_dir, exist_ok=True)
    paths, cost, ref = [], 0.0, None
    for i, ep in enumerate(eps, start=1):
        content = [{"type": "text", "text": frame_prompt(series, ep, ref is not None)}]
        if ref is not None:
            content.append({"type": "image_url", "image_url": {"url": ref}})
        png, c = _call(key, model, content)
        cost += c
        path = os.path.join(out_dir, f"ep{i}.png")
        with open(path, "wb") as f:
            f.write(png)
        paths.append(path)
        if ref is None:
            ref = "data:image/png;base64," + base64.b64encode(png).decode()
    sheet = contact_sheet(paths, os.path.join(out_dir, "storyboard.jpg"))
    return {"frames": paths, "sheet": sheet, "cost_usd": round(cost, 4), "model": model}


def contact_sheet(paths: list[str], out: str, height: int = 420) -> str:
    from PIL import Image

    ims = [Image.open(p).convert("RGB") for p in paths]
    ims = [im.resize((int(im.width * height / im.height), height)) for im in ims]
    gap = 10
    sheet = Image.new("RGB", (sum(im.width for im in ims) + gap * (len(ims) - 1), height), (12, 16, 26))
    x = 0
    for im in ims:
        sheet.paste(im, (x, 0))
        x += im.width + gap
    sheet.save(out, quality=82)
    return out


def sheet_bytes(path: str, max_width: int = 1400) -> bytes:
    from PIL import Image

    im = Image.open(path)
    if im.width > max_width:
        im = im.resize((max_width, int(im.height * max_width / im.width)))
    buf = io.BytesIO()
    im.convert("RGB").save(buf, format="JPEG", quality=80)
    return buf.getvalue()


def default_out_dir(series: dict) -> str:
    base = os.environ.get("AVF_OUTPUT_DIR") or os.path.join(os.path.expanduser("~"), "ai-video-factory-storyboards")
    return os.path.join(base, f"{time.strftime('%Y%m%d-%H%M%S')}-{slug(series.get('series_title', ''))}")
