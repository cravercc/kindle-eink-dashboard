#!/bin/sh
# Dashboard loop: every 15 minutes, download the image from the Mac and draw it full-screen.
# Stops the Kindle UI while running (so the status bar can't draw over the image).
#
# Day/night: every minute it asks the Mac for GET /mode ("day right", "night right"...).
#   night -> front light off (the weather keeps updating every 15 minutes).
#   day   -> front light back to the remembered level.
# Brightness: tap the bottom-left corner (dimmer) or bottom-right corner (brighter), as seen
#   with the Kindle standing sideways. The level is remembered in einkdisplay/light_level.
# Theme: tap the top-left corner to switch white-on-black / black-on-white (einkdisplay/theme).
# Screen: tap the top-right corner to switch weather / card spending; it stays on the chosen
#   screen until tapped again (einkdisplay/view).
#   Every tap is logged with its raw coordinates, to check the corner mapping.
#
# Runs from a copy in RAM (/var/tmp/einkdash) because plugging the Kindle into a computer
# takes /mnt/us away from the Kindle. It redraws the cached image every minute,
# so anything that clears the screen (USB plug/unplug, charger) is repaired within a minute.
#
# Exit: press the power button (restores the normal Kindle). The button is read straight from
# its input device, because the screensaver block stops powerd from announcing the press.
# Fallback: hold power ~20 s to reboot.

SRC=/mnt/us/einkdisplay
RUN=/var/tmp/einkdash

# First launch from /mnt/us: copy everything to RAM and re-exec from there.
if [ "$(dirname "$0")" != "$RUN" ]; then
  mkdir -p "$RUN"
  cp "$SRC/dash_loop.sh" "$SRC/server_url" /mnt/us/libkh/bin/fbink "$RUN/"
  for f in current.png light_level theme view; do [ -s "$SRC/$f" ] && cp "$SRC/$f" "$RUN/"; done
  exec /bin/sh "$RUN/dash_loop.sh"
fi

URL=$(cat "$RUN/server_url")
BASE="${URL%/*}"
INTERVAL=900          # fetch every 15 min
REDRAW=60             # repaint the cached image / check the mode every minute
IMG="$RUN/current.png"
LEVEL_FILE="$RUN/light_level"
THEME_FILE="$RUN/theme"
VIEW_FILE="$RUN/view"
LOG="$RUN/dash.log"
PIDFILE=/var/tmp/einkdash.pid
HELPERS_PIDFILE=/var/tmp/einkdash.helpers.pid   # touch + power-button readers
FBINK="$RUN/fbink"
STEP=2                # brightness change per tap (0-24)
MODE=""               # day | night (unknown until the Mac answers)

log() {
  echo "$(date '+%m-%d %H:%M:%S') $*" >>"$LOG"
  # Mirror the log to /mnt/us when it's available, so it can be read over USB.
  [ -d "$SRC" ] && cp "$LOG" "$SRC/dash.log" 2>/dev/null
}

restore_ui() {
  log "restoring Kindle UI"
  [ -n "$WATCH_PID" ] && kill "$WATCH_PID" 2>/dev/null
  kill $(cat "$HELPERS_PIDFILE" 2>/dev/null) 2>/dev/null
  lipc-set-prop com.lab126.powerd flIntensity "$(level)" 2>/dev/null
  lipc-set-prop com.lab126.powerd preventScreenSaver 0
  start lab126_gui 2>/dev/null || start framework 2>/dev/null
  rm -f "$PIDFILE" "$HELPERS_PIDFILE"
  exit 0
}
trap restore_ui TERM INT

draw()  { "$FBINK" -q -c -f -g file="$1" >>"$LOG" 2>&1; }    # full flashing refresh
paint() { "$FBINK" -q -g file="$1" >>"$LOG" 2>&1; }          # quiet repaint, no flash
note()  { "$FBINK" -q -y -2 -m "$1" >>"$LOG" 2>&1; }

# ---------------------------------------------------------------- front light

level() {  # remembered daytime level, default 12
  l=$(cat "$LEVEL_FILE" 2>/dev/null | tr -dc '0-9')
  echo "${l:-12}"
}

