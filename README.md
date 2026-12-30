# snowsky-echo-fw

Tools and notes for modifying the firmware of the **SNOWSKY ECHO** (FiiO), the full-size
cassette-style player with the 2.39" 480×222 screen. This is **not** for the Echo Mini,
whose firmware files are named `HIFIECxx.IMG` / `MINIVxxx.IMG`.

**Fixes the bug where high-bitrate songs play for a few seconds and then skip to the next one.**

Status: the cause is found and fixed, and the fix passes every playback test in an emulator running
the player's own decoder code. **On one real ECHO, 24-bit/96 kHz FLACs that
used to skip now play smoothly to the very end.** Other formats have not been reported on yet.

## Fixes

| Patch | What it does | Default |
|---|---|---|
| [`playback-skip-fix.json`](patches/playback-skip-fix.json) | Stops songs from skipping after a few seconds (all formats) | yes |
| [`flac-last-block-fix.json`](patches/flac-last-block-fix.json) | Plays the last moment of every FLAC, and FLACs without a stated length | yes |
| [`en-text-fixes.json`](patches/en-text-fixes.json) | Fixes 26 English menu texts | yes |
| [`gpt-card-support.json`](patches/gpt-card-support.json) | Reads SD cards with a GPT partition table. Changes code that runs at boot, so riskier; formatting the card as MBR works too | no |

## Cyberpunk theme

![Cyberpunk theme](themes/cyberpunk/preview.png)

An optional neon theme that replaces **Midnight Black**. It changes pictures and the theme's name only, no code.
It has been installed on one real ECHO and shows correctly there. To build it together with the fixes:

```sh
python themes/cyberpunk/build.py ECHOV300.IMG out/cyberpunk
python tools/echofw.py apply ECHOV300.IMG patches/playback-skip-fix.json patches/flac-last-block-fix.json \
    patches/en-text-fixes.json out/cyberpunk/theme.json out/ECHOV300.IMG
```

Then choose "Cyberpunk" in the player's theme setting. Do not publish `out/`: the small icons in it are recoloured
from FiiO's artwork.

## Details

Details are in [`docs/FINDINGS.md`](docs/FINDINGS.md). There is no SD card size limit in the firmware: use an MBR
partition table with FAT32 or exFAT, up to 2 TB.

## What's here

| Path | What |
|------|------|
| [`tools/echofw.py`](tools/echofw.py) | Unpack / repack tool: images ↔ PNG, UI text ↔ JSON, checksum fix-up |
| [`tools/contact_sheet.py`](tools/contact_sheet.py) | Builds an overview image of unpacked screens |
| [`tools/emu/`](tools/emu) | Tests that run the firmware's own decoder and filesystem code in an emulator |
| [`patches/`](patches) | The patches listed above |
| [`themes/cyberpunk/`](themes/cyberpunk) | Generator for the Cyberpunk theme |
| [`docs/OS-NOTES.md`](docs/OS-NOTES.md) | How the player's OS works, for deeper changes or a rewrite |
| [`docs/FORMAT.md`](docs/FORMAT.md) | How `ECHOVxxx.IMG` is laid out |
| [`docs/FINDINGS.md`](docs/FINDINGS.md) | Bugs found, with causes and status; translation problems |

The firmware itself is not in this repo; it's Snowsky/FiiO's. Get it from FiiO's site
(`ECHO V3.0.0.zip` contains `ECHOV300.IMG`).

## Setup

```sh
pip install -r requirements.txt      # numpy, pillow; Python 3.8+
```

## Usage

```sh
# check a firmware file
python tools/echofw.py info   ECHOV300.IMG

# unpack: 1185 PNGs + all UI text in 21 languages
python tools/echofw.py unpack ECHOV300.IMG work

# edit work/images/*.png (keep the exact size) or work/strings.json (max 99 chars)

# rebuild with your edits
python tools/echofw.py pack   ECHOV300.IMG work custom.IMG

# or apply patch files (this is the default build)
python tools/echofw.py apply  ECHOV300.IMG patches/playback-skip-fix.json \
    patches/flac-last-block-fix.json patches/en-text-fixes.json custom.IMG

python tools/echofw.py verify custom.IMG
```

Patch file format (keys starting with `_` are comments; image paths are relative to the patch file):

```json
{
  "strings": { "en": { "97": "Recorded Files" } },
  "images":  { "45": "my-shutdown-screen.png" },
  "code":    [ { "offset": "0x154d92", "old": "2c 61", "new": "00 bf", "note": "why" } ]
}
```

A code patch is refused if the file does not hold exactly the `old` bytes.

## Installing on the player

Same as an official update: rename the file to `ECHOV300.IMG`, copy it to the root of the
player's internal storage, take out the TF card, safely eject, and restart.

**At your own risk.** The player checks that the update is complete, not who made it, and it does not
compare versions, so you can go back by installing the stock file the same way. Keep the stock
`ECHOV300.IMG`. Charge the player first. A finished update replaces both firmware copies on
the player, and the ECHO has a USB rescue mode (see [OS-NOTES.md](docs/OS-NOTES.md)) but nobody has
restored one through it yet, so a firmware that cannot start might not be recoverable. The
default patches only change the audio decoders and texts, not the code that starts the player.

## Ideas / roadmap

- [ ] Own firmware. [`design/ui-preview.html`](design/ui-preview.html) is a clickable sketch of its screens and
      controls (open it in a browser; it is not firmware)
- [x] Map the file format, checksum, images and strings
- [x] Lossless unpack / repack
- [x] English text clean-up patch
- [x] Install a modified image on a real ECHO (fixes + theme, 2026-12-30)
- [x] Find the USB rescue mode
- [ ] Restore a firmware through the rescue mode
- [ ] Fix the bad translations (needs native speakers; see FINDINGS.md)
- [x] Custom themes (replace screens and icons)
- [ ] Custom boot and shutdown pictures
- [ ] Decode the bitmap fonts (which characters are covered)
- [x] Find and fix the song-skipping bug
- [x] Emulator tests for playback and SD cards
- [x] Cyberpunk theme

## Related

The Echo Mini runs on the same RKnano platform and already has community firmware:
[GILB](https://github.com/AlanRSV/GILB), which builds on ReChord and RECHO.

A port of GILB to the SNOWSKY ECHO is being made in
[snowsky-echo-os-rewrite](https://github.com/shlesh/snowsky-echo-os-rewrite). It is not ready to install.

## License

Code and docs: Apache 2.0 (see [LICENSE](LICENSE)). Snowsky/FiiO firmware and artwork are not
included and stay theirs.
