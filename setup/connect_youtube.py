"""Sign in to one YouTube channel and save its login for GitHub.

Usage: python3 setup/connect_youtube.py te   (then again with: hi)
Needs the client JSON downloaded from Google Cloud, saved as .secrets/google_client.json
"""
import base64
import hashlib
import http.server
import json
import os
import secrets
import sys
import urllib.parse
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from gita.net import call  # noqa: E402
from gita.youtube import channel  # noqa: E402

SCOPES = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly"


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in ("te", "hi"):
        sys.exit(__doc__)
    page, folder = sys.argv[1], ROOT / ".secrets"
    source = folder / "google_client.json"
    if not source.exists():
        sys.exit(f"Save the Google client JSON as {source} first.")
    client = json.loads(source.read_text())["installed"]
    state, verifier, got = secrets.token_urlsafe(24), secrets.token_urlsafe(64), {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
            ok = q.get("state") == state
            if ok:
                got.update(q)
            self.send_response(200 if ok else 400)
            self.end_headers()
            self.wfile.write(b"Done. You can close this tab." if ok else b"Not the expected sign-in.")

        def log_message(self, *_):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    back = f"http://127.0.0.1:{server.server_port}"
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": client["client_id"], "redirect_uri": back, "response_type": "code", "scope": SCOPES,
        "access_type": "offline", "prompt": "consent select_account", "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256"})
    print(f"Opening Google sign-in. Choose the channel for '{page}'.\nIf no page opens, visit:\n{url}")
    webbrowser.open(url)
    while not got:
        server.handle_request()
    if "code" not in got:
        sys.exit(f"Google did not sign in: {got.get('error')}")
    tokens = call("Google sign-in", "https://oauth2.googleapis.com/token", {
        "client_id": client["client_id"], "client_secret": client["client_secret"], "code": got["code"],
        "code_verifier": verifier, "redirect_uri": back, "grant_type": "authorization_code"})[2]
    out = folder / f"YT_{page}.txt"
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(f"YT_CLIENT_ID\n{client['client_id']}\n\nYT_CLIENT_SECRET\n{client['client_secret']}\n\n"
                f"YT_REFRESH_TOKEN_{page.upper()}\n{tokens['refresh_token']}\n")
    print(f"\nSigned in to channel: {channel(tokens['access_token'])}\n"
          f"If that is the wrong channel, run this again.\nCopy the values in {out} into GitHub secrets.")


main()