set_level() {  # set_level N: remember and apply
  l=$1; [ "$l" -lt 0 ] && l=0; [ "$l" -gt 24 ] && l=24
  echo "$l" >"$LEVEL_FILE"
  [ -d "$SRC" ] && cp "$LEVEL_FILE" "$SRC/light_level" 2>/dev/null
  lipc-set-prop com.lab126.powerd flIntensity "$l" >>"$LOG" 2>&1
  log "front light -> $l (reads back $(lipc-get-prop com.lab126.powerd flIntensity 2>/dev/null))"
}

theme() { [ "$(cat "$THEME_FILE" 2>/dev/null)" = light ] && echo light || echo dark; }
view() { [ "$(cat "$VIEW_FILE" 2>/dev/null)" = spending ] && echo spending || echo weather; }
img_url() {  # the chosen screen in the chosen theme
  u="$BASE/$(view).png"
  [ "$(theme)" = light ] && u="$u?theme=light"
  echo "$u"
}

toggle_view() {
  [ "$(view)" = spending ] && v=weather || v=spending
  echo "$v" >"$VIEW_FILE"
  [ -d "$SRC" ] && cp "$VIEW_FILE" "$SRC/view" 2>/dev/null
  log "screen -> $v"
  if get "$(img_url)" "$IMG"; then keep "$IMG"; draw "$IMG"
  else note "Can't reach the Mac - try again in a minute"; fi
}

toggle_theme() {
  [ "$(theme)" = light ] && t=dark || t=light
  echo "$t" >"$THEME_FILE"
  [ -d "$SRC" ] && cp "$THEME_FILE" "$SRC/theme" 2>/dev/null
  log "theme -> $t"
  if get "$(img_url)" "$IMG"; then keep "$IMG"; draw "$IMG"
  else note "Can't reach the Mac - theme changes at the next update"; fi
}

# ---------------------------------------------------------------- touch

