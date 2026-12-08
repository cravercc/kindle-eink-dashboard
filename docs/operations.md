# Operations

## Running the server unattended

`scripts/ensure_running.sh` starts `server.py` unless it already answers on
`http://127.0.0.1:8787/weather.png`. On the Mac mini it runs from cron (a LaunchAgent needs the
user logged in at the screen):

```
@reboot $HOME/eink-display/scripts/ensure_running.sh
*/5 * * * * $HOME/eink-display/scripts/ensure_running.sh
0 6 * * * cd $HOME/eink-display && .venv/bin/python forecast_check.py log >> logs/forecast_check.log 2>&1
```

Logs: `logs/server.log`, `logs/watchdog.log`. Reserve the server's IP in the router so the
Kindle's `server_url` stays valid.

## Deploying changes

```bash
rsync -a --exclude-from=.gitignore --exclude=.git ./ server:eink-display/
ssh server 'pkill -f "Python server.py"; ~/eink-display/scripts/ensure_running.sh'
```

`.env`, `config.json` and the token are excluded: create them on the server once.

## Settings that change while running

- `config.json`: card target, closing day and alert senders are re-read every render; location
  needs a server restart.
- `display.json` (made on first run, see `light.py`): front-light hours, which side the Kindle's
  USB port faces, layout, demo mode. Re-read on every request.

## Demo mode

`.venv/bin/python demo.py on` makes the Kindle's spending screen show `spending_demo.py`'s
made-up numbers (for photos); `demo.py off` goes back. Tap the top-right corner twice to see it.

## Card data

```bash
.venv/bin/python card.py show              # summary of the current cycle
.venv/bin/python card.py sync              # fetch new alert emails now
.venv/bin/python card.py import FILE.csv   # history export from the card site
.venv/bin/python card.py reparse           # re-read recorded alerts after a parser fix
```

Alerts the parser doesn't recognise are kept in `data/unparsed/` to teach it new formats.

## Kindle

- Logs: `einkdisplay/dash.log` over USB (taps with raw coordinates, mode changes, hourly
  "alive" lines with battery and Wi-Fi state).
- `Eink_Diagnostics` writes screen, firmware and update-block info to `einkdisplay/diag.txt`.
- If the power button ever fails to exit, hold it about 20 seconds to reboot.
