#!/usr/bin/env python3
"""echofw - unpack / repack tool for SNOWSKY ECHO (RKnano) firmware images (ECHOVxxx.IMG).

Commands:
  echofw.py info    FW.IMG                    show layout and checksum status
  echofw.py verify  FW.IMG                    check the trailing checksum (exit 1 if bad)
  echofw.py unpack  FW.IMG OUTDIR             -> OUTDIR/images/*.png + OUTDIR/strings.json
  echofw.py pack    FW.IMG OUTDIR NEW.IMG     rebuild FW.IMG with edited PNGs / strings from OUTDIR
  echofw.py apply   FW.IMG PATCH.json [PATCH2.json ...] NEW.IMG
                                              rebuild FW.IMG with the changes listed in patch files

Edits must keep each image's exact width and height, and each string under 100 characters,
so nothing in the file moves. Unchanged input rebuilds to a byte-identical image.
See docs/FORMAT.md for the file layout.
"""
import json
import os
import struct
import sys

import numpy as np
from PIL import Image

HDR_SIZE = 0x200
STR_OFF = 0x75A7CE          # language string tables
IMG_OFF = 0x9B30A0          # "ROCK26IMAGERES" image block
REC, REC_HDR, REC_CHARS = 258, 0x3A, 100   # string record: 58-byte header + 100 UTF-16 chars

LANGS = ["zh-CN", "zh-TW", "en", "ja", "ko", "fr", "de", "it", "es", "pt", "ru", "sv",
         "th", "pl", "da", "nl", "el", "cs", "tr", "he", "ar"]


# ---------------------------------------------------------------- checksum
def _table(poly=0x04C10DB7):
    t = []
    for i in range(256):
        c = i << 24
        for _ in range(8):
            c = ((c << 1) ^ poly) & 0xFFFFFFFF if c & 0x80000000 else (c << 1) & 0xFFFFFFFF
        t.append(c)
    return t


_T = _table()


def rkcrc(data):
    """Rockchip RKCRC32 (poly 0x04C10DB7, init 0, no reflection, no final xor)."""
    crc, t = 0, _T
    for b in data:
        crc = ((crc << 8) & 0xFFFFFFFF) ^ t[((crc >> 24) ^ b) & 0xFF]
    return crc


def checksum_ok(d):
    return rkcrc(d[:-4]) == struct.unpack("<I", d[-4:])[0]


# ---------------------------------------------------------------- layout
def load(path):
    d = bytearray(open(path, "rb").read())
    if d[0x10:0x18] != b"Rockchip" or d[0x30:0x3E] != b"RKnano SDK 1.0" or d[0x1F8:0x200] != b"RKnanoFW":
        sys.exit(f"{path}: not an RKnano firmware image")
    if d[IMG_OFF:IMG_OFF + 14] != b"ROCK26IMAGERES":
        sys.exit(f"{path}: image block not at 0x{IMG_OFF:x} - different firmware layout, offsets need updating")
    return d


def images(d):
    """[(index, width, height, size, absolute_offset)] for every bitmap."""
    n = struct.unpack_from("<I", d, IMG_OFF + 16)[0]
    out = []
    for i in range(n):
        w, h, _x, _y, size, off = struct.unpack_from("<HHHHII", d, IMG_OFF + 0x20 + i * 16)
        out.append((i, w, h, size, IMG_OFF + off))
    return out


def string_tables(d):
    """[(absolute_offset, size)] per language. All tables share one size; the last offset is a sentinel."""
    n = struct.unpack_from("<H", d, STR_OFF)[0]
    offs = struct.unpack_from("<%dI" % (n + 1), d, STR_OFF + 2)
    size = offs[1] - offs[0]
    return [(STR_OFF + offs[i], size) for i in range(n)]


def lang_name(i):
    return LANGS[i] if i < len(LANGS) else str(i)


def read_str(raw):
    """UTF-16LE up to the first NUL code unit (bytes after it can be leftover junk)."""
    for k in range(0, len(raw), 2):
        if raw[k] == 0 and raw[k + 1] == 0:
            raw = raw[:k]
            break
    return raw.decode("utf-16le", "surrogatepass")


def decode565(raw, w, h):
    a = np.frombuffer(raw, dtype=">u2").reshape(h, w).astype(np.uint16)
    r, g, b = (a >> 11) & 31, (a >> 5) & 63, a & 31
    return np.stack([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)], -1).astype(np.uint8)


def encode565(rgb):
    rgb = rgb.astype(np.uint16)
    v = ((rgb[..., 0] >> 3) << 11) | ((rgb[..., 1] >> 2) << 5) | (rgb[..., 2] >> 3)
    return v.astype(">u2").tobytes()


# ---------------------------------------------------------------- editing
def set_image(d, entry, png_path):
    i, w, h, size, off = entry
    im = Image.open(png_path).convert("RGB")
    if im.size != (w, h):
        sys.exit(f"{png_path}: is {im.size[0]}x{im.size[1]}, image {i} must stay {w}x{h}")
    raw = encode565(np.asarray(im))
    if raw == d[off:off + size]:
        return False
    d[off:off + size] = raw
    return True


