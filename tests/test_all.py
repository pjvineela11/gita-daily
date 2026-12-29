import datetime
import json
import os
import re
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

from gita import bank, instagram, net, video, youtube


class Bank(unittest.TestCase):
    def test_rows_complete_and_in_the_right_script(self):
        rows = bank.verses()
        self.assertEqual(len({r["ref"] for r in rows}), len(rows))
        for r in rows:
            for k, v in r.items():
                self.assertTrue(v and v.strip(), (r["ref"], k))
                if k.endswith("_te"):
                    self.assertIsNone(re.search("[\u0900-\u0963]", v), (r["ref"], k))
                if k.endswith("_hi"):
                    self.assertIsNone(re.search("[\u0c00-\u0c7f]", v), (r["ref"], k))

    def test_assets_exist_with_credit(self):
        for kind in ("backgrounds", "music"):
            for a in bank.assets(kind):
                self.assertTrue((bank.ROOT / "assets" / kind / a["file"]).exists(), a["file"])
                self.assertTrue(a["credit"] and a["source"] and a["license"])

    def test_two_full_rounds_of_planning(self):
        self.assertGreaterEqual(len(bank.verses()), 365)
        state, n = {"days": {}}, len(bank.verses())
        start = datetime.date(2027, 1, 1)
        days = [(start + datetime.timedelta(i)).isoformat() for i in range(2 * n)]
        plans = [bank.plan(state, d, ["te", "hi"]) for d in days]
        refs = [p["verse"] for p in plans]
        self.assertEqual(len(set(refs[:n])), n)
        self.assertEqual(refs[n:2 * n], refs[:n])
        for a, b in zip(plans, plans[1:]):
            for page in ("te", "hi"):
                for k in ("image", "music"):
                    self.assertNotEqual(a["pages"][page][k], b["pages"][page][k])
        self.assertIs(bank.plan(state, days[-1], ["te", "hi"]), plans[-1])

    def test_all_text_fits(self):
        doc = video.document("".join(video.cards_html(v, p) for v in bank.verses() for p in ("te", "hi")))
        self.assertEqual([b for b in video.check_fit(doc) if b[2] != "false" or int(b[1]) < 40], [])

    def test_caption_limits_and_credit(self):
        for v in bank.verses():
            for p in ("te", "hi"):
                for a in [max(bank.assets("backgrounds"), key=lambda x: len(x["credit"]))]:
                    for m in [max(bank.assets("music"), key=lambda x: len(x["credit"]))]:
                        title, text = video.captions(v, p, a["file"], m["file"])
                        self.assertLessEqual(len(title), 100)
                        self.assertLessEqual(len(text), 2200)
                        self.assertLessEqual(len(text.encode()), 5000)
                        self.assertNotRegex(title + text, "[<>]")
                        self.assertIn(m["credit"], text)
                        self.assertIn(a["credit"], text)
                        self.assertIn("with the help of AI", text)
                        self.assertIn("follow or subscribe", text)
                        self.assertIn("#BhagavadGita", text)


class FakeApi(BaseHTTPRequestHandler):
    log, drop, publish_lost, no_label = [], False, False, False
    uploaded = 0

    def reply(self, code, body=None, headers=()):
        self.send_response(code)
        for h in headers:
            self.send_header(*h)
        self.end_headers()
        if body is not None:
            self.wfile.write(json.dumps(body).encode())

    def handle_any(self):
        n = int(self.headers.get("Content-Length") or 0)
        data, c = self.rfile.read(n), type(self)
        c.log.append((self.command, self.path.split("?")[0], self.headers.get("Content-Range"), data[:300]))
        if self.path.startswith("/upload"):
            return self.reply(200, {}, [("Location", f"http://127.0.0.1:{self.server.server_port}/session")])
        if self.path == "/session":
            if self.headers["Content-Range"].startswith("bytes */"):
                return self.reply(308, headers=[("Range", "bytes=0-3")])
            if c.drop:
                c.drop = False
                return self.reply(503, {})
            return self.reply(200, {"id": "yt1"})
        if self.path.startswith("/fb/me/assigned_instagram_accounts"):
            return self.reply(200, {"data": [{"id": "6", "username": "other"}, {"id": "7", "username": "x"}]})
        if c.no_label and b"is_ai_generated" in data:
            return self.reply(400, {"error": {"message": "Param is_ai_generated is not supported"}})
        if "/me" in self.path and "publish" not in self.path and "media" not in self.path:
            return self.reply(200, {"user_id": "7", "username": "x"})
        if self.path.endswith("/7/media"):
            return self.reply(200, {"id": "bad" if b"first" in data else "good"})
        if self.path.endswith("/media_publish"):
            return self.reply(500 if c.publish_lost else 200, {"id": "ig1"})
        code = "ERROR" if "/bad" in self.path else "PUBLISHED" if c.publish_lost and any(
            l[1].endswith("media_publish") for l in c.log) else "FINISHED"
        return self.reply(200, {"status_code": code})

    do_GET = do_POST = do_PUT = handle_any

    def log_message(self, *_):
        pass


