#!/usr/bin/env python3
"""Play a FLAC or 16/24-bit WAV through the firmware's own decoder and compare every sample.

  playtest.py FW.IMG song.flac                      quick storage, whole file
  playtest.py FW.IMG song.flac --lat 8              every 8 KB read takes 8 ms
  playtest.py FW.IMG song.flac --rand 7,0.02,60     2 % of reads take up to 60 ms (seed 7)
  playtest.py FW.IMG song.flac --max 2              first 2 seconds only
  playtest.py FW.IMG song.flac --seek 3000,500      seek to these positions (ms) afterwards

Needs unicorn, capstone, a C compiler, and ffmpeg for the reference audio. Exit code 1 on failure.
Prints one line: played/expected seconds, bit-exact or first bad position, overlapping reads
(must be 0; more than 0 is the song-skipping bug) and late blocks (audible gaps, not skips)."""
import argparse, os, random, subprocess, sys
from core2 import Player

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('img'); ap.add_argument('song')
ap.add_argument('--lat', type=float, default=0.5); ap.add_argument('--rand', default='')
ap.add_argument('--max', type=float, default=1e9); ap.add_argument('--clock', type=float, default=200)
ap.add_argument('--seek', default='')
a = ap.parse_args()
wav = a.song.lower().endswith('.wav')
lat = lambda i, t: a.lat * 1e6
if a.rand:
    seed, prob, mx = a.rand.split(','); R = random.Random(int(seed))
    lat = lambda i, t: (R.uniform(a.lat, float(mx)) if R.random() < float(prob) else a.lat) * 1e6
p = Player(a.img, a.song, codec=3 if wav else 6, module=76 if wav else 78, lat=lat, clock=a.clock)
out, note = b'', ''
try:
    if p.boot(): out = p.play(a.max)
except Exception as e:
    p.err = f'DECODER CRASHED ({e})'; out = b''.join(p.out)
if not hasattr(p, 'info'): sys.exit(f'{a.song}: could not open: {p.err}')
i = p.info; fmt = 's16le' if i['bps'] == 16 else 's24le'
ref = subprocess.run(['ffmpeg', '-v', 'error', '-i', a.song, '-f', fmt, '-'], stdout=subprocess.PIPE, check=True).stdout
fr = i['bps'] // 8 * i['ch']; n = min(len(out), len(ref)); sec = lambda b: b / fr / i['rate']
bad = None if out[:n] == ref[:n] else next(k for k in range(n) if out[k] != ref[k])
short = a.max > 1e8 and len(ref) - len(out) > 16384 * fr
if a.seek and not p.err:
    try:
        for ms in a.seek.split(','):
            p.state = 'seeking'; p.c.a2b(1, 11, int(ms))
            if not p.c.run_until(lambda: p.state == 'seek_done', 8000): p.err = 'seek hang'; break
            p.out = []; p.play(0.5); hit = sum(ref.find(o) >= 0 for o in p.out)
            note += f' | seek {ms} ms: {hit}/{len(p.out)} blocks match, last at {sec(max(0, ref.find(p.out[-1]))):.2f} s'
    except Exception as e: p.err = f'DECODER CRASHED on seek ({e})'
ok = bad is None and not p.err and not p.overlap and not short and out
print(f"{'PASS' if ok else 'FAIL'} {os.path.basename(a.song)} {i['rate']}/{i['bps']} played {sec(len(out)):.2f}/{sec(len(ref)):.2f} s "
      f"{'bit-exact' if bad is None else f'BAD at {sec(bad):.3f} s'} overlapping reads {p.overlap} late blocks {p.under} {p.err or ''}{note}")
sys.exit(not ok)
