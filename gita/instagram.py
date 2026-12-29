"""Publish a Reel through the Instagram API.

Meta apps made since late 2026 use "Unified login" (graph.facebook.com, one key can cover several accounts).
Older apps use "Instagram login" (graph.instagram.com, keys start with IG and last 60 days). Both work here.
"""
import os
import time

from .net import ApiError, call

HOST = "https://graph.instagram.com"
API = f"{HOST}/{os.environ.get('IG_API_VERSION') or 'v25.0'}"
UNIFIED = f"https://graph.facebook.com/{os.environ.get('FB_API_VERSION') or 'v27.0'}"


def renewable(token):
    """Only the older Instagram-login keys can be renewed with refresh()."""
    return token.startswith("IG")


def _api(token):
    return API if renewable(token) else UNIFIED


def account(token, username):
    """Return the id of `username`. Stops if the key is for another account, so pages never get mixed up."""
    if renewable(token):
        me = call("Instagram account lookup", f"{API}/me",
                  {"fields": "user_id,username", "access_token": token}, method="GET")[2]
        found = {me["username"]: me["user_id"]}
    else:
        rows = call("Instagram account lookup", f"{UNIFIED}/me/assigned_instagram_accounts",
                    {"fields": "id,username", "limit": "100", "access_token": token}, method="GET")[2].get("data", [])
        found = {r["username"]: r["id"] for r in rows}
    if username not in found:
        raise RuntimeError(f"this key is for {', '.join('@' + u for u in found) or 'no Instagram account'}, not @{username}")
    return found[username]


def refresh(token):
    """Swap a 60-day token for a new 60-day token. Returns (token, days left)."""
    out = call("Instagram token refresh", f"{HOST}/refresh_access_token",
               {"grant_type": "ig_refresh_token", "access_token": token}, method="GET")[2]
    return out["access_token"], out["expires_in"] // 86400


def _status(token, container):
    return call("Instagram status", f"{_api(token)}/{container}",
                {"fields": "status_code,status", "access_token": token}, method="GET")[2]


def publish(token, username, video_urls, caption, wait=10, tries=60):
    """Instagram downloads the video itself, so each address must be public. Tries them in order."""
    user, api = account(token, username), _api(token)
    problems = []
    for url in video_urls:
        try:
            fields = {"media_type": "REELS", "video_url": url, "caption": caption[:2200],
                      "share_to_feed": "true", "is_ai_generated": "true", "access_token": token}
            try:
                box = call("Instagram upload", f"{api}/{user}/media", fields)[2]["id"]
            except ApiError as e:
                if "is_ai_generated" not in e.body:
                    raise
                del fields["is_ai_generated"]  # not offered to this login type; the caption still says AI was used
                box = call("Instagram upload", f"{api}/{user}/media", fields)[2]["id"]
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
            return call("Instagram publish", f"{api}/{user}/media_publish",
                        {"creation_id": box, "access_token": token}, timeout=120)[2]["id"]
        except (ApiError, OSError):
            # The answer may have been lost after the Reel went live, so look before failing.
            time.sleep(wait)
            if _status(token, box).get("status_code") == "PUBLISHED":
                return f"container:{box}"
            raise
    raise RuntimeError("; ".join(problems))
