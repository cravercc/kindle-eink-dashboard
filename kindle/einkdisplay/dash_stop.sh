#!/bin/sh
# Stop the dashboard loop and bring back the normal Kindle.
PIDFILE=/var/tmp/einkdash.pid
[ -f "$PIDFILE" ] && kill -TERM "$(cat "$PIDFILE")" 2>/dev/null
sleep 2
lipc-set-prop com.lab126.powerd preventScreenSaver 0
start lab126_gui 2>/dev/null || start framework 2>/dev/null
rm -f "$PIDFILE"