def set_string(d, tables, lang, idx, text):
    li = LANGS.index(lang) if lang in LANGS else int(lang)
    off, size = tables[li]
    if not 0 <= idx < size // REC:
        sys.exit(f"{lang}[{idx}]: no such string (0..{size // REC - 1})")
    a = off + idx * REC + REC_HDR
    if read_str(bytes(d[a:a + REC_CHARS * 2])) == text:
        return False
    enc = text.encode("utf-16le", "surrogatepass")
    if len(enc) > (REC_CHARS - 1) * 2:
        sys.exit(f"{lang}[{idx}]: {len(text)} characters, max {REC_CHARS - 1}")
    d[a:a + REC_CHARS * 2] = enc + b"\x00" * (REC_CHARS * 2 - len(enc))
    return True


def set_code(d, c, src):
    """Overwrite code bytes, but only if the file holds exactly the bytes the patch expects."""
    off, old, new = int(c["offset"], 16), bytes.fromhex(c["old"]), bytes.fromhex(c["new"])
    if len(old) != len(new):
        sys.exit(f"{src}: {c['offset']}: old and new differ in length")
    cur = bytes(d[off:off + len(old)])
    if cur == new:
        return False
    if cur != old:
        sys.exit(f"{src}: {c['offset']}: found {cur.hex(' ')}, expected {old.hex(' ')} - "
                 "wrong firmware version or conflicting patch, nothing written")
    d[off:off + len(old)] = new
    return True


def finish(d, dst, n_img, n_str, n_code=0):
    d[-4:] = struct.pack("<I", rkcrc(bytes(d[:-4])))
    with open(dst, "wb") as f:
        f.write(d)
    print(f"wrote {dst}: {n_img} images, {n_str} strings and {n_code} code patches changed, "
          "checksum updated")


# ---------------------------------------------------------------- commands
def cmd_info(path):
    d = load(path)
    print(f"size        {len(d)} bytes")
    print(f"checksum    {'OK' if checksum_ok(d) else 'BAD'}")
    print(f"images      {len(images(d))}")
    print(f"languages   {len(string_tables(d))} x {string_tables(d)[0][1] // REC} strings")


def cmd_verify(path):
    ok = checksum_ok(load(path))
    print("checksum OK" if ok else "checksum BAD")
    sys.exit(0 if ok else 1)


def cmd_unpack(path, out):
    d = load(path)
    os.makedirs(f"{out}/images", exist_ok=True)
    for i, w, h, size, off in images(d):
        Image.fromarray(decode565(d[off:off + size], w, h)).save(f"{out}/images/{i:04d}_{w}x{h}.png")
    strings = {}
    for li, (off, size) in enumerate(string_tables(d)):
        strings[lang_name(li)] = [read_str(d[off + r * REC + REC_HDR: off + (r + 1) * REC])
                                  for r in range(size // REC)]
    with open(f"{out}/strings.json", "w", encoding="utf-8", errors="surrogatepass") as f:
        json.dump(strings, f, ensure_ascii=False, indent=1)
    print(f"unpacked {len(images(d))} images and {len(strings)} string tables to {out}")


def cmd_pack(path, src, dst):
    d = load(path)
    n_img = sum(set_image(d, e, p) for e in images(d)
                if os.path.exists(p := f"{src}/images/{e[0]:04d}_{e[1]}x{e[2]}.png"))
    n_str = 0
    sp = f"{src}/strings.json"
    if os.path.exists(sp):
        tables = string_tables(d)
        strings = json.load(open(sp, encoding="utf-8", errors="surrogatepass"))
        for lang, recs in strings.items():
            n_str += sum(set_string(d, tables, lang, r, t) for r, t in enumerate(recs))
    finish(d, dst, n_img, n_str)


def cmd_apply(path, *args):
    """Patch file: {"strings": {"en": {"97": "Recorded File"}}, "images": {"45": "boot.png"},
                 "code": [{"offset": "0x154d92", "old": "2c 61", "new": "00 bf", "note": "..."}]}
    Image paths are relative to the patch file. Keys starting with "_" are ignored (comments)."""
    *patches, dst = args
    d = load(path)
    tables, ims = string_tables(d), images(d)
    n_str = n_img = n_code = 0
    for patch_path in patches:
        with open(patch_path, encoding="utf-8") as f:
            patch = json.load(f)
        base = os.path.dirname(os.path.abspath(patch_path))
        n_str += sum(set_string(d, tables, lang, int(k), v)
                     for lang, recs in patch.get("strings", {}).items() if not lang.startswith("_")
                     for k, v in recs.items() if not k.startswith("_"))
        n_img += sum(set_image(d, ims[int(k)], os.path.join(base, v))
                     for k, v in patch.get("images", {}).items() if not k.startswith("_"))
        n_code += sum(set_code(d, c, patch_path) for c in patch.get("code", []))
    finish(d, dst, n_img, n_str, n_code)


COMMANDS = {"info": (cmd_info, 1), "verify": (cmd_verify, 1), "unpack": (cmd_unpack, 2),
            "pack": (cmd_pack, 3), "apply": (cmd_apply, 3)}   # number of arguments; apply takes 3 or more

if __name__ == "__main__":
    a = sys.argv[1:]
    n = len(a) - 1
    if not a or a[0] not in COMMANDS or n < COMMANDS[a[0]][1] or (n > COMMANDS[a[0]][1] and a[0] != "apply"):
        sys.exit(__doc__)
    COMMANDS[a[0]][0](*a[1:])