touch_dev() {  # the input device that reports multi-touch positions (ABS_MT_POSITION_X, bit 53)
  pick=""
  for d in /sys/class/input/event*; do
    caps=$(cat "$d/device/capabilities/abs" 2>/dev/null)
    log "input ${d##*/}: $(cat "$d/device/name" 2>/dev/null) abs=[$caps]"
    [ -n "$pick" ] && continue
    set -- $caps
    # Words are 32-bit, most significant first; bit 53 = bit 21 of the second-to-last word.
    if [ $# -ge 2 ]; then eval "w=\${$(($# - 1))}"; bit=21
    elif [ ${#1} -gt 8 ]; then w=$1; bit=53            # 64-bit words
    else continue; fi
    [ $(( (0x$w >> bit) & 1 )) = 1 ] && pick="/dev/input/${d##*/}"
  done
  echo "${pick:-/dev/input/event1}"
}

tapped() {  # tapped RAW_X RAW_Y (portrait panel coordinates)
  # Turn panel coordinates into what you see with the Kindle on its side (1448 x 1072).
  if [ "$(cat "$RUN/usb_side" 2>/dev/null)" = left ]; then lx=$((1447 - $2)); ly=$1
  else lx=$2; ly=$((1071 - $1)); fi
  night=$( [ "$(cat "$RUN/mode" 2>/dev/null)" = night ] && echo 1 )
  if [ "$ly" -lt 250 ] && [ "$lx" -lt 320 ]; then toggle_theme; act=theme
  elif [ "$ly" -lt 250 ] && [ "$lx" -ge 1128 ]; then toggle_view; act=screen
  elif [ "$ly" -ge 820 ] && { [ "$lx" -lt 320 ] || [ "$lx" -ge 1128 ]; } && [ -n "$night" ]; then
    act="ignored (light stays off at night)"
  elif [ "$ly" -ge 820 ] && [ "$lx" -lt 320 ]; then set_level $(( $(level) - STEP )); act=dimmer
  elif [ "$ly" -ge 820 ] && [ "$lx" -ge 1128 ]; then set_level $(( $(level) + STEP )); act=brighter
  else act=none; fi
  log "tap raw $1,$2 -> seen $lx,$ly: $act"
}

touch_loop() {  # touch_loop DEVICE
  dev=$1; x=""; y=""; down=0; fails=0; first=1
  # Keep the device open for good: events that arrive while it's closed are lost.
  exec 3<"$dev" || { log "touch: can't open $dev"; return; }
  while :; do
    # One input_event (32-bit ARM: 16 bytes) -> 8 unsigned 16-bit words:
    # sec sec usec usec type code value_lo value_hi
    set -- $(dd bs=16 count=1 <&3 2>/dev/null | od -An -tu2)
    if [ $# -lt 8 ]; then
      fails=$((fails + 1)); [ $fails -eq 5 ] && log "touch: can't read $dev"; sleep 2; continue
    fi
    [ $first = 1 ] && { log "first event from ${dev##*/}: $*"; first=0; }
    type=$5; code=$6; val=$7
    # The kernel only reports a position when it changes, so keep the last x/y across taps
    # (a second tap on the same spot sends no new position). Act once per finger lift.
    if [ "$type" = 3 ]; then                                   # EV_ABS
      case "$code" in
        53|0) x=$val ;;                                        # ABS_MT_POSITION_X / ABS_X
        54|1) y=$val ;;                                        # ABS_MT_POSITION_Y / ABS_Y
        57) if [ "$val" = 65535 ]; then                        # ABS_MT_TRACKING_ID -1: finger up
              [ "$down" = 1 ] && [ -n "$x" ] && [ -n "$y" ] && tapped "$x" "$y"; down=0
            else down=1; fi ;;
      esac
    elif [ "$type" = 1 ] && [ "$code" = 330 ]; then           # BTN_TOUCH
      if [ "$val" = 0 ]; then
        [ "$down" = 1 ] && [ -n "$x" ] && [ -n "$y" ] && tapped "$x" "$y"; down=0
      else down=1; fi
    fi
  done
}

power_loop() {  # power_loop DEVICE: power button pressed -> back to the normal Kindle
  dev=$1
  exec 3<"$dev" || { log "power: can't open $dev"; return; }
  while :; do
    set -- $(dd bs=16 count=1 <&3 2>/dev/null | od -An -tu2)
    [ $# -ge 8 ] || { sleep 2; continue; }
    if [ "$5" = 1 ] && [ "$6" = 116 ] && [ "$7" = 1 ]; then   # EV_KEY KEY_POWER pressed
      log "power button pressed (${dev##*/})"
      kill -TERM $$                                          # $$ = the main loop
      return
    fi
  done
}

# ---------------------------------------------------------------- network

wifi_up() {
  lipc-set-prop com.lab126.cmd wirelessEnable 1 2>/dev/null
  i=0
  while [ $i -lt 30 ]; do
    [ "$(lipc-get-prop com.lab126.wifid cmState 2>/dev/null)" = "CONNECTED" ] && return 0
    sleep 2; i=$((i + 1))
  done
  return 1
}

get() {  # get URL FILE
  rm -f "$2.tmp"
  if command -v curl >/dev/null 2>&1; then
    curl -fsS -m 30 -o "$2.tmp" "$1" >>"$LOG" 2>&1
  else
    wget -q -T 30 -O "$2.tmp" "$1" >>"$LOG" 2>&1
  fi && [ -s "$2.tmp" ] && mv "$2.tmp" "$2"
}

keep() { [ -d "$SRC" ] && cp "$1" "$SRC/" 2>/dev/null; true; }   # save a copy on /mnt/us

refresh() {
  if wifi_up && get "$(img_url)" "$IMG"; then
    keep "$IMG"; draw "$IMG"; log "drew new image"
  else
    log "fetch failed (wifi: $(lipc-get-prop com.lab126.wifid cmState 2>/dev/null))"
    [ -s "$IMG" ] && draw "$IMG"
    note "Can't reach the Mac - showing last image"
  fi
}

check_mode() {  # ask the Mac whether it's day or night; switch if it changed
  m=""
  if [ "$(lipc-get-prop com.lab126.wifid cmState 2>/dev/null)" = "CONNECTED" ] && get "$BASE/mode" "$RUN/mode.txt"; then
    set -- $(cat "$RUN/mode.txt"); m=$1; [ -n "$2" ] && echo "$2" >"$RUN/usb_side"
  fi
  [ -z "$m" ] && m=${MODE:-day}          # Mac unreachable: stay as we are (day if unknown)
  [ "$m" = "$MODE" ] && return 1
  MODE=$m; echo "$m" >"$RUN/mode"
  log "mode -> $m"
  if [ "$m" = night ]; then
    lipc-set-prop com.lab126.powerd flIntensity 0 >>"$LOG" 2>&1
    log "front light off for the night"
  else
    set_level "$(level)"
    refresh
  fi
  return 0
}

# ---------------------------------------------------------------- start

# Replace any earlier copy (e.g. one stalled by a USB connection).
if [ -f "$PIDFILE" ]; then
  old=$(cat "$PIDFILE")
  [ "$old" != "$$" ] && kill -9 "$old" 2>/dev/null && log "replaced old loop $old"
  pkill -f "lipc-wait-event com.lab126.powerd goingToScreenSaver" 2>/dev/null
fi
[ -f "$HELPERS_PIDFILE" ] && kill -9 $(cat "$HELPERS_PIDFILE") 2>/dev/null
echo $$ >"$PIDFILE"
log "=== start, url=$URL"

lipc-set-prop com.lab126.powerd preventScreenSaver 1
sleep 5                      # let the scriptlet close first
stop lab126_gui 2>/dev/null || stop framework 2>/dev/null
sleep 3

# Power button -> powerd announces the screensaver -> put the normal Kindle back.
( lipc-wait-event com.lab126.powerd goingToScreenSaver >/dev/null 2>&1; kill -TERM $$ ) &
WATCH_PID=$!

# Listen for taps on every input device except the power button (touch_dev logs them all;
# its pick goes first). Whichever one reports positions drives the brightness.
pids=""
TDEV=$(touch_dev)
for dev in $TDEV $(ls /dev/input/event* 2>/dev/null | grep -v "^$TDEV\$"); do
  case "$(cat /sys/class/input/${dev##*/}/device/name 2>/dev/null)" in *[Pp]ower*) continue;; esac
  touch_loop "$dev" & pids="$pids $!"
done
log "listening for taps on: $TDEV (picked) + others"
# The power button may come from either power device; listen to both.
for d in /sys/class/input/event*; do
  case "$(cat "$d/device/name" 2>/dev/null)" in
    *[Pp]ower*) power_loop "/dev/input/${d##*/}" & pids="$pids $!"; log "power button: listening on ${d##*/}";;
  esac
done
echo "$pids" >"$HELPERS_PIDFILE"

wifi_up
check_mode && [ "$MODE" = day ] || refresh    # day switch already drew; night needs a draw
next=$(( $(date +%s) / INTERVAL * INTERVAL + INTERVAL + 20 ))   # next quarter hour + 20 s
while :; do
  sleep $REDRAW &
  wait $!
  [ "$(date +%M)" = 00 ] && log "alive: mode=$MODE light=$(lipc-get-prop com.lab126.powerd flIntensity 2>/dev/null) wifi=$(lipc-get-prop com.lab126.wifid cmState 2>/dev/null) battery=$(lipc-get-prop com.lab126.powerd battLevel 2>/dev/null)% charging=$(lipc-get-prop com.lab126.powerd isCharging 2>/dev/null)"
  # Day/night switch (light off, or light back on + fresh image); otherwise the usual cycle.
  check_mode && { next=$(( $(date +%s) / INTERVAL * INTERVAL + INTERVAL + 20 )); continue; }
  if [ "$(date +%s)" -ge "$next" ]; then
    refresh
    next=$(( $(date +%s) / INTERVAL * INTERVAL + INTERVAL + 20 ))
  else
    [ -s "$IMG" ] && paint "$IMG"
  fi
done