class Posting(unittest.TestCase):
    """Runs the real posting code against a pretend YouTube and Instagram on this computer."""

    def setUp(self):
        FakeApi.log, FakeApi.drop, FakeApi.publish_lost, FakeApi.no_label = [], False, False, False
        self.server = HTTPServer(("127.0.0.1", 0), FakeApi)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{self.server.server_port}"
        for m in (mock.patch.object(youtube, "API", base), mock.patch.object(instagram, "API", base),
                  mock.patch.object(instagram, "UNIFIED", base + "/fb"),
                  mock.patch("time.sleep")):
            m.start()
            self.addCleanup(m.stop)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def clip(self):
        f = tempfile.NamedTemporaryFile(suffix=".mp4", delete=False)
        f.write(b"0123456789")
        f.close()
        self.addCleanup(os.unlink, f.name)
        return Path(f.name)

    def test_youtube_upload(self):
        self.assertEqual(youtube.upload("t", self.clip(), "గీత", "d", "te"), "yt1")

    def test_youtube_resumes_instead_of_uploading_twice(self):
        FakeApi.drop = True
        self.assertEqual(youtube.upload("t", self.clip(), "t", "d", "te"), "yt1")
        self.assertEqual(sum(l[1].startswith("/upload") for l in FakeApi.log), 1)
        self.assertEqual(FakeApi.log[-1][2:], ("bytes 4-9/10", b"456789"))

    def test_instagram_uses_second_address_when_first_fails(self):
        self.assertEqual(instagram.publish("IGt", "x", ["http://first", "http://second"], "c"), "ig1")
        self.assertTrue(any(b"is_ai_generated=true" in l[3] for l in FakeApi.log))

    def test_instagram_lost_answer_is_not_posted_twice(self):
        FakeApi.publish_lost = True
        self.assertEqual(instagram.publish("IGt", "x", ["http://second"], "c"), "container:good")
        self.assertEqual(sum(l[1].endswith("media_publish") for l in FakeApi.log), 1)

    def test_instagram_rejection_is_an_error(self):
        with self.assertRaises(RuntimeError):
            instagram.publish("IGt", "x", ["http://first"], "c")

    def test_unified_login_posts_to_the_named_account(self):
        self.assertEqual(instagram.publish("EAAt", "x", ["http://first", "http://second"], "c"), "ig1")
        self.assertTrue(all(l[1].startswith("/fb/") for l in FakeApi.log))
        self.assertTrue(any(l[1] == "/fb/7/media_publish" for l in FakeApi.log))

    def test_a_key_for_another_account_never_posts(self):
        for key in ("IGt", "EAAt"):
            with self.assertRaisesRegex(RuntimeError, "not @someone"):
                instagram.publish(key, "someone", ["http://second"], "c")
        self.assertFalse(any("media" in l[1] for l in FakeApi.log))

    def test_posts_without_the_ai_label_if_meta_refuses_it(self):
        FakeApi.no_label = True
        self.assertEqual(instagram.publish("EAAt", "x", ["http://second"], "c"), "ig1")


class DailyRun(unittest.TestCase):
    def test_rerun_posts_only_what_failed(self):
        import runpy, sys
        calls = []
        def yt(*a):
            calls.append("yt" + a[4]); return "y"
        def ig(*a):
            calls.append("ig")
            if calls.count("ig") == 1: raise RuntimeError("down")
            return "i"
        envs = {k: "x" for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN_TE", "YT_REFRESH_TOKEN_HI",
                                 "IG_TOKEN_TE", "IG_TOKEN_HI")}
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, envs), \
             mock.patch.object(bank, "STATE", Path(d) / "state.json"), mock.patch.object(video, "render"), \
             mock.patch.object(youtube, "access_token", return_value="t"), mock.patch.object(youtube, "upload", yt), \
             mock.patch.object(instagram, "publish", ig), \
             mock.patch("gita.hosting.publish_files", lambda ps: {str(p): ["u"] for p in ps}), \
             mock.patch.object(sys, "argv", ["gita", "run", "--date", "2027-01-01"]):
            codes = []
            for _ in range(3):
                with self.assertRaises(SystemExit) as e:
                    runpy.run_module("gita", run_name="__main__")
                codes.append(e.exception.code)
        self.assertEqual(codes, [1, 0, 0])
        self.assertEqual(calls, ["ytte", "ig", "ythi", "ig", "ig"])


if __name__ == "__main__":
    unittest.main()
