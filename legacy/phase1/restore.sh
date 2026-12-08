#!/bin/sh
# Turn the screensaver back on and redraw the home screen.
DIR=/mnt/us/einkdisplay
{
  echo "--- $(date) restore"
  lipc-set-prop com.lab126.powerd preventScreenSaver 0
  lipc-set-prop com.lab126.appmgrd start app://com.lab126.booklet.home
} >>"$DIR/show.log" 2>&1
