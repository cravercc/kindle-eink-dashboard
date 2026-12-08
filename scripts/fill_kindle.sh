#!/bin/sh
# Fill the Kindle's storage so OTA updates can't download (leaves ~70 MB free).
# Undo after the jailbreak:  rm -rf /Volumes/Kindle/fill_disk
VOL=${VOL:-/Volumes/Kindle}
DIR="$VOL/fill_disk"
TARGET_KB=${TARGET_KB:-71680}   # leave 70 MB free (guide says 50-90 MB)

[ -d "$VOL/system" ] || { echo "Kindle not mounted at $VOL"; exit 1; }
ls "$VOL"/update*.bin "$VOL"/*.partial 2>/dev/null && { echo "Delete pending update files above first"; exit 1; }
mkdir -p "$DIR"
i=$(ls "$DIR" | wc -l | tr -d ' ')
for chunk in 1024 256 64 16 4 1; do   # MB
  while :; do
    free=$(df -k "$VOL" | awk 'NR==2{print $4}')
    [ $((free - chunk * 1024)) -ge "$TARGET_KB" ] || break
    i=$((i + 1))
    dd if=/dev/zero of="$DIR/fill_$i" bs=1m count=$chunk 2>/dev/null || { echo "write failed at fill_$i"; exit 1; }
    echo "fill_$i: ${chunk} MB, $((free / 1024)) MB was free"
  done
done
sync
df -h "$VOL"
