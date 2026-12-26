"""YouTube upload with the Data API's resumable protocol."""
import json
import time
from pathlib import Path

from .net import ApiError, call

API = "https://www.googleapis.com"


def access_token(client_id, client_secret, refresh_token):
    try:
        return call("YouTube sign-in", "https://oauth2.googleapis.com/token", {
            "client_id": client_id, "client_secret": client_secret,
            "refresh_token": refresh_token, "grant_type": "refresh_token"})[2]["access_token"]
    except ApiError as e:
        if "invalid_grant" in e.body:
            raise RuntimeError("YouTube sign-in expired or was revoked. Set the Google app to 'In production', "
                               "then run setup/connect_youtube.py again.") from None
        raise


def channel(token):
    items = call("YouTube channel lookup", f"{API}/youtube/v3/channels", {"part": "snippet", "mine": "true"},
                 headers={"Authorization": f"Bearer {token}"}, method="GET")[2].get("items", [])
    if not items:
        return None
    s = items[0]["snippet"]
    return f"{s['title']} ({s['customUrl']})" if s.get("customUrl") else s["title"]


def upload(token, path, title, description, lang, privacy="public"):
    body = Path(path).read_bytes()
    size = len(body)
    meta = {"snippet": {"title": title, "description": description, "categoryId": "27",
                        "defaultLanguage": lang, "defaultAudioLanguage": lang},
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False}}
    _, headers, _ = call(
        "YouTube upload start", f"{API}/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        data=json.dumps(meta).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8",
                 "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)})
    session, sent = headers["Location"], 0
    # After a dropped connection, ask how much arrived and continue from there.
    # Starting over could publish the same video twice.
    for attempt in range(6):
        try:
            if attempt:
                time.sleep(2 ** attempt)
                status, h, out = call("YouTube upload check", session, data=b"", method="PUT",
                                      headers={"Content-Range": f"bytes */{size}"})
                if status != 308:
                    return out["id"]
                sent = int(h["Range"].split("-")[1]) + 1 if h.get("Range") else 0
            status, _, out = call("YouTube upload", session, data=body[sent:], method="PUT", timeout=300,
                                  headers={"Content-Type": "video/mp4",
                                           "Content-Range": f"bytes {sent}-{size - 1}/{size}"})
            if status != 308:
                return out["id"]
        except ApiError as e:
            if e.status < 500:
                raise
        except OSError:
            pass
    raise RuntimeError("YouTube upload did not finish after 6 tries")
