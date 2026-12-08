# Jailbreak: this Kindle

- **Model:** Paperwhite 4 (10th gen, 2018). Serial prefix `G000PP`. Screen 1072x1448, 300 ppi
- **Firmware:** 5.18.1.1.1
- **Method:** **Sanctuary** - https://kindlemodding.org/jailbreaking/Sanctuary/
  (the Sanctuary credits list testing on a PW4 running 5.18.1.1.1, and a
  separate write-up reports the same device and firmware working)

Before starting, confirm the method with the wizard: https://kindlemodding.org/jailbreak-wizard.html

## Done from the Mac
- [x] Checked for pending update files (`update*.bin`) in the Kindle root: none
- [x] Filled storage to about 70 MB free (`scripts/fill_kindle.sh`, into `fill_disk/`) so an
      OTA update can't download while Wi-Fi is on

## On the Kindle (only you can do these)
1. Eject and unplug. In **Settings -> Device Options -> Device Info**, check free space is
   **90 MB or less**.
2. Turn Wi-Fi **on**. Sanctuary needs it until the very last step.
3. Go to **3 dots -> Web Browser** and open `http://sanctuary.skyvincent.com/scroll`
   (it must be **http**, not https).
   - A scroll bar appears on the right side of the screen. That's normal. The check is
     about what it **looks like**: compare it with the **two example images** on the
     Sanctuary guide page. Matching the **left** example = compatible, keep going. Matching
     the **right** example = not compatible; stop and tell Claude (the guide's fix would be a
     firmware downgrade, which isn't possible on this device without a jailbreak).
   - Do this check **after** the storage is filled, because Wi-Fi has to be on for it.
4. Open `http://sanctuary.skyvincent.com/`. It scans for **up to 20 minutes**, then shows
   an **ID**.
5. Type the ID exactly (only 0-9 and A-F; zeros are zeros) and tap **Connect**.
6. Wait for **"Downloads Done"** at the top, with popups for `appreg.db`, `appreg.db.bak`
   and `privesc.sh`.
7. Close the browser with the **X** at the top right. **Leave Wi-Fi on.**
8. Go to **3 dots -> Settings -> Help -> Getting Started**. You should see the text
   *"Application Errors are expected and may be ignored!"*

Sanctuary blocks updates itself once it finishes. Leave Airplane Mode on anyway unless
you need Wi-Fi.

## Result: jailbroken (2026-12-05)
Seen over USB afterwards:
- `documents/JAILBROKEN.txt`: "You are jailbroken! (jb.sh v2.6.0)"
- `privesc_marker.txt`: `uid=0 euid=0`, so it ran with root access
- `libkh/bin/fbink` installed. The system log shows the hotfix loader (`*.run_hotfix`)
  registered
- Still on 5.18.1.1.1, with no update files in the root

**Update block confirmed** (Eink_Diagnostics): `/usr/bin/otaupd` and `/usr/bin/otav3` were
renamed to `*.bck`, and both jobs are `stop/waiting`. Then `fill_disk/` was deleted, leaving
6.0 GB free. To update or factory reset later, restore the binaries first (Jobman can manage
this).

Screen (from diagnostics): 1072x1448 visible, 8-bit grayscale (Y8), framebuffer line length
1088. `fbink -g file=...` draws the PNG fine; `fbink -e` segfaults, so don't use it.

## Next
- KUAL is **obsolete** on modern jailbreaks. The jailbreak pre-installs **KPM**, a
  package manager. On the Kindle, type each of these in the home-screen search bar and
  press Enter:
  `;kpm update`, then `;kpm install jobman`. Jobman manages the update block.
- The display add-on is installed as scriptlets (see README.md)
- ~~Delete `fill_disk/` once the update block is confirmed~~ (done)
