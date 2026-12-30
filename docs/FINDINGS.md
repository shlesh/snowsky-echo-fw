# Findings: ECHO V3.0.0

Notes from going through `ECHOV300.IMG`. String numbers refer to the 454-entry tables
(see [FORMAT.md](FORMAT.md)). Code addresses are explained in [OS-NOTES.md](OS-NOTES.md).
**The fixes are tested in emulation. An image with the default fixes and the Cyberpunk theme installed and
started on one real ECHO on 2026-12-30; 24-bit/96 kHz
FLACs then played without skipping and with complete endings. Other formats and optional patches are untested there.**

## Bugs in the code

### Songs skip after a few seconds: fixed

Patch: [`playback-skip-fix.json`](../patches/playback-skip-fix.json). Affects every format.

The decoder reads the file ahead in the background, 8 KB at a time, and keeps a Busy flag while a
read is running. Right after starting a read, the firmware clears that flag itself (FLAC module 78,
`0x1002182`). Only the "read finished" interrupt should do that; Rockchip's SDK source has no such line.

If the card answers quickly nobody notices. If a read takes longer than the decoder needs to use up
the other buffer, the decoder thinks it is idle and starts a second read into the same buffer. The
data gets mixed up and the decoder reports an error or crashes, and the player stops that song. High-bitrate
files use up buffers faster, so they hit it first.

The fix turns that one instruction into a no-op, in all ten decoders.

| Emulated test | Stock | Fixed |
|---|---|---|
| FLAC, every read takes 5, 8 or 12 ms, or some take up to 60 ms (20 runs) | 14 corrupted or crashed | 20 bit-exact |
| WAV, fast card (3 files) | 3 lose audio | 3 bit-exact |
| Seeking right after a read started (3 files) | 3 crash | 3 work |

A second set of emulated runs used files shaped like a real library: 16/44.1 with block size 4608 at about
1,180 kbps, and 24/96 at about 3,400 kbps. Stock played both with 8 ms reads. On the 24/96 file it broke at
10 ms and above and in both random-delay runs; on the 16/44.1 file it broke only at 20 ms. The fixed firmware was
bit-exact in every run it was given (24/96 up to 15 ms per read; 16/44.1 up to 8 ms and with random delays to 60 ms).

MP3, WMA, AAC, OGG, ALAC, APE and DSD have the same faulty instruction and the same fix, but were
checked by reading the code, not by running them. With very slow reads (60 ms) the fixed firmware can
still have a short gap in the sound; it no longer skips.

### The end of every FLAC is cut off: fixed

Patch: [`flac-last-block-fix.json`](../patches/flac-last-block-fix.json). The end-of-track check ran before the
last block was handed over, so up to 0.1 s was lost. The same check ended FLACs without a stated
length immediately; those now play.

### GPT-partitioned SD cards do not work: optional patch

Patch: [`gpt-card-support.json`](../patches/gpt-card-support.json). The firmware only knows MBR partition tables and
mounts a GPT card as garbage, which can look like "card too big". Reformatting the card with an MBR
partition table solves it without a patch. The patch changes code that runs at boot, so it is
**not in the default build**.

### SD card size: there is no limit in the firmware

The advertised maximum is not enforced anywhere. In emulation the stock firmware reads files at the
end of 64 GB, 256 GB, 512 GB, 1 TB and 2 TB cards. What does exist is a limit of 8192 songs in the
media library lists, and folder sorting, which handles at most 6000 entries per folder.

FiiO's ECHO FAQ says cards up to 256 GB are supported because of the main chip. No such limit was found in the
firmware, and bigger cards work in the emulator, but nobody has tried one on a player for this project.

### Known, not fixed

- WAV: the last block (up to 0.06 s) is dropped, like FLAC had.
- FLAC: the first block after a seek does not match the original audio (up to 0.1 s), and seeking works
  in whole seconds, landing up to about 0.6 s before that second.
- FLAC with variable block sizes probably does not play (from reading the code; such files are rare).
- If internal storage cannot be mounted at boot, the firmware formats it.
- The media library limit of 8192 songs.

## Leftovers from the generic SDK

The text and code still carry features the ECHO doesn't have: Bluetooth (pairing,
scanning, BT volume), FM radio (regions, presets), voice/line-in/FM recording, a
dictionary (`Copy WOOOOODX.DIC to card!`), video and photo viewers, a calculator,
a stopwatch, and a Chinese lunar calendar (heavenly stems, zodiac animals). Some of
these may be reachable in the code; nobody has checked yet.

## English text problems

Fixed by [`patches/en-text-fixes.json`](../patches/en-text-fixes.json):

| # | Stock | Patched |
|---|-------|---------|
| 97 | RECORE FILE | Recorded Files |
| 102 | Breakpoint player | Resume Playback |
| 118 | Charging mode when setting UAC status | Charging in USB DAC Mode |
| 233 | UAC charging mode | USB DAC Charging Mode |
| 240 / 242 / 243 | Magnetic tape style / VU watch style / Cadence style | Cassette / VU Meter / Rhythm Style |
| 251 | Folder Jumping Song | Play Across Folders |
| 263, 286, 382 | trailing spaces ("Filter ", "Japan ", "Text Settings   ") | trimmed |
| 276 | Volume button swap | Swap Volume Buttons |
| 279 | Lyrics switch | Lyrics |
| 346 | 1 Minutes | 1 Minute |
| 353 | Midnight black | Midnight Black |
| 354 | Galaxy Green | Stellar Green (the name in the release notes) |
| 369 / 446 | język polski | Polski |
| 371 / 448 | Hollands | Nederlands |
| 373 / 450 | Číština (misspelled) | Čeština |
| 387 | Back paper selection | Background |
| 418–420 | 10s, 20s, 30s | 10 s, 20 s, 30 s (matches "5 s") |

Left alone on purpose:

- **"Spanish" → "Español"** and **"Arabic" → "العربية"**: `ñ` never appears in any stock
  string, so the font may not have it; Arabic needs shaping that the language list may not do.
- **"Unique"** EQ preset: unclear what the Chinese original means.

## Translation problems in other languages

| Language | # | Stock | Problem |
|----------|---|-------|---------|
| Korean | 4 | 제가 제일 좋아하는 거. | Reads "the thing I like most" instead of "Favorites" (즐겨찾기) |
| Turkish | 4 | En sevdiğim şey. | Same problem (should be Favoriler) |
| Hebrew | 6 | צורת הצילצול | Means "ringtone format", not "Tools" |
| Arabic | 6 | نسق الانذار | Means "alarm format", not "Tools" |
| Spanish | 1 | Conjunto musicall | Typo, and "music set" is a literal translation of "Music Settings" |
| Many | 1 | "Musikset", "Muziekset", "Musiksæt", "Μουσικό σετ" | Same literal "music set" translation |

A full review needs native speakers; `echofw.py unpack` writes every table to `strings.json`.

## Behaviour (from the release notes)

- File browser: folders first, then files, natural sort (numbers by value, Chinese by pinyin).
- "Previous" restarts the track if more than 3 s in, otherwise goes to the previous track.
- UAC (USB DAC) charging mode toggles with a single press of the menu key.
- Up to 9 e-books remember their position.
