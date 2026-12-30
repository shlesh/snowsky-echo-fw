# How the ECHO's OS works

Notes from disassembling and emulating `ECHOV300.IMG` (V3.0.0), kept in enough detail to help
with a rewrite from scratch. Statements are marked as:

- **Confirmed**: seen in the V3.0.0 code, or observed by running that code in an emulator.
- **From the SDK**: matches Rockchip's RKNanoD MP3 SDK V1.3 (2016), assumed to hold here.
- **Guess**: plausible, not checked.

Nothing here has been checked on a real player.

## Hardware

Confirmed unless marked:

- Rockchip **RKnanoD**: two ARM Cortex-M3 cores, no MMU, bare metal (no Linux, no RTOS threads).
- Core 1 ("system core"): UI, files, SD card, USB, audio output. Core 2 ("calculation core"):
  runs one audio decoder at a time.
- Firmware flash is block device `0x30000`; internal storage `0x30002`; SD card `0x40000`.
- Screen 480x222 landscape, RGB565.
- From the SDK: core 2 clock is about 150 MHz for FLAC and 220 MHz for high-rate FLAC.
  Core 1 passes the real value at run time; it is 0 in the image.

### Memory map

| Address | What | Status |
|---|---|---|
| `0x03000000`+ | Core 1 RAM: data from `0x03004000`, code from `0x03050000` | confirmed |
| `0x01000000` | Core 2 code RAM (128 KB), also visible to core 2 at address 0 | confirmed |
| `0x01020000` | Core 2 data RAM | confirmed |
| `0x01060000` | Core 2 hardware LPC accelerator (FLAC, 16-bit and lower, order 3+) | confirmed use |
| `0x40110000` | Mailbox between the cores | confirmed |
| `0x40180080` | Pin / IO configuration | guess |
| `0x60070000` | DMA controller | guess |
| `0x6001080c`, `0x60050800` | Hardware used by the lossy decoders | confirmed use, function unknown |

## Code modules (overlays)

Confirmed. The code section is not one program. A table at file offset `0x200` lists 91 modules
that are loaded over each other on demand:

```
0x200  u32 base = 0x03050000, u32 count = 91
0x208  91 x { codeImg, codeRun, codeSize, dataImg, dataRun, dataSize, bssRun, bssSize }   (u32 each)
file offset = img - 0x03050000 + 0x200
```

`codeRun` is where the module executes, so many modules share an address.

| Module | What | Status |
|---|---|---|
| 0 | Always resident: kernel, drivers, filesystem, module loader | confirmed |
| 1 | Boot: checks the two firmware copies, mounts storage, looks for an update file | confirmed |
| 8 | Firmware updater | confirmed |
| 19, 20 | JPEG decoder (pictures up to 8000x8000) | confirmed |
| 21 | Update screen, calls module 8 | confirmed |
| 27 | Music player window, lyrics scan | from debug strings |
| 33 | Audio start and control | confirmed |
| 39 | Folder sorting | confirmed |
| 40 | Media library sorting | confirmed limit, rest guess |
| 42, 43, 51-58 | Core 1 side of each decoder, one per format, all at `0x03091f34` | confirmed; exact order partly guessed |
| 73-82 | Core 2 decoders: MP3, WMA, AAC, WAV, OGG, FLAC, ALAC, APE, DSDIFF, DSF | FLAC, WAV, OGG confirmed by running; others by code/strings |

## Boot and update

Confirmed by reading modules 1, 8 and 21:

1. The flash holds two firmware copies. A copy is valid if `RKnanoFW` is at `0x1F8` and the
   0x200-byte header equals the trailer copy (offset in the word at `0x1F4`). These modules do not
   check the CRC; an earlier boot stage may.
2. Internal storage is mounted. **If it cannot be mounted, it is formatted.**
3. The root of internal storage is searched for `ECHOECHO.IMG` and, if that is missing, `ECHOV100.IMG` to
   `ECHOV498.IMG`. The highest number wins. **There is no version comparison**, so the same or an
   older version installs too.
4. Update: first 8 KB erased, body written, header written last, every block read back and
   compared. An interrupted update therefore leaves an invalid copy 1 and a good copy 2.
5. Then copy 1 is copied over copy 2. **After a completed update no older firmware is left.**
   A firmware that installs correctly but cannot boot has no fallback here, so changes to
   modules 0 and 1 are the dangerous ones.

Unknown: how to enter recovery / USB loader mode by hand.

## Talking between the cores

Confirmed. Mailbox at `0x40110000`; the command word is written first, then the data word, which
raises the interrupt.

| Direction | Channel | Command / data |
|---|---|---|
| core 1 to 2 | system / decode / file | `+0x08/0c`, `+0x10/14`, `+0x18/1c` |
| core 2 to 1 | system / decode / file | `+0x30/34`, `+0x38/3c`, `+0x40/44` |

Decode commands: 1 open, 2 open error, 3 open done (data = MediaBlock pointer), 4 decode,
5 decode done, 6 decode error or end, 11 seek (data = ms), 12 seek done, 13 close, 14 close done.

File commands: `0x65` open done, `0x66` handshake, `0x69/6a` seek / done, `0x6b/6c` read / done,
`0x6d/6e` write / done, `0x73/74` close / done.

