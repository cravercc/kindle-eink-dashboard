"""Access-key routing in server.py.

    .venv/bin/python -m unittest discover tests
"""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import server  # noqa: E402


def route(path, client="192.168.1.50", key=""):
    h = server.Handler.__new__(server.Handler)        # no socket needed to test routing
    h.path, h.client_address = path, (client, 50000)
    with mock.patch.dict(os.environ, {"KINDLE_KEY": key}):
        return h.route()


class RouteTest(unittest.TestCase):
    def test_no_key_configured(self):
        self.assertEqual(route("/weather.png?theme=light"), "/weather.png")

    def test_key_required(self):
        self.assertEqual(route("/s3cret/spending.png?theme=light", key="s3cret"), "/spending.png")
        self.assertEqual(route("/s3cret/mode", key="s3cret"), "/mode")
        self.assertIsNone(route("/spending.png", key="s3cret"))
        self.assertIsNone(route("/wrong/spending.png", key="s3cret"))
        self.assertIsNone(route("/s3cre/spending.png", key="s3cret"))

    def test_mini_itself_needs_no_key(self):
        self.assertEqual(route("/weather.png", client="127.0.0.1", key="s3cret"), "/weather.png")

    def test_odd_paths_dont_crash(self):
        for p in ("", "/", "*", "//", "/s3cret"):
            route(p, key="s3cret")


if __name__ == "__main__":
    unittest.main()
