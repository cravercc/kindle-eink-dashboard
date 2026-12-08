#!/bin/sh
# Draw a PNG full-screen. Leaves the Kindle UI running (tap the screen to get it back).
# Usage: show.sh <image file in /mnt/us/einkdisplay>
DIR=/mnt/us/einkdisplay
IMG="$DIR/$1"
LOG="$DIR/show.log"
FBINK=/mnt/us/libkh/bin/fbink

echo "--- $(date) showing $IMG" >>"$LOG"
# Stop the screensaver replacing the image.
lipc-set-prop com.lab126.powerd preventScreenSaver 1 >>"$LOG" 2>&1
# Wait for the scriptlet to close and the home screen to redraw, then draw over it.
(
  sleep 5
  if [ -x "$FBINK" ]; then
    "$FBINK" -c -f -g file="$IMG" >>"$LOG" 2>&1   # -c clear, -f full flashing refresh
    echo "fbink exit: $?" >>"$LOG"
  else
    eips -c; eips -f -g "$IMG" >>"$LOG" 2>&1
    echo "eips exit: $?" >>"$LOG"
  fi
) >/dev/null 2>&1 &
