#!/bin/sh
# Scriptlet: start the weather dashboard (refreshes every 15 min).
# To exit: press the power button. If that ever fails, hold power ~40 s to restart the Kindle.
nohup /bin/sh /mnt/us/einkdisplay/dash_loop.sh >/dev/null 2>&1 &
