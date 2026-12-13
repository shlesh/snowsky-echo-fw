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
There is no cryptographic signature on the image.

The firmware code also contains `fw1 Sign error!`, `fw1 compare error!`, `fw2 error!`,
`fw1valid = %d fw2valid = %d` and `Firmware Recovery in Progress…`. This suggests the
player keeps two firmware copies and can fall back to the second one, but that has not
been tested.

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
        u32 0
        u32 size              = width × height × 2
        u32 offset            relative to 0x9B30A0
```

Pixel data is raw **RGB565, big-endian**, no compression, no palette. No transparency
channel; overlays are drawn as full rectangles.

Full screens are 480×222 (the display is 222×480, mounted landscape).

Rough map of V3.0.0 (indices shift between firmware versions):

| Indices      | What |
|--------------|------|
| 0045–0047    | Shutdown ("SEE YOU") and firmware-update screens |
| ~0098–0418   | Elegant White theme |
| ~0462–0782   | Midnight Black theme |
| ~0826–1148   | Stellar Green theme (new in V3.0.0) |

Each theme has home screens per menu item, cassette animation frames (480×134 and
400×133/134), volume overlays, VU meter, USB DAC screens, clock, and small icons.

## Fonts and character tables

Not decoded yet. The fonts are fixed-cell bitmaps; the mapping section starts with an
identity table (`00 00 00 01 00 02 …`). Which characters the fonts cover is unknown, so
any new character in a string should be one that already appears somewhere in the
string tables (for example `ñ` never does).

## Firmware code

Not disassembled yet. Useful strings in it:

- Update file names it looks for: `ECHOV100IMG`, `ECHOECHOIMG`
- USB descriptors: `ECHO`, `ECHO CD-ROM`, `ECHO SD`
- Debug logging left in: `=== LRCSCAN …`, `[SORT] …`, `=== SCAN …`
- Decoder source paths: `..\..\Common\Codec\Audio\{AAC,Mp3,Wav,Wma}\…`
- SDK dates `Date:2012.3.23` – `2012.3.31`
