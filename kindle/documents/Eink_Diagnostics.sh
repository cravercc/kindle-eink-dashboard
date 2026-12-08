#!/bin/sh
# Scriptlet: writes system info to /mnt/us/einkdisplay/diag.txt so Claude can read it over USB.
OUT=/mnt/us/einkdisplay/diag.txt
{
  echo "=== $(date)"; id; cat /etc/prettyversion.txt 2>/dev/null; uname -a
  echo "=== screen"; eips -i 2>&1 | head -20
  echo "=== framebuffer"; cat /sys/class/graphics/fb0/virtual_size /sys/class/graphics/fb0/bits_per_pixel 2>&1
  echo "=== fbink"; /mnt/us/libkh/bin/fbink -e 2>&1 | head -20
  echo "=== OTA binaries (renamed = blocked)"; ls -la /usr/bin/otaupd* /usr/bin/otav3* 2>&1
  echo "=== OTA jobs"; ls /etc/upstart/ 2>/dev/null | grep -i ota; status otaupd 2>&1; status otav3 2>&1
  echo "=== free space"; df -h /mnt/us 2>&1
} >"$OUT" 2>&1
