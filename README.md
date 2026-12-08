# Kindle e-ink dashboard: weather and card spending

A jailbroken 2018 Kindle Paperwhite turned into an always-on e-ink display on the kitchen
counter. A small Python server on a home Mac mini renders two screens every 15 minutes, and the
Kindle pulls whichever one is selected:

- **Weather**: readings from a backyard weather station, a 5-day forecast, and any active
  National Weather Service alert.
- **Spending**: this billing cycle's credit card spending against a monthly target, the pace
  it's on, the last six cycles, and the latest purchases. The goal is simply to make spending
  visible, so it gets noticed (and trimmed) before the statement arrives.

| On the counter | |
|---|---|
| ![The Kindle showing the weather screen](docs/images/photo_weather.jpg) | ![The Kindle showing the spending screen with demo data](docs/images/photo_spending.jpg) |

The rendered screens (the spending numbers here and in the photo are made-up demo data):

| Weather | Spending (demo data) |
|---|---|
| ![Weather screen](docs/images/weather.png) | ![Spending screen](docs/images/spending.png) |

Tap the top-left corner for black-on-white:

| | |
|---|---|
| ![Weather, light theme](docs/images/weather_light.png) | ![Spending, light theme](docs/images/spending_light.png) |

## How it works

```mermaid
flowchart LR
    subgraph Internet
        AW[Ambient Weather<br/>station API]
        OM[Open-Meteo<br/>forecast]
        NWS[NWS alerts]
        GM[Gmail API<br/>read-only]
    end
    Bank[Card issuer] -- purchase / credit /<br/>statement alerts --> Box[(Dedicated<br/>alerts mailbox)]
    Box --- GM
    subgraph Home network
        Mini[Mac mini<br/>server.py :8787<br/>renders PNGs every 15 min]
        Kindle[Kindle Paperwhite<br/>dash_loop.sh]
    end
    AW & OM & NWS & GM --> Mini
    Kindle -- "GET /weather.png, /spending.png, /mode" --> Mini
```

- **The server does all the work.** `server.py` fetches data, draws 1448x1072 grayscale PNGs with
  Pillow, rotates them for the panel, and serves them on the home network. The Kindle only
  downloads an image and draws it with [FBInk](https://github.com/NiLuJe/FBInk), so the device
  side is one POSIX shell script that runs on the Kindle's busybox.
- **Spending without bank APIs.** Many card issuers block aggregators like Plaid. Instead, the
  issuer's own alert emails (a purchase alert for every charge of $1 or more, merchant-credit
  alerts, statement-ready emails) go to a **mailbox used only for those alerts**. `card.py` reads
  it with a **read-only** Gmail API token, parses each alert into a record, and computes the
  cycle summary. A transaction CSV exported from the card's website can be imported for history;
  it's treated as the authority for the days it covers.
- **Touch input in plain shell.** The Kindle's normal UI is stopped while the dashboard runs, so
  `dash_loop.sh` reads `/dev/input/event*` itself: it picks the multitouch device from its
  capability bits, decodes raw 16-byte `input_event` structs with `dd | od`, and maps panel
  coordinates to the rotated screen. Corners do things:

  | Corner (Kindle on its side) | Action |
  |---|---|
  | Top left | Black-on-white / white-on-black |
  | Top right | Weather / spending (stays until tapped again) |
  | Bottom left / right | Front light dimmer / brighter (remembered) |
  | Power button | Exit back to the normal Kindle |

- **Night mode.** Every minute the Kindle asks `GET /mode`; the front light goes off overnight
  and comes back at the remembered level in the morning, while the screen keeps updating.

## Privacy and security

This handles real financial data, so the design keeps it small and local:

- The Gmail token has the `gmail.readonly` scope and belongs to a mailbox that only receives
  card alerts, so a leaked token exposes those alerts and nothing else. No IMAP app password
  (which would grant full mailbox access) is needed.
- Card data stays on the server in `data/card.json` (mode 600). Nothing is sent anywhere except
  the API calls above.
