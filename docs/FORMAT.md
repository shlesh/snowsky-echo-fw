# ECHOVxxx.IMG firmware format

Worked out from `ECHOV300.IMG` (ECHO V3.0.0, 38,797,316 bytes, released 2026-12-02).
All numbers are little-endian unless noted. Offsets are absolute file offsets.

The player does not run Linux. It runs a bare-metal / small RTOS firmware built on
Rockchip's **RKnano SDK** (ARM Thumb-2), the same platform family as the Echo Mini.

## Overall layout

| Offset      | Size        | Contents |
|-------------|-------------|----------|
| `0x000000`  | `0x200`     | Header: `Rockchip` at `0x10`, `RKnano SDK 1.0` at `0x30`, section table from `0x50`, `RKnanoFW` at `0x1F8` |
| `0x000200`  | `0x17CA78`  | Firmware code (ARM Thumb-2, links around `0x0300_0000`) |
| `0x17CC78`  | `0x201C06`  | Bitmap font A |
| `0x37E87E`  | `0x211C06`  | Bitmap font B |
| `0x590484`  | `0x1CA34A`  | Character-set / code-page mapping tables |
| `0x75A7CE`  | `0x2588D2`  | UI strings, 21 languages |
| `0x9B30A0`  | `0x1B18DDA` | Images (`ROCK26IMAGERES`) |
| `0x24CC000` | `0x34004`   | Trailer: exact copy of the 0x200-byte header, zero padding, 4-byte checksum |

The header word at `0x1F4` (`0x24CC000`) is the trailer offset.

## Checksum

The last 4 bytes are a **Rockchip RKCRC32** over every byte before them:
polynomial `0x04C10DB7`, initial value 0, not reflected, no final XOR, stored little-endian.
There is no cryptographic signature on the image, and the updater does not compare any hash (see "What is
checked before an update is installed" in [OS-NOTES.md](OS-NOTES.md)).

The firmware code also contains `fw1 Sign error!`, `fw1 compare error!`, `fw2 error!`,
`fw1valid = %d fw2valid = %d` and `Firmware Recovery in Progress…`. The player keeps two
firmware copies, but a completed update overwrites both (see [OS-NOTES.md](OS-NOTES.md)).

## UI strings (`0x75A7CE`)

```
u16      count            = 21
u32[22]  offsets          relative to 0x75A7CE; the 22nd is a 0xFFFF0000 sentinel
```

Every table is the same size (117,132 bytes) = **454 records × 258 bytes**:

```
0x00  58 bytes   record header (ids / flags, not decoded)
0x3A  200 bytes  UTF-16LE text, NUL-terminated, max 99 characters
```

Bytes after the NUL can be leftover junk; the firmware stops at the NUL.

Table order: zh-CN, zh-TW, en, ja, ko, fr, de, it, es, pt, ru, sv, th, pl, da, nl, el, cs, tr, he, ar.

## Images (`0x9B30A0`)

```
0x00  "ROCK26IMAGERES  "     16-byte magic
0x10  u32 count               1185 in V3.0.0
0x14  12 bytes zero
0x20  count × 16-byte entries:
        u16 width
        u16 height
        u16 x, u16 y          default position; many are unused or stale
        u32 size              = width × height × 2
        u32 offset            relative to 0x9B30A0
```

Pixel data is raw **RGB565, big-endian**, no compression, no palette, no alpha channel. Overlays are full
rectangles, except that pure red (`0xF800`) is **see-through** in the keyed pictures (status-bar covers, A-B
icons, VU needles, dialog corners). Never use pure red by accident.

Full screens are 480×222 (the display is 222×480, mounted landscape).

### Themes

Images 0–92 are shared (boot, shutdown, update, VU needles). Then come three themes with the same structure,
**364 images apart**: Elegant White 93–456, Midnight Black 457–820, Stellar Green 821–1184. The code always uses the
Elegant White number; the look-up at `0x3064532` (module 0) adds 364 or 728 for numbers ≥ 93, depending on
the theme setting (byte `+0x349` of the settings at `0x0302234c`: 0, 1, 2).

Roles, with Midnight Black numbers. Positions are screen pixels, found from the code or by matching the pieces to
the full screens.

| Images | Role |
|---|---|
| 464–469 | Home screens. Order of the tabs: 466, 465, 464, 469, 468, 467 |
| 473, 598–612 | Cassette screen and its 15 frames (at y 27), 4° counter-clockwise each |
| 462 | VU meter. Needles are images 68–92, pivots near (136, 138) and (350, 138) |
| 748, 749 | Cover screen, and the default cover at (0, 27) |
| 519, 518 | Two-column menu; 518 is the part from y 27 down |
| 545 | Full-width list |
| 617–622, 625 | Volume: screen, 5 frames of 12°, and the label for swapped buttons at (196, 128) |
| 775–781 | USB mode choice, 5 frames |
| 782–797 | USB DAC mode, 15 frames |
| 463, 680, 764 | PC connection, clock setting at (0, 27), equaliser at (0, 27) |
| 613–616 | Title-bar covers with see-through holes for the status icons |
| 474, 736, 740, 750–759, 799–803 | Pieces of the screens, used to erase text |
| 530–538 | Selected rows |
| 472, 539, 470, 471 | Pop-ups and their buttons |
| 500–522, 527–529, 546–575, 631–679, 720–723, 741–742 | Menu icons, selected (light) and normal (dark) |
| 576–587, 695–717, 765–774, 804–815 | Digits: play time, status bar, volume, balance |

Text is drawn by the code, not stored in the pictures. Colours that the code uses for each theme, so the
pictures under them have to match:

| Use | Elegant White | Midnight Black | Stellar Green |
|---|---|---|---|
| Normal / selected text | `0x0000` / `0x77DE` | `0xE71C` / `0xE71C` | `0xE71C` / `0xE71C` |
| Behind title and list text | `0x528A` | `0x2945` | `0x0124` |
| Behind scrolling menu text | `0xEF5D` | `0x10C3` | `0xFF1C` |
| Behind scrolling text while playing | `0x632C` | `0x10A2` | `0xFD55` |

Which text colour is "normal" and which is "selected" is a guess from the code. Two flaws in the stock Midnight Black art:
550 shows the normal icon where the selected one belongs, and 799 and 800 are pieces of a light screen (they seem unused).

## Fonts and character tables

Not decoded yet. The fonts are fixed-cell bitmaps; the mapping section starts with an
identity table (`00 00 00 01 00 02 …`). Which characters the fonts cover is unknown, so
any new character in a string should be one that already appears somewhere in the
string tables (for example `ñ` never does).

## Firmware code

ARM Thumb-2, split into 91 modules that are loaded on demand. The module table starts at `0x200`; see
[OS-NOTES.md](OS-NOTES.md) for its format and what the modules do.
