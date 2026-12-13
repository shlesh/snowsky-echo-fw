# snowsky-echo-fw

Tools and notes for modifying the firmware of the **SNOWSKY ECHO** (FiiO), the full-size
cassette-style player with the 2.39" 480×222 screen. This is **not** for the Echo Mini,
whose firmware files are named `HIFIECxx.IMG` / `MINIVxxx.IMG`.

Status: the firmware format is mapped and the tool can rebuild it byte-for-byte.
**No modified firmware has been tested on a real player yet.**

## What's here

| Path | What |
|------|------|
| [`tools/echofw.py`](tools/echofw.py) | Unpack / repack tool: images ↔ PNG, UI text ↔ JSON, checksum fix-up |
| [`tools/contact_sheet.py`](tools/contact_sheet.py) | Builds an overview image of unpacked screens |
| [`patches/en-text-fixes.json`](patches/en-text-fixes.json) | 26 fixes to the English UI text |
| [`docs/FORMAT.md`](docs/FORMAT.md) | How `ECHOVxxx.IMG` is laid out |
| [`docs/FINDINGS.md`](docs/FINDINGS.md) | Text and translation bugs, SDK leftovers |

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

# or apply a patch file
python tools/echofw.py apply  ECHOV300.IMG patches/en-text-fixes.json custom.IMG

python tools/echofw.py verify custom.IMG
```

Patch file format (keys starting with `_` are comments; image paths are relative to the patch file):

```json
{
  "strings": { "en": { "97": "Recorded Files" } },
  "images":  { "45": "my-shutdown-screen.png" }
}
```

## Installing on the player

Same as an official update: rename the file to `ECHOV300.IMG`, copy it to the root of the
player's internal storage, take out the TF card, safely eject, and restart.

**At your own risk.** The file only carries a CRC32 checksum, not a signature, so a
modified image should be accepted. The firmware seems to keep a backup copy and has a
recovery mode, but recovery from a bad flash hasn't been tested. Keep the stock
`ECHOV300.IMG` so you can reflash it.

## Ideas / roadmap

- [x] Map the file format, checksum, images and strings
- [x] Lossless unpack / repack
- [x] English text clean-up patch
- [ ] Test a modified image on hardware and document recovery
- [ ] Fix the bad translations (needs native speakers; see FINDINGS.md)
- [ ] Custom themes (replace screens, icons, boot/shutdown art)
- [ ] Decode the bitmap fonts (which characters are covered)
- [ ] Disassemble the code (Ghidra, ARM Cortex-M Thumb-2) for behaviour changes

## Related

The Echo Mini runs on the same RKnano platform and already has community firmware:
[GILB](https://github.com/AlanRSV/GILB), which builds on ReChord and RECHO.

## License

Code and docs: Apache 2.0 (see [LICENSE](LICENSE)). Snowsky/FiiO firmware and artwork are not
included and stay theirs.
