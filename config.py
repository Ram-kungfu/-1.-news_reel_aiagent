"""सारी सेटिंग्स environment variables से।"""
import os


def env(key: str, default: str = "") -> str:
    return (os.getenv(key) or default).strip()


CHANNEL_NAME = env("CHANNEL_NAME", "वर्ल्ड चैनल लेटेस्ट न्यूज़")
TTS_VOICE = env("TTS_VOICE", "hi-IN-MadhurNeural")

IG_USER_ID = env("IG_USER_ID")
IG_TOKEN = env("IG_TOKEN")
IG_GRAPH_VERSION = env("IG_GRAPH_VERSION", "v27.0")

TG_BOT_TOKEN = env("TG_BOT_TOKEN")
TG_CHAT_ID = env("TG_CHAT_ID")

SEEN_FILE = env("SEEN_FILE", "seen_hashes.json")
OUT_FILE = env("MP4_PATH", "reel.mp4")

FONT_HINDI = env("FONT_HINDI", "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf")
FONT_LATIN = env("FONT_LATIN", "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf")

SEEN_KEEP = 2000
MAX_NEWS = 6          # एक रील में ज़्यादा से ज़्यादा खबरें
MAX_AGE_HOURS = 36    # इससे पुरानी खबर नहीं

_BASE = "https://news.google.com/rss"
_HI = "?hl=hi&gl=IN&ceid=IN:hi"
_SECTION = _BASE + "/headlines/section/topic/{}" + _HI

TOPIC_FEEDS = [
    ("भारत", _BASE + _HI),
    ("विश्व", _SECTION.format("WORLD")),
    ("व्यापार", _SECTION.format("BUSINESS")),
    ("टेक्नोलॉजी", _SECTION.format("TECHNOLOGY")),
    ("खेल", _SECTION.format("SPORTS")),
    ("मनोरंजन", _SECTION.format("ENTERTAINMENT")),
]
