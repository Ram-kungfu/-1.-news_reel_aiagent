import io
import os
import random

import requests
from PIL import Image, ImageOps

QUERIES = {
    "भारत": "india city", "विश्व": "world globe", "व्यापार": "stock market",
    "टेक्नोलॉजी": "technology", "खेल": "sports stadium", "मनोरंजन": "cinema",
}


def get(label: str):
    key = os.getenv("PEXELS_API_KEY", "").strip()
    if not key:
        return None
    try:
        r = requests.get(
            "https://api.pexels.com/v1/search", headers={"Authorization": key}, timeout=30,
            params={"query": QUERIES.get(label, "newspaper"),
                    "orientation": "landscape", "per_page": 30})
        r.raise_for_status()
        p = random.choice(r.json()["photos"])
        data = requests.get(p["src"]["large2x"], timeout=30)
        data.raise_for_status()
        img = Image.open(io.BytesIO(data.content)).convert("RGB")
        return ImageOps.fit(img, (1080, 700)), p["photographer"]
    except (requests.RequestException, KeyError, IndexError, ValueError, OSError) as exc:
        print("फ़ोटो नहीं मिली:", type(exc).__name__)
        return None
