# CLAUDE.md

Patches, tools and notes for the firmware of the **FiiO SNOWSKY ECHO** (not the Echo Mini), V3.0.0.
The goal is to make the player reliable first, then nicer (there is a cyberpunk theme).

## Rules

- **Never commit firmware or anything extracted from it** (IMG, ZIP, unpacked images, decompiled
  code). It belongs to FiiO and this repo is public. Patch files may hold only the few bytes needed.
- **Never claim something works on the player unless a person tried it.** Confirmed so far:
  the default + Cyberpunk image installs, starts and shows the theme. 24/96 FLACs play without
  skipping and with full endings. Other formats and the GPT patch are not confirmed; say so in docs and `_about` texts.
- **Do not put modules 0 and 1 changes in the default build.** They run at boot, and an update also
  overwrites the backup copy, so a mistake there can brick the player. Offer them as separate patches.
- Test the exact IMG that is handed out, not a similar one.
- In docs keep confirmed facts apart from guesses. Add new knowledge about the OS to
  `docs/OS-NOTES.md`; it is meant to be enough for a rewrite one day.

## Layout

| Path | What |
|---|---|
| `tools/echofw.py` | info / verify / unpack / pack / apply; fixes the checksum |
| `tools/emu/playtest.py` | plays a FLAC or WAV through the real decoder code and checks every sample |
| `tools/emu/cardtest.py` | runs the real filesystem code on virtual SD cards |
| `patches/*.json` | strings, images and code patches (`offset`, `old`, `new` bytes) |
| `themes/cyberpunk/build.py` | draws the theme from the user's own IMG into a git-ignored folder; also checks it |
| `patches/src/` | assembly source for patches that add code |
| `docs/OS-NOTES.md` | how the OS works: modules, mailbox, boot, files, addresses |
| `docs/FORMAT.md` | IMG file layout |
| `design/ui-preview.html` | clickable sketch of the own firmware's screens and controls, 480x222 |
| `docs/FINDINGS.md` | bugs found, with causes and status |

## Build and test

```sh
pip install -r requirements.txt unicorn capstone
python tools/echofw.py apply ECHOV300.IMG patches/playback-skip-fix.json \
    patches/flac-last-block-fix.json patches/en-text-fixes.json out/ECHOV300.IMG
python tools/echofw.py verify out/ECHOV300.IMG
python tools/emu/playtest.py out/ECHOV300.IMG song.flac --rand 7,0.02,60
python tools/emu/cardtest.py out/ECHOV300.IMG /tmp/cards 1000 exfat 256
```

A good test of the test: stock firmware must FAIL `playtest.py song.flac --lat 8 --max 2` with
overlapping reads on 24-bit files. Use at least 16/44, 24/96 and 24/192 files. Runs are independent,
so run several at once.

## Finding code

- Module table: file offset `0x208`, 32 bytes each. File offset = img address - `0x03050000` + `0x200`.
  Many modules share run addresses, so always name the module with the address.
- Everything is Thumb-2, little-endian, Cortex-M3. Literal pools sit between functions.
- Rockchip's RKNanoD SDK (search for `RKNanoD_MP3_V1.3`) has source for much of the filesystem, codec
  buffering and media library. The ECHO code is close to it but not identical: check the bytes.
- A constant that looks like a limit may be something else. 8000 in modules 19 and 20 is the JPEG
  size limit, not a song limit.

## What the emulator cannot tell you

Real card timing, real clock speeds, the audio output side, the screen, and the MP3 / WMA / AAC
decoders (they need hardware that is not emulated). OGG, ALAC, APE and DSD do not run in it yet.
The skip fix for those formats was checked by reading the code only.

## Status

- Done and confirmed on one real ECHO: song skipping and clipped endings (24/96 FLAC).
- Done, emulation or code reading only: the same fixes for other formats, optional GPT cards.
- Confirmed on one real ECHO (2026-12-30): the default fixes + Cyberpunk image installs through the normal update
  and starts, and the theme displays. English texts are in it; nobody has reported on them.
- Done: Cyberpunk theme in place of Midnight Black (images and names only, no code).
- Theme rules (fixed fill colours, see-through red, image roles) are in `docs/FORMAT.md`.
- Open bugs: see `docs/FINDINGS.md`.
- Own firmware: buttons, screen and pins are mapped in `docs/OS-NOTES.md`. The plan is to port GILB (Echo Mini
  firmware, GPL-3.0) instead of starting from zero. A real ECHO does enter USB rescue mode (`2207:262d`);
  reading and writing its storage through it work (2026-12-31).
  GPIO2.0 and GPIO2.1 have swapped jobs compared with the Echo Mini.
- First port step works in GILB's simulator: `BOARD=echo` draws GILB's screens at 480x222, Volume- moves up in lists
  (the owner's choice), and the Echo Mini build's static screens stay identical. GILB code is GPL-3.0, so
  the port must not be committed here. It lives in https://github.com/shlesh/snowsky-echo-os-rewrite.
- Confirmed on one real ECHO (2026-12-31): the full own firmware starts from copy 1 with FiiO's V3.0.0 left in copy 2, and
  its owner says it works well. USB disk works since the second version. Bluetooth connects but was silent; what was seen
  and what is repaired but not tried yet is in the other repo's `docs/ECHO.md`, "Seen on a real ECHO".
- The owner wants buttons and looks customizable; `design/ui-preview.html` shows the wanted settings and defaults.
