"""config.py: example values overridden by config.json.

    .venv/bin/python -m unittest discover tests
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import card  # noqa: E402
import config  # noqa: E402


class ConfigTest(unittest.TestCase):
    def with_config(self, data):
        f = Path(tempfile.mkdtemp()) / "config.json"
        f.write_text(json.dumps(data))
        return mock.patch.object(config, "FILE", f)

    def test_partial_override_keeps_example_values(self):
        with self.with_config({"card": {"monthly_target": 900}}):
            cfg = config.load()
        self.assertEqual(cfg["card"]["monthly_target"], 900)
        self.assertEqual(cfg["card"]["closing_day"], json.loads(config.EXAMPLE.read_text())["card"]["closing_day"])
        self.assertIn("lat", cfg["location"])

    def test_single_sender_string_becomes_list(self):
        with self.with_config({"card": {"alert_senders": "alerts.bank.test"}}):
            self.assertEqual(card.settings()["senders"], ["alerts.bank.test"])


if __name__ == "__main__":
    unittest.main()
