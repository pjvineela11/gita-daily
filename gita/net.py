"""Small HTTP helper on the standard library. Errors never include tokens."""
import json
import urllib.error
import urllib.parse
import urllib.request


class ApiError(Exception):
    def __init__(self, where, status, body):
        super().__init__(f"{where} failed (HTTP {status}): {body[:500]}")
        self.status, self.body = status, body


def call(where, url, params=None, data=None, headers=None, method=None, timeout=60):
    """Return (status, headers, parsed JSON or {}). `params` is sent as a form body unless GET."""
    if params is not None:
        encoded = urllib.parse.urlencode(params)
        if method == "GET":
            url += "?" + encoded
        else:
            data = encoded.encode()
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw, status, hdrs = r.read(), r.status, r.headers
    except urllib.error.HTTPError as e:
        if e.code == 308:  # YouTube's "keep sending" answer during an upload
            return 308, e.headers, {}
        raise ApiError(where, e.code, e.read().decode("utf-8", "replace")) from None
    try:
        return status, hdrs, json.loads(raw or b"{}")
    except ValueError:
        return status, hdrs, {}
