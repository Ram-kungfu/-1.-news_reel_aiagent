import os

import requests

import config as C


def post_reel(video: str, caption: str) -> str:
    page = os.getenv("FB_PAGE_ID", "").strip()
    if not page:
        return "Facebook छोड़ा: FB_PAGE_ID नहीं है"
    api = f"https://graph.facebook.com/{C.IG_GRAPH_VERSION}/{page}/video_reels"
    auth = {"Authorization": f"OAuth {C.IG_TOKEN}"}
    try:
        r = requests.post(api, headers=auth, data={"upload_phase": "start"}, timeout=60)
        r.raise_for_status()
        info = r.json()
        with open(video, "rb") as f:
            r = requests.post(
                info["upload_url"], data=f, timeout=300,
                headers={**auth, "offset": "0", "file_size": str(os.path.getsize(video))})
        r.raise_for_status()
        r = requests.post(api, headers=auth, timeout=90, data={
            "upload_phase": "finish", "video_id": info["video_id"],
            "video_state": "PUBLISHED", "description": caption})
        r.raise_for_status()
        return "✅ Facebook पर रील भेज दी गई"
    except (requests.RequestException, KeyError, ValueError) as exc:
        detail = getattr(getattr(exc, "response", None), "text", type(exc).__name__)
        return f"⚠️ Facebook पोस्ट विफल: {detail[:300]}"
