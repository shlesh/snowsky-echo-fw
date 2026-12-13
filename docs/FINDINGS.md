# Findings: ECHO V3.0.0

Notes from going through `ECHOV300.IMG`. String numbers refer to the 454-entry tables
(see [FORMAT.md](FORMAT.md)).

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