- The image server listens on the home network only. Setting `KINDLE_KEY` makes it answer only
  `/<key>/...` paths, so other devices on the Wi-Fi can't read the spending screen.
- Secrets live in `.env` and personal settings in `config.json`; both are git-ignored, with
  `.env.example` and `config.example.json` committed instead. The screenshots above are rendered
  from the example location and made-up spending (`scripts/screenshots.py`).

## Setup

**Server** (macOS or Linux, Python 3.9+):

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp config.example.json config.json    # your location, alert sender, target, statement closing day
cp .env.example .env                  # weather station keys, Gmail token path
.venv/bin/python server.py            # serves on port 8787
```

**Card alerts:**

1. Create a mailbox just for alerts, and point the card issuer's alerts at it (or forward only
   the issuer's alert emails to it with a filter).
2. In Google Cloud, create an OAuth client of type *Desktop app* with the Gmail API enabled.
3. Run `.venv/bin/python card.py auth client_secret.json` and sign in **as the alerts mailbox**.
   This writes `.gmail_token.json`.
4. Optional: `.venv/bin/python card.py import export.csv` for history, then `card.py show`.

**Kindle:**

1. Jailbreak it (this one used [Sanctuary](https://kindlemodding.org/jailbreaking/Sanctuary/) on
   a Paperwhite 4 with firmware 5.18.1.1.1; see [JAILBREAK.md](JAILBREAK.md)).
2. Copy `kindle/einkdisplay/` to the Kindle's `einkdisplay/` folder and
   `kindle/documents/*.sh` to `documents/`. Copy `server_url.example` to `server_url`, pointing
   at the server (with `/<KINDLE_KEY>` before `/weather.png` if you set one).
3. Open the **Eink_Start_Weather** "book" on the Kindle. Press the power button to exit.

More in [docs/operations.md](docs/operations.md): running the server unattended, deploying, demo
mode, logs.

## Repository layout

| Path | What |
|---|---|
| `server.py` | Render loop and HTTP server for the Kindle |
| `weather.py`, `weather_landscape.py` | Weather data, and the landscape screen (the portrait original is still in `weather.py`) |
| `card.py` | Alert-email sync, parsing, CSV import, billing-cycle summary, one-time OAuth |
| `spending.py`, `spending_demo.py` | Spending screen, and its made-up demo data |
| `light.py` | Day/night schedule and display settings (`display.json`) |
| `config.py` | Settings (`config.json` over `config.example.json`) and `.env` loading |
| `demo.py` | Switch the Kindle's spending screen to demo data and back |
| `forecast_check.py` | Grades Open-Meteo and NWS forecasts against the station |
| `kindle/` | Device side: `dash_loop.sh` and the scriptlets |
| `assets/icons/` | Lucide weather icons as PNGs (`scripts/export_icons.swift`) |
| `tests/` | Unit tests: alert parsing, merchant names, billing cycles, config, server routing |
| `legacy/` | The first milestone: a static test image |

## Tests

```bash
.venv/bin/python -m unittest discover tests
```

The parser tests use synthetic emails modeled on real alerts, including the cases that once
produced wrong merchant names (`WWW.CVS.COM`, HTML entities in plain-text mail, Shopify's `SP `
prefix).

## Known limits

- Purchase alerts report **authorizations**. A tip added later, a gas-station hold or a reversed
  charge keeps its authorized amount until a CSV import replaces those days.
- Merchant names come from the card network's descriptor and are cleaned up heuristically.
- The Kindle stays awake with Wi-Fi on, so it lives on its charger.

## Credits

Weather data from [Open-Meteo](https://open-meteo.com/) (CC BY 4.0) and the
[National Weather Service](https://www.weather.gov/documentation/services-web-api); station data
from [Ambient Weather](https://ambientweather.docs.apiary.io/). Icons from
[Lucide](https://lucide.dev) (ISC, see `assets/icons/LICENSE`). Screen drawing with
[FBInk](https://github.com/NiLuJe/FBInk). Layout based on a design mock by my son.
