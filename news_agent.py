"""हिंदी न्यूज़ रील एजेंट.

python news_agent.py                      -> खबरें लाओ, वीडियो बनाओ, पोस्ट करो
python news_agent.py --preview            -> सिर्फ़ वीडियो बनाओ (पोस्ट नहीं)
python news_agent.py --text "खबर 1 | खबर 2" -> अपनी लिखी खबरें
python news_agent.py --video my.mp4 --caption "..." -> तैयार वीडियो पोस्ट करो
"""
from __future__ import annotations

import argparse
import asyncio
import calendar
import hashlib
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import time

import edge_tts
import feedparser
import requests
from PIL import Image, ImageDraw, ImageFont, features

import config as C
import photos
import fb_reels

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("news-agent")

W, H = 1080, 1920


# ---------------------------------------------------------------- seen
def load_seen() -> list[str]:
    try:
        with open(C.SEEN_FILE, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def save_seen(new: list[str]) -> None:
    merged = list(dict.fromkeys(load_seen() + new))[-C.SEEN_KEEP:]
    tmp = C.SEEN_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(merged, f)
    os.replace(tmp, C.SEEN_FILE)


# ---------------------------------------------------------------- news
def fetch_news() -> list[dict]:
    seen = set(load_seen())
    items: list[dict] = []
    for topic, url in C.TOPIC_FEEDS:
        if len(items) >= C.MAX_NEWS:
            break
        try:
            res = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
            res.raise_for_status()
            entries = feedparser.parse(res.content).entries
        except requests.RequestException as exc:
            log.warning("फ़ीड नहीं खुली (%s): %s", topic, exc)
            continue
        for e in entries:
            when = e.get("published_parsed")
            if when and time.time() - calendar.timegm(when) > C.MAX_AGE_HOURS * 3600:
                continue
            raw = e.get("title", "").strip()
            title, sep, source = raw.rpartition(" - ")
            if not sep:
                title, source = raw, ""
            if len(title) < 12:
                continue
            digest = hashlib.sha256(title.lower().encode()).hexdigest()[:16]
            if digest in seen:
                continue
            seen.add(digest)
            items.append({"topic": topic, "title": title, "source": source, "hash": digest})
            log.info("[%s] %s", topic, title)
            break
    return items


def manual_items(text: str) -> list[dict]:
    titles = [t.strip() for t in text.split("|") if t.strip()]
    return [{"topic": "ताज़ा खबर", "title": t, "source": "", "hash": ""} for t in titles[:C.MAX_NEWS]]


# ---------------------------------------------------------------- slides
def font_for(word: str, size: int) -> ImageFont.FreeTypeFont:
    path = C.FONT_LATIN if re.search(r"[A-Za-z]", word) else C.FONT_HINDI
    return ImageFont.truetype(path, size, layout_engine=ImageFont.Layout.RAQM)


def wrap(text: str, size: int, max_width: int) -> list[list[str]]:
    space = size * 0.3
    lines: list[list[str]] = [[]]
    width = 0.0
    for word in text.split():
        w = font_for(word, size).getlength(word)
        if lines[-1] and width + space + w > max_width:
            lines.append([])
            width = 0.0
        width += (space if lines[-1] else 0) + w
        lines[-1].append(word)
    return lines


def draw_block(d: ImageDraw.ImageDraw, text: str, y: int, size: int, color: str) -> int:
    """बीच में संरेखित, कई लाइनों वाला टेक्स्ट; अगली y लौटाता है।"""
    space = size * 0.3
    for line in wrap(text, size, W - 140):
        widths = [font_for(w, size).getlength(w) for w in line]
        x = (W - sum(widths) - space * (len(line) - 1)) / 2
        for word, w in zip(line, widths):
            d.text((x, y), word, font=font_for(word, size), fill=color, anchor="ls")
            x += w + space
        y += int(size * 1.5)
    return y


def make_slide(path: str, label: str, headline: str, source: str) -> None:
    img = Image.new("RGB", (W, H), "#0f172a")
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, W, 330), fill="#b91c1c")
    draw_block(d, C.CHANNEL_NAME, 200, 54, "white")
    photo = photos.get(label)
    if photo:
        img.paste(photo[0], (0, 330))
        d.rectangle((0, 970, W, 1030), fill="#000000")
        draw_block(d, f"प्रतीकात्मक तस्वीर | Photo: {photo[1]} / Pexels", 1010, 28, "white")
    draw_block(d, label, 1130, 56, "#38bdf8")
    size = 68
    while size > 40 and len(wrap(headline, size, W - 140)) > 5:
        size -= 4
    draw_block(d, headline, 1240, size, "#fde047")
    if source:
        draw_block(d, f"स्रोत: {source}", 1730, 40, "#cbd5e1")
    img.save(path)


# ---------------------------------------------------------------- audio + video
def speak(text: str, out: str) -> None:
    for attempt in range(1, 4):
        try:
            asyncio.run(edge_tts.Communicate(text, C.TTS_VOICE, rate="+8%").save(out))
            if os.path.getsize(out) > 1024:
                return
        except Exception as exc:  # noqa: BLE001
            log.warning("TTS कोशिश %d विफल: %s", attempt, exc)
        time.sleep(3 * attempt)
    raise RuntimeError("आवाज़ नहीं बन पाई (TTS)")


def ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args], check=True)


