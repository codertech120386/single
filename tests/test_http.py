"""The service end to end: a real server on a free port, real HTTP requests."""
import json
import threading
import time
import unittest
import urllib.error
import urllib.request

import app


class HTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = app.ThreadingServer(("127.0.0.1", 0), app.Handler)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        app._ballast.clear()

    def get(self, path):
        try:
            with urllib.request.urlopen(self.base + path, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_healthz(self):
        code, body = self.get("/healthz")
        self.assertEqual(code, 200)
        self.assertTrue(body["ok"])
        self.assertEqual(body["service"], app.NAME)

    def test_info_counts_requests(self):
        _, a = self.get("/info")
        _, b = self.get("/info")
        self.assertGreater(b["requests"], a["requests"])

    def test_mem_holds_and_releases(self):
        _, body = self.get("/mem?mb=8")
        self.assertEqual(body["allocated_mb"], 8)
        self.assertGreaterEqual(body["held_mb"], 8)
        _, body = self.get("/mem/release")
        self.assertEqual(body["held_mb"], 0)

    def test_sick_then_recovers(self):
        self.get("/sick?ms=300")
        code, body = self.get("/healthz")
        self.assertEqual(code, 503)
        self.assertTrue(body["sick"])
        time.sleep(0.4)
        self.assertEqual(self.get("/healthz")[0], 200)

    def test_unknown_path(self):
        code, body = self.get("/nope")
        self.assertEqual(code, 404)
        self.assertEqual(body["path"], "/nope")


if __name__ == "__main__":
    unittest.main()
