#!/bin/sh
# Start the dashboard server unless it already answers (called from cron at boot and every 5 min).
cd "$(dirname "$0")/.." || exit 1
curl -fs -m 5 -o /dev/null http://127.0.0.1:8787/weather.png && exit 0
# Not answering: clear any hung copy, then start fresh.
pkill -f "Python server.py" 2>/dev/null; sleep 1
nohup .venv/bin/python server.py >> logs/server.log 2>&1 &
echo "$(date) started server" >> logs/watchdog.log