def make_reel(items: list[dict], out: str) -> None:
    if not features.check("raqm"):
        raise RuntimeError("हिंदी मात्राओं के लिए libraqm/libfribidi0 चाहिए")
    slides = [("आज की मुख्य खबरें", "नमस्कार!", "",
               f"नमस्कार। {C.CHANNEL_NAME} में आपका स्वागत है। पेश हैं आज की मुख्य खबरें।")]
    slides += [(i["topic"], i["title"], i["source"], f"{i['topic']}। {i['title']}।") for i in items]
    slides.append(("धन्यवाद", "रोज़ की खबरों के लिए फ़ॉलो करें", "", "धन्यवाद। रोज़ की खबरों के लिए फ़ॉलो करें।"))

    with tempfile.TemporaryDirectory() as tmp:
        parts = []
        for n, (label, headline, source, speech) in enumerate(slides):
            png, mp3, mp4 = (os.path.join(tmp, f"{n:02d}.{x}") for x in ("png", "mp3", "mp4"))
            make_slide(png, label, headline, source)
            speak(speech, mp3)
            ffmpeg("-loop", "1", "-framerate", "30", "-i", png, "-i", mp3,
                   "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage",
                   "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-ar", "48000",
                   "-ac", "2", "-shortest", mp4)
            parts.append(mp4)
        listing = os.path.join(tmp, "list.txt")
        with open(listing, "w") as f:
            f.writelines(f"file '{p}'\n" for p in parts)
        ffmpeg("-f", "concat", "-safe", "0", "-i", listing, "-c", "copy",
               "-movflags", "+faststart", out)
    log.info("रील तैयार: %s", out)


# ---------------------------------------------------------------- publish
def check(res: requests.Response) -> dict:
    if not res.ok:
        raise RuntimeError(f"Instagram {res.status_code}: {res.text[:500]}")
    return res.json()


def publish(video: str, caption: str) -> str:
    if not (C.IG_USER_ID and C.IG_TOKEN):
        raise RuntimeError("IG_USER_ID या IG_TOKEN नहीं है")
    api = f"https://graph.facebook.com/{C.IG_GRAPH_VERSION}"
    auth = {"Authorization": f"OAuth {C.IG_TOKEN}"}

    cid = check(requests.post(f"{api}/{C.IG_USER_ID}/media", headers=auth, data={
        "media_type": "REELS", "upload_type": "resumable",
        "caption": caption[:2200], "share_to_feed": "true"}, timeout=90))["id"]

    with open(video, "rb") as f:
        check(requests.post(
            f"https://rupload.facebook.com/ig-api-upload/{C.IG_GRAPH_VERSION}/{cid}",
            headers={**auth, "offset": "0", "file_size": str(os.path.getsize(video))},
            data=f, timeout=300))

    for _ in range(60):
        status = check(requests.get(f"{api}/{cid}", headers=auth,
                                    params={"fields": "status_code,status"}, timeout=30))
        if status.get("status_code") == "FINISHED":
            break
        if status.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"वीडियो प्रोसेस नहीं हुआ: {status}")
        time.sleep(5)
    else:
        raise RuntimeError("प्रोसेसिंग में बहुत समय लगा")

    return check(requests.post(f"{api}/{C.IG_USER_ID}/media_publish", headers=auth,
                               data={"creation_id": cid}, timeout=90))["id"]


def telegram(message: str, video: str | None = None) -> None:
    if not (C.TG_BOT_TOKEN and C.TG_CHAT_ID):
        return
    base = f"https://api.telegram.org/bot{C.TG_BOT_TOKEN}"
    try:
        if video:
            with open(video, "rb") as f:
                requests.post(f"{base}/sendVideo", timeout=180, files={"video": f},
                              data={"chat_id": C.TG_CHAT_ID, "caption": message[:1024]}).raise_for_status()
        else:
            requests.post(f"{base}/sendMessage", timeout=30,
                          data={"chat_id": C.TG_CHAT_ID, "text": message[:4000]}).raise_for_status()
    except (OSError, requests.RequestException) as exc:
        # URL में टोकन होता है, इसलिए पूरा error नहीं छापते
        log.error("Telegram विफल: %s", type(exc).__name__)


# ---------------------------------------------------------------- main
def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--preview", action="store_true")
    p.add_argument("--text", default="")
    p.add_argument("--video", default="")
    p.add_argument("--caption", default="")
    a = p.parse_args()

    items: list[dict] = []
    video = a.video or C.OUT_FILE
    try:
        if not a.video:
            items = manual_items(a.text) if a.text.strip() else fetch_news()
            if not items:
                telegram("ℹ️ कोई नई खबर नहीं मिली, आज रील नहीं बनी।")
                log.warning("कोई नई खबर नहीं")
                return 0
            make_reel(items, video)

        caption = a.caption or "\n".join(
            [C.CHANNEL_NAME, ""]
            + [f"• {i['title']}" + (f" ({i['source']})" if i["source"] else "") for i in items]
        ) + "\n\n#News #HindiNews #Reels"

        if a.preview:
            telegram(f"👀 प्रीव्यू\n{caption}", video)
            return 0

        media_id = publish(video, caption)
        save_seen([i["hash"] for i in items if i["hash"]])
        telegram(fb_reels.post_reel(video, caption))
        telegram(f"✅ रील पोस्ट हो गई। ID: {media_id}")
        return 0
    except Exception as exc:  # noqa: BLE001
        log.exception("विफल: %s", exc)
        telegram(f"⚠️ रील पोस्ट नहीं हुई: {exc}")
        if os.path.exists(video):
            telegram("बैकअप वीडियो (हाथ से डाल सकते हैं)", video)
        return 1


if __name__ == "__main__":
    sys.exit(main())
