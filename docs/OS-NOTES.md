# How the ECHO's OS works

Notes from disassembling and emulating `ECHOV300.IMG` (V3.0.0), kept in enough detail to help
with a rewrite from scratch. Statements are marked as:

- **Confirmed**: seen in the V3.0.0 code, or observed by running that code in an emulator.
- **From the SDK**: matches Rockchip's RKNanoD MP3 SDK V1.3 (2016), assumed to hold here.
- **Guess**: plausible, not checked.

Nothing here has been checked on a real player unless it says so.

## Hardware

Confirmed unless marked:

- Rockchip **RKnanoD**: two ARM Cortex-M3 cores, no MMU, bare metal (no Linux, no RTOS threads).
- Core 1 ("system core"): UI, files, SD card, USB, audio output. Core 2 ("calculation core"):
  runs one audio decoder at a time.
- Firmware flash is block device `0x30000`; internal storage `0x30002`; SD card `0x40000`.
- Screen 480x222 landscape, RGB565.
- Core speeds: see [Clocks](#clocks). Core 1 passes the value to core 2 at run time; it is 0 in the image.

### Memory map

| Address | What | Status |
|---|---|---|
| `0x03000000`+ | Core 1 RAM: data from `0x03004000`, code from `0x03050000` | confirmed |
| `0x01000000` | Core 2 code RAM (128 KB), also visible to core 2 at address 0 | confirmed |
| `0x01020000` | Core 2 data RAM | confirmed |
| `0x01060000` | Core 2 hardware LPC accelerator (FLAC, 16-bit and lower, order 3+) | confirmed use |
| `0x40110000` | Mailbox between the cores | confirmed |
| `0x40180080` | Pin / IO configuration | guess |
| `0x60070000` | VOP, the display output unit (used here to send commands and data to the panel). The DMA controller is at `0x60000000` | confirmed by SDK header `hw_memap.h` and the panel code. An earlier version of this file wrongly called it the DMA controller |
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

### What is checked before an update is installed

Confirmed by reading modules 1, 8 and 21, stock V3.0.0:

- `RKnanoFW` at `0x1F8`, and the first 0x200 bytes equal to their copy in the trailer. Nothing else.
  No hash, signature or checksum of the whole file is computed. The later compare is each written
  block against what was just read from the file, which catches bad writes, not modified files.
- The only SHA-1 constants in the image are in module 74 (WMA decoder) and the only CRC-32 table is in
  module 77 (OGG decoder).
- `echofw.py` still writes a valid RKCRC32 at the end, in case something outside these modules reads it.

Not readable from the IMG: the chip's boot ROM. Evidence that it does not reject modified images comes
from other players with this chip, not from the ECHO: the GILB project reports that the Echo Mini
installs and boots modified and fully rewritten images with no signature check, and
hifi01-rknanod-toolkit reports the same for changed images on the HIFI-01.

### How the firmware finds its storage areas

Confirmed by reading module 0 of V3.0.0 (`0x030886a8`): it reads two sectors at `0x40`, `0x440`, `0x840`, ... (five
tries) and accepts the first with `0xFCDC8C3B` at `0x000` and `NANO` at `0x20A`. The 16-bit number at `0x202` is the size
of the firmware area in MiB. The area starts at sector `0x2000`; the second firmware copy starts half way in. GILB
reads the Echo Mini's storage the same way (`emmc_layout()`), so that code should fit the ECHO.

Confirmed on one real ECHO with V3.0.0, read through the USB rescue mode. The loader counts sectors from storage
sector `0x2000`:

| Loader sector | What |
|---|---|
| `0x00000` | firmware copy 1: 75,360 sectors, then a copy of its header |
| `0x12800`-`0x12E40` | the end of an older, longer image that a later update did not reach |
| `0x13000`-`0x14000` | the start of the factory image's copy 2 (its size field: 77,216 sectors), left from when each copy had less room |
| `0x14000` | firmware copy 2, identical to copy 1 |
| `0x28000` | `SAVE` block: options, the last Bluetooth device, the last folder. Begins with `SAVE`, then the same date stamp as the firmware header |
| `0x28400`, `0x28800` | more settings and small tables |
| `0x28C00`-`0x7C840` | media library: tables with room for 8,192 songs, mostly empty |
| `0x8C000` | internal storage: partition table, one partition from sector 64 of 14,688,192 sectors |

So the firmware area is `0x28000` sectors (80 MiB), twice `0x14000`. Internal storage over USB is 14,688,256
sectors (`0xE02000`) and ends exactly at the end of a 15,269,888-sector chip. Copy 1 was byte for byte the first
75,361 sectors of the IMG that had been installed by a normal update, and copy 2 was the same.

Between the library and `0x8C000` everything reads as zero. The blocks from `0x28000` on are personal data (device
names, song names): leave them out of anything you publish. `tools/backup_info.py` shows the map of a backup.

**Two copies as a safety net.** From the updater's code: copy 1 is written first and is not valid until it is
finished, while copy 2 stays as it was. An update cut off half way should therefore start from copy 2. Not tried.

### USB in normal mode

Seen on a real ECHO connected to a Windows PC: USB `071b:3203`, plain mass storage with two drives, `ECHO`
(internal storage, FAT32, 4 KB clusters, MBR, about 7.5 GB) and `ECHO SD` (the card). A 256 GB exFAT card
with 256 KB clusters and an MBR shows up normally.

Start and stop (`0x03068440`, `0x030684b0`): clocks and resets of the block (gates `0x07`, `0x6A`, resets 0 to 2), the PHY
awake (`0x03052a2c`), 200 ms, then four analog settings (`0x03052a6a`: `0x50010080` = `0x00070004`, `+4` = `0xE01F0003`,
`+8` = `0x0C000C00`, `+C` = `0x001C0014`), the same values as on the Echo Mini. A cable shows as bit 1 of `0x500100E8` (seen with our own firmware).

**Host or device:** besides bit 29 of `GUSBCFG` (`0x6008000C`), the chip has its own switch, bit 9 of `0x500100B4` ("take the
ID line from bit 10"; bit 10 = 0: host). It is outside the USB block, so resetting the block should not clear it. Seen on
a real ECHO with our own firmware, which left it on host by mistake: a computer did not notice the player at all, not even as
a device that fails. Setting both back to device made the same player show up on the same computer (2026-12-31).

### USB rescue mode (maskrom): reading and writing work

The boot ROM of this chip has a USB loader that works even when the firmware does not boot. It shows up
as USB `2207:262d` with a black screen. **Confirmed on one real ECHO:** it enters
this mode, and reading works: 280 MB read twice, the same both times. **Writing works too**, on the same player:
first 1 and 32 sectors in an unused place, read back and put back, then the whole of firmware copy 2 (75,361
sectors) written and read back the same. Copy 1, the settings and the neighbouring sectors had not changed. The
test took 52 seconds. What was written over copy 2 was its own content, so this shows that writing is reliable, not
yet that a player with broken firmware comes back.

The tools are `tools/rescue_read.py` and `tools/rescue_write.py` in
[snowsky-echo-os-rewrite](https://github.com/shlesh/snowsky-echo-os-rewrite). The loader takes the usual `rkdeveloptool`
commands: test unit ready `0x00`, read `0x14`, write `0x15`. Nothing needs to be loaded into the chip first.

Firmware can also restart itself into this mode, without the buttons. Seen on a real ECHO with a test program of our own:
write `0xFFFF18AF` to `0x5002004C`, the text `NanoCRebootFlag` to `0x0309FFF0`, then reset. A watchdog reset with these
two set ends there as well, so a program that hangs comes back by itself. The rescue mode refuses "read memory"
(`0x17`), so nothing can be started from memory over USB.

**An own image starts from copy 1** (seen). The boot ROM took the copy with the newer date in its header; copy 2
stayed the official firmware and copy 1 was put back from it afterwards. How to make such an image is in
[ECHO.md of the rewrite](https://github.com/shlesh/snowsky-echo-os-rewrite/blob/main/docs/ECHO.md).

How it was entered: player off, card out, hold all five buttons except Power (Volume+, Volume-, Play, Menu, Return)
while plugging in USB, keep holding about 5 seconds. The screen stays black and Windows lists `2207:262D`
without a driver; Zadig's WinUSB works. Reads of 32 sectors at a time, about 4 to 5 MB/s.

The ECHO has a reset hole on its right side, above the 3.5 mm socket (FiiO's quick start guide). FiiO's ECHO
FAQ says to press it with a card pin while the player is on.

| Player | How it is entered, according to that project |
|---|---|
| Echo Mini (GILB) | Reset hole to power off, then hold all buttons except power while plugging in USB |
| HIFI-01 (hifi01-rknanod-toolkit) | Power off, hold volume up while plugging in USB |

On the Echo Mini a whole IMG is then written at sector 0 with a patched `rkdeveloptool`
(`ld`, `td`, `wl 0 file.IMG`, `rd`; never `db`). On an ECHO the same command would fit the layout above, but only
`tools/rescue_write.py` has been used there; it also checks the image and refuses to write outside the firmware area.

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

## Clocks

From the code of module 0, not measured on a player:

- A table at `0x0307b7d0` has 36 rows of 28 bytes: {number, lowest PLL, core 1, core 1, bus, core 2, core 2}, in Hz. Whatever
  starts calls `0x3068abc` with its row, and `0x3068b08` when it ends. `0x30688d8` **adds up** the rows in use, takes
  row 1 (96 MHz for core 1) as the least and row 35 (core 1 200 MHz, core 2 480 MHz) as the most.
- `0x3068612` finds the PLL and the dividers, and rounds them so that core 1 can end a little above its number: a sum of 200 and
  450 MHz gives PLL 1350, core 1 225, core 2 450. `0x3051c90` then writes the registers at `0x40180000`.
- Limits in the code: core 1 250 MHz, core 2 500 MHz, PLL 1600 MHz.
- Memory settings in `0x500100C4`: bits `0x3040` when core 1 has 180 MHz or more, bits `0xC000` when core 2 has 300 MHz or more.
- The place where a core voltage would be set (`0x3061a3a`, called with `0x100` or `0x120`) is an empty function here.

Module 33 (`0x308d290`) picks a decoder's row. The formats are in the order of the decoder modules 73 to 82 (that it is the same
order is a guess; the number of them and the tests on bit rate and channels fit):

| Format | Rows | Core 1, core 2 in MHz |
|---|---|---|
| MP3 | 5; 6 above 128 kbit/s or 44.1 kHz | 150, 300 |
| WMA | 7, 8 | 150, 300 |
| AAC | 11; 10 above 128 kbit/s or 44.1 kHz | 150, 300 |
| WAV | 9 | 148, 450 |
| OGG | 14 to 18, by bit rate and channels | 80, 400 up to 200, 480 |
| FLAC, ALAC, APE, DSDIFF, DSF | 18, 19, 20, 21, 22 | 200, 480 |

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

**The storage controllers' registers** need their bus clock: gate `0x6B` for the card, `0x6C` for the internal storage. A
command written while it is off is never sent, and reads give something left over. Our own firmware asked a card like that
whether it is still there, and took it for pulled out (a real ECHO's log, 2026-12-31).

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

## Screen hardware

- Confirmed: the visible picture is 480 x 222, RGB565. The panel's own memory is bigger: every window command
  adds 49 (`0x31`) to the row number.
- Very likely an ST7796-type 320 x 480 controller: the start-up list at `0x03004140` (module 0 data) begins with
  the `F0 C3`, `F0 96` unlock used by that family, and (320 - 222) / 2 = 49. In that list `FD` marks a
  command, `FE` a delay, `FF` the end.
- Confirmed: RAM holds only a **band of 480 x 163**, not the whole screen, in two pieces: rows 0-119 at
  `0x03005654` (115,200 bytes) and rows 120-162 at `0x03070E90` (41,280 bytes). Together 156,480 bytes.
  The code has a buffer number at `0x030229C0`, but there is only room for buffer 0: a second one would
  overlap the settings.
- Confirmed: refresh is `0x3065AA6`. It sends the changed rows only (first at `0x030229C2`, last at
  `0x030229C4`) through the driver table entry at `0x03070E54 + 0x14`, placed at the screen row in `0x030222DC`.
  Screens usually set that to 27, just below the title bar. The rest of the screen is sent separately.
- Confirmed: panel driver is module 4. Reset is GPIO2 pin 15 (high, low, high). Commands go out with
  `0x306EDA4`, data with `0x306ED92` (VOP registers).
- Confirmed: reset is high 50 ms, low 150 ms, high 30 ms, then the list at `0x03004140` (24 commands: sleep out and
  120 ms, `36 28`, `3A 55`, power and gamma settings, `29` display on, `21` inversion on). The code does not ask the
  panel for an ID. After that it sends `36 68`, which gives the landscape picture. Data goes out byte by byte.
- Seen on a real ECHO: the same list with `36 28` at the end gives an upright picture when the rows are sent from the
  top down. `36 68` turns it upside down, so the stock firmware sends its rows from the bottom up. Colours are right
  (RGB565), and a frame around 480 x 222 from row 49 is visible on all four edges.
- Window: command `2A` with columns 0-479, `2B` with rows + 49, then `2C`.
- Unknown: bus speed and real frame rate. Those need a player.
- Backlight: GPIO2 pin 4, set to its PWM function (confirmed in the code); a plain 0 switches it off.

## Buttons

Confirmed by reading `0x3061C80`-`0x3062040` in module 0. The driver is the SDK's `AD_Key.c`, extended.

| Source | Reading | Key bit | SDK name of the bit |
|---|---|---|---|
| GPIO2 pin 5 | high | `0x0001` | PLAY (also the power key) |
| ADC channel 1 | below 70 | `0x0008` | FFW |
| ADC channel 1 | 70-183 | `0x0004` | FFD |
| ADC channel 1 | 200-319 | `0x0040` | ESC |
| ADC channel 1 | 320-409 | `0x0002` | MENU |
| ADC channel 1 | 450-549 | `0x1000` | not in the SDK |
| ADC channel 2 (headset remote) | 0-15 | `0x0200` | - |
| ADC channel 2 | 16-45 | `0x0080` | - |
| ADC channel 2 | 46-100 | `0x0100` | - |

FiiO's quick start guide for the ECHO shows six buttons on the top edge, in this order: Power, Volume+ (hold:
previous track), Volume- (hold: next track), Play/Pause, Menu, Return. That is the power key plus the five
on the ladder.

**Seen on a real ECHO**, from left to right; 1023 with nothing pressed, and always 1023 on channel 2 without a remote:

| Power | Volume+ | Volume- | Play | Menu | Return |
|---|---|---|---|---|---|
| GPIO2.5 high | 0 | 121 | 242 | 365 | 488 |

The ranges are the same as on the Echo Mini, but there GILB's author measured Volume- below 70 and Volume+ at 70-183: the
two are the other way round. The five share one wire, so two of them pressed together
cannot be told apart. The power key together with any one other key can.

A key event is `key bit | state << 28`:

| State | Meaning | When |
|---|---|---|
| 1 | down | scan count 2 |
| 2 | long press starts | scan count 20 |
| 3 | long press repeats | every 4 counts after that |
| 4 | released after a short press | |
| 5 | released after a long press | |

The headset keys use the same steps (seen in the code); for the main keys the thresholds of 2 and 20
were checked against the SDK but the scan interval in milliseconds is not confirmed.

## Pins

From every call to the GPIO functions (set direction `0x3056364`, write `0x305639E`, read `0x30563BE`, pin mux
`0x30527D4`). "Same" means GILB documents that use of the pin on the Echo Mini.

| Pin | Use on the ECHO | Echo Mini |
|---|---|---|
| GPIO2.15 | panel reset (confirmed) | same |
| GPIO2.4 | backlight, PWM | same |
| GPIO2.5 | power key (confirmed) | same |
| GPIO2.6 | keeps the power on: 1 at start, 0 switches off | same |
| GPIO2.1, GPIO2.14 | where the sound goes, see below | **GPIO2.0**, GPIO2.14 |
| GPIO0.14, GPIO2.0 | charging and supply from USB, see below | GPIO0.14, **GPIO2.1** (512 MB model) |
| GPIO2.2 | power of the sound chips | same |
| GPIO1.4 | the sound chips' extra supply, on while playing | same |
| GPIO2.3 | with USB in: high = charged. Seen high without USB too, battery at 4.19 V | same |
| GPIO2.7 | power of the Bluetooth module | same |
| GPIO2.16, GPIO2.17 | Bluetooth module's serial port, UART1 | same |
| GPIO0.11 | card slot: 0 = card in, 1 = out (seen), see below | same |
| GPIO0.13, GPIO2.8 | headphone sockets: GPIO0.13 is 1 with a plug (seen), see below | same pins |
| GPIO2.12, GPIO2.13 | I2C1 for a clock chip at `0xA2` | same |
| GPIO2.10, GPIO2.11 | set to 0 at start, then unused | |

**GPIO2.0 and GPIO2.1 have swapped jobs** compared with the Echo Mini. Everything else that matters is the same. Firmware
for the Echo Mini that starts on an ECHO would therefore switch the supply when it means to mute the sound.

Sound path (module 33 `0x308dcdc`, module 0 `0x3066356`):

| | GPIO2.1 | GPIO2.14 |
|---|---|---|
| headphones | 0 | 1 |
| Bluetooth | 1 | 0 |
| muted | 1 | 1 |

Switching the sound chips on (module 33 `0x308ee40`): GPIO2.14 = 1, GPIO2.1 = 1, GPIO1.4 = 0, GPIO2.2 = 1, wait 11 ms, then
I2C. There is no reset pulse, like the 512 MB Echo Mini and unlike the 8 GB one.

Supply from USB (module 9 `0x3081856`-`0x3081992`), the "charging" options of the USB DAC mode:

| | GPIO0.14 | GPIO2.0 |
|---|---|---|
| normal: charge and run from USB | 1 | 1 |
| run from USB, do not charge | 0 | 1 |
| run from the battery only | 0 | 0 |

Switching off (`0x3061a5e`): GPIO0.14 = 0, GPIO2.0 = 0, wait 5 ms, GPIO2.6 = 0.

Card slot: GPIO0.11 follows the card only while bit 3 of `0x50010014` is 0, as the stock firmware sets it (`0x030534fe`).
With 1 there it always reads 0, card or not (seen).

Headphone sockets: the code checks GPIO0.13 first; high counts as "3.5 mm in". Otherwise GPIO2.8 high counts as
state 2. On the Echo Mini GILB found GPIO2.8 **low** with a plug in, so read GPIO2.8 with a plug before
relying on it; without one it is 1 on a real ECHO. GPIO2.8 low also selects a second volume table.

## Battery, sound chips and Bluetooth

**Battery**: ADC channel 0, millivolts = reading x 5000 / 1024 (seen: 4184 to 4194 mV on a full one). The five levels start at 3450, 3480, 3550, 3650 and
3830 mV (table at `0x030047f6`). These are the numbers GILB uses for the Echo Mini. "Charged" needs GPIO2.3 high; the pin is read
twice a second.

DACs: two chips on I2C at `0x60` (left) and `0x66` (right), volume registers `0x090001`/`0x090002`. The Echo
Mini has two Cirrus Logic CS43131 at the same addresses, so the ECHO very likely has them too.

- Start-up at `0x3051736`: nearly the same registers and values as in GILB's driver. The differences:
- **Gain**: register `0x080000` gets `0x10` or `0x31`, depending on the option at settings + `0x355` (`0x3061472`).
  GILB always writes `0x10`, the lower output level; the own firmware for the ECHO has the option.
- **Digital filter**: register `0x090000`, option at settings + `0x354` (`0x3061434`). Option 0 to 4: `0x02`, `0x42`, `0x82`,
  `0xC2`, `0x22`. By the CS43131's register map that is fast low latency, fast phase compensated, slow low latency, slow
  phase compensated, and no oversampling.
- The settings menu (module 32, `0x308318a` and `0x30831a6`) writes gain and filter at once, also while music plays: one
  register to both chips, no mute and no power-down around it.
- About 30 registers from `0x180000` to `0x180040`, in four groups, are written here and not by GILB. Purpose unknown.

**Bluetooth** is a separate module that speaks short text messages over UART1. The firmware sends 5-byte commands `C`, letter,
`0`, `0`, zero (built at `0x30675c6`), and `CL06` plus an address to connect to a known device. The module answers with
messages that also begin with `C`: scan results, "connected", and the headphone's keys. Module 21 checks for the greeting
`CV15`. This is the protocol GILB describes for the Echo Mini in `firmware/services/bt_proto.h`. The sound goes to the
module over the wires above. No message chooses the codec.

- **Playing and pausing.** `C` `0x86` (resumed) or `C` `0x87` (paused) goes out first (module 27, `0x3083f2c`, `0x3083ee0`),
  after `0x86` a wait of 100 ms (`0x3083f4e`), and after that `CY0` with the value `0x1E` (unmute) or 0 (mute) (module 0,
  `0x3067ae2` to `0x3067b2e`). All messages share one buffer (`0x3005558`, its length at `0x3004112`).
- **Seen on a real ECHO** (2026-12-31, our own firmware's log): the module answers a message with `CKKK` after about 110 ms.
  `CY0` and `C` `0x86` sent in the same moment got no answer. So send one message, then wait. With that both are answered, but
  the headphones stayed silent all the same.
- **When a song starts** the firmware sends `CY0` `0x1E` alone, no `C` `0x86`: that one only follows a `0x87` (a pause). It
  sends it after the output has begun, and once more with every step of the fade-in (event `0x1D4`). `0x3022a24` holds 0
  playing or 3 paused, `0x3022a20` holds 0 nothing sent yet, 1 after `0x87`, 2 after `0x86`.
- **The volume table** for Bluetooth begins at `0x82`, the one for the socket at `0x78`; both go down 0.5 dB a step.
- **Which way the sound goes:** GPIO2.1 = 1, GPIO2.14 = 0 with headphones connected and nothing in the sockets. A plug wins over
  Bluetooth.
- **The Bluetooth screen** is a module of its own that the 91-entry module table does not list: file offset `0x958cc`, runs at
  `0x307eb90`, `0x2ee8` bytes. While it is open the music is paused. A device picked there gets `CL06` and the address, after
  4 s `CH06`. `CLOK` and `CQO` mean connected. On `CC` with music playing it answers `CH00`, then `CY0` `0x1E`.
- **It pauses a song and starts it again.** Opening that screen pauses a running song (`0x307fa2c`, message `0xF0`). Once the
  headphones are connected (`0x307fbf0`), or on leaving the screen (`0x307fb16`), it goes on (`0xF1`), with the whole start of the
  sound chips. So with this firmware the sound chips always start after the module has connected.
- **Who uses the "connected" flag** (settings + `0x344`, and `0x3022324` for "the sound goes there"): the choice of the volume
  setting and table, the two pins, `CY0`, `0x86`/`0x87`, and the idle and USB checks. Nothing else. The sound chips get the same
  registers for the socket and for Bluetooth, except the volume.
- **Seen:** the same headphones play music with this firmware and stay silent with our own (0.1.53), on the same player.
  Messages, serial port, pins and sound chip registers were compared and are the same, so the reason is still open. The
  scripts for reading the firmware are in the other repository, in
  [`tools/fiio`](https://github.com/shlesh/snowsky-echo-os-rewrite/tree/main/tools/fiio).

There is no message for receiving a file and none for making the player visible to a phone. So sending files to the
player over Bluetooth looks impossible with the module's own firmware; a card or the USB cable has to do that.

## If the OS were rewritten

**Start from GILB, not from zero.** [GILB](https://github.com/AlanRSV/GILB) (GPL-3.0) is a complete
from-source firmware for the Echo Mini: own user interface, gapless playback, all the usual formats, USB,
Bluetooth, themes, and small programs. The Echo Mini has the same chip, the same 91-entry module table and,
as listed above, nearly the same wiring. What an ECHO port needs, as far as known now:

1. A panel driver for 480 x 222 (GILB draws 320 x 170) and layouts for that shape. GILB draws in 16-row bands,
   so the bigger screen does not need a bigger frame buffer.
2. The button table above.
3. File name and flash layout of the ECHO's updater.
4. The two swapped pins ([Pins](#pins)); the socket detection still has to be checked on a player.
5. A tested USB rescue mode first. GILB's authors bricked players during development and needed it. Writing through it
   has been tested on an ECHO.

A firmware built from GILB must be released under GPL-3.0 with its source, so it belongs in its own repo
(this one is Apache 2.0).

Older notes, for a rewrite without GILB:

The parts to replace, hardest first. This list is a judgement, not a plan that has been tried.

1. **Unknown hardware**: display controller and panel setup, DAC and headphone amp control, battery
   charging and power, buttons. None of it is documented here yet. The matching SDK drivers are the
   place to start.
2. **A safe way back**: a tested recovery mode comes before any experiment with modules 0 or 1.
3. SD, filesystem and USB: well understood; FatFs and TinyUSB style libraries could replace them.
4. Decoders: standard formats with open-source decoders that fit a Cortex-M3.
5. UI: plain full-screen RGB565 images and bitmap fonts (see [FORMAT.md](FORMAT.md)).

Patching the stock firmware is far less work and keeps every feature, so that is the approach here.