```c
struct FILE_HANDLE { u8 handle[3], pad; u32 size; u32 offset[3]; u32 codecType; };
struct READ_OP     { void *buf; u32 bytes; u8 handle; };
struct SEEK_OP     { s32 offset; u8 whence; /* +8 */ u8 handle; };
// MediaBlock: +4 total ms, +8 bitrate, +0xc bits, +0x10 rate, +0x14 channels,
//             +0x1c output pointer, +0x20 output length in samples
```

`codecType`: MP3 0, AAC 2, WAV 3, OGG 4, APE 5, FLAC 6, ALAC 7 (confirmed for WAV, OGG, FLAC; others
from the SDK), DSDIFF 8, DSF 9 (guess). AAC and ALAC open the file three times and use all handles.

Core 2 sleeps (WFI) with interrupts masked and only takes them in a short window after waking.
Its vector table is in RAM at `0x01022000`; entry 26 is the decode mailbox, 27 the file mailbox.
Every other vector goes to a handler that prints registers to the UART and loops forever, so
**a decoder crash hangs core 2** (guess: until the next module is loaded).

## Playback path

Confirmed:

- The decoder reads ahead with two 8 KB buffers. One is decoded while the other fills in the
  background. A Busy flag says a read is running. (This is where the skipping bug was; see
  [FINDINGS.md](FINDINGS.md).)
- Core 1 has two PCM buffers of `0x9000` bytes at `0x03038740` and `0x03041740`. Big FLAC blocks
  are split so each fits.
- The audio DMA interrupt (`0x03066560`) asks for the next block. Answer 1 = ready,
  2 = not yet (audible gap), 0 = failed or ended.
- On 0: if less than half the song has played it logs `file error` and posts event `0x58`,
  otherwise `decode end` and event `0xf6`. Guess: both lead to "next track".

FLAC decoder addresses (module 78): dispatcher `0x10027b0`, frame decode `0x10035a0`, seek
`0x1003f68`, start background read `0x1002140`, buffer switch `0x10020e2`, stream info `0x0103e950`.
Seeking works in whole seconds and lands on an earlier frame (up to about 0.6 s before).

## Files and SD cards

Confirmed by running the firmware's own code on virtual cards:

- FAT12, FAT16, FAT32 and exFAT.
- Only the first MBR partition is used. GPT is not understood: the card is mounted as nonsense
  FAT12 instead of being rejected. `patches/gpt-card-support.json` adds it.
- exFAT with two FATs is refused; normal cards have one.
- **No card size limit.** Files at the far end of 64 GB to 2 TB cards open, read and seek correctly.
  Above 2 TB the 32-bit sector number runs out.
- At most 8 open files, file sizes below 4 GB.
- Folder sorting handles at most 6000 entries per folder.
- The media library (artist, album, genre lists) holds **8192 songs**. Fixed-size flash areas and RAM
  tables depend on that number. Browsing by folder does not use it.

Key addresses (module 0): mount `0x030579c4`, FAT boot info `0x0305774a`, exFAT mount `0x03057a5c`,
FileOpen `0x03058f8a`, FileRead `0x0305926a`, FileSeek `0x03059762`, FileClose `0x03059150`,
sector read `0x030692be`, sector write `0x03069306`, capacity `0x03069372`, format `0x03057ec0`,
SD init `0x0305eef2`. Filesystem state is at `0x0307bfd0`, open files at `0x0307cb14`.

Unused function (free space for small patches): `0x03057f80` to `0x03057ff7`.

## Drawing

All in module 0 unless noted. The code draws into a frame buffer in RAM.

| Address | What it does |
|---|---|
| `0x3064532` | Image number → table entry; adds the theme offset (see FORMAT.md) |
| `0x3065268`, `0x306528e`, `0x30652de` | Draw image r0 at r1, r2. The last one uses body coordinates (y counts from 27) on many screens |
| `0x30652b4` | Draw image r0 at the position stored in its table entry |
| `0x3064da0`, `0x3064de2` | Draw a horizontal strip of image r0: x r1, y r2, height r3, first row on the stack |
| `0x30644e8` | Fill a rectangle: x0, y0, x1, y1, colour on the stack |
| `0x306407c` | Draw a text by string number in a rectangle |
| `0x306540c`, `0x306535c` | Set the output rectangle, then write one pixel at a time |
| `0x3066246` | Set the text and background colours for the current theme |
| `0x30635e0`, `0x3080b00` (module 27) | Clear the area behind scrolling text with a fixed colour per theme |

Global colours: text `0x030222e8` and `0x030222ea`, background `0x030222ec`; current text and background colour at `0x030228d4`.
The display mode while playing is byte `+0x35a` of the settings: 1 = VU meter, 2 = cassette, 3 = cover (0 and the exact
order are not confirmed). One pixel routine turns `0x18C3` into `0x0063` in a mode that only module 29 selects; why is unknown.

## If the OS were rewritten

The parts to replace, hardest first. This list is a judgement, not a plan that has been tried.

1. **Unknown hardware**: display controller and panel setup, DAC and headphone amp control, battery
   charging and power, buttons. None of it is documented here yet. The matching SDK drivers are the
   place to start.
2. **A safe way back**: a tested recovery mode comes before any experiment with modules 0 or 1.
3. SD, filesystem and USB: well understood; FatFs and TinyUSB style libraries could replace them.
4. Decoders: standard formats with open-source decoders that fit a Cortex-M3.
5. UI: plain full-screen RGB565 images and bitmap fonts (see [FORMAT.md](FORMAT.md)).

Patching the stock firmware is far less work and keeps every feature, so that is the approach here.
