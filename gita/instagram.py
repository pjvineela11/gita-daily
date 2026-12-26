"""Publish a Reel through the Instagram API with Instagram Login."""
import os
import time

from .net import ApiError, call

HOST = "https://graph.instagram.com"
API = f"{HOST}/{os.environ.get('IG_API_VERSION') or 'v25.0'}"


def account(token):
    return call("Instagram account lookup", f"{API}/me",
                {"fields": "user_id,username", "access_token": token}, method="GET")[2]


def refresh(token):
    """Swap a 60-day token for a new 60-day token. Returns (token, days left)."""
    out = call("Instagram token refresh", f"{HOST}/refresh_access_token",
               {"grant_type": "ig_refresh_token", "access_token": token}, method="GET")[2]
    return out["access_token"], out["expires_in"] // 86400


def _status(token, container):
    return call("Instagram status", f"{API}/{container}",
                {"fields": "status_code,status", "access_token": token}, method="GET")[2]


def publish(token, video_urls, caption, wait=10, tries=60):
    """Instagram downloads the video itself, so each address must be public. Tries them in order."""
    user = account(token)["user_id"]
    problems = []
    for url in video_urls:
        try:
            box = call("Instagram upload", f"{API}/{user}/media", {
                "media_type": "REELS", "video_url": url, "caption": caption[:2200],
                "share_to_feed": "true", "is_ai_generated": "true", "access_token": token})[2]["id"]
        except ApiError as e:
            problems.append(str(e))
            continue
        state = {}
        for _ in range(tries):
            state = _status(token, box)
            if state.get("status_code") != "IN_PROGRESS":
                break
            time.sleep(wait)
        if state.get("status_code") != "FINISHED":
            problems.append(f"Instagram could not process the video: {state}")
            continue
        try:
            return call("Instagram publish", f"{API}/{user}/media_publish",
                        {"creation_id": box, "access_token": token}, timeout=120)[2]["id"]
        except (ApiError, OSError):
            # The answer may have been lost after the Reel went live, so look before failing.
            time.sleep(wait)
            if _status(token, box).get("status_code") == "PUBLISHED":
                return f"container:{box}"
            raise
    raise RuntimeError("; ".join(problems))
