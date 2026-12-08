"""Switch the Kindle's spending screen between your real numbers and the demo (made-up) data.

    .venv/bin/python demo.py on     # spending screen shows spending_demo.py's numbers
    .venv/bin/python demo.py off    # back to your real card data
    .venv/bin/python demo.py        # show which one is on

Redraws the spending image right away. On the Kindle, tap the top-right corner twice
(to weather and back) to see it now, or wait for the next 15-minute refresh.
"""
import json
import sys

import light
import server

if __name__ == "__main__":
    cfg = light.load()
    if len(sys.argv) > 1 and sys.argv[1] in ("on", "off"):
        cfg["demo"] = sys.argv[1] == "on"
        light.FILE.write_text(json.dumps(cfg, indent=2) + "\n")
        server.render_spending()
    print("spending screen:", "DEMO (made-up numbers)" if cfg.get("demo") else "your real data")
