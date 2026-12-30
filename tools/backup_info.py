#!/usr/bin/env python3
"""What a player's rescue-mode backup holds, by structure. Reads the backup file only.

    python tools/backup_info.py backup.bin                       which parts hold data, firmware headers, versions
    python tools/backup_info.py backup.bin hex SECTOR [COUNT]    a few sectors as hex, zero lines left out
    python tools/backup_info.py backup.bin text SECTOR COUNT     readable text in some sectors
    python tools/backup_info.py --test

The backup comes from snowsky-echo-os-rewrite's tools/rescue_read.py; sectors count from its start (storage sector
0x2000). It holds FiiO's firmware and the player's settings, perhaps names of songs and Bluetooth devices: do not
publish it, and look at what this prints before sharing that.
"""
import re, struct, sys, zlib

STEP = 64


def runs(read, total):
    """[kind, first, end] of zero / ff / data stretches, in steps of 64 sectors"""
    r = []
    for at in range(0, total, STEP):
        b = read(at, STEP)
        k = "zero" if not any(b) else "ff" if b.count(255) == len(b) else "data"
        if r and r[-1][0] == k:
            r[-1][2] = at + STEP
        else:
            r.append([k, at, at + STEP])
    return r


def modules(d):
    """The module table of a firmware's code: [(img, run, size)], or [] """
    base, n = struct.unpack_from("<II", d, 0x200)
    if base >> 16 != 0x0305 or not 0 < n < 400:
        return []
    return [struct.unpack_from("<III", d, 0x208 + i * 32) for i in range(n)]


def report(read, total, out):
    for k, a, e in runs(read, total):
        line = "%-4s 0x%06X-0x%06X %7d KB" % (k, a, e, (e - a) // 2)
        if k == "data":
            d = read(a, min(e - a, 2048))
            i = next(i for i, c in enumerate(d) if c)
            line += "  packs to %3d %%  first +0x%X %s" % (100 * len(zlib.compress(d, 1)) // len(d), i, d[i:i + 16].hex())
        out(line)
    for at in range(0, total, 0x800):
        d = read(at, 1)
        if d[0x1F8:0x200] == b"RKnanoFW":
            d = read(at, 0x1000)
            size = struct.unpack_from("<I", d, 0x1F4)[0]
            m = modules(d)
            words = sorted(set(re.findall(rb"(?:V\d\.\d\.\d|20[12]\d[-/.]?[01]\d[-/.]?[0-3]\d|[A-Z][a-z]{2} [ 0-3]\d 20\d\d|"
                                          rb"\d\d:\d\d:\d\d|ECHO ?V?\w*IMG|RKnano SDK [\d.]+)", d[:0x180000])))
            out("firmware at 0x%06X: %d sectors to its header copy, %d modules, code %s" %
                (at, size >> 9, len(m), " ".join("%x" % x[2] for x in m[:12])))
            out("   sections: " + " ".join("%x" % v for v in struct.unpack_from("<12I", d, 0x50)))
            out("   text: " + ", ".join(w.decode() for w in words[:24]))


def hexdump(d, base, out):
    for i in range(0, len(d), 32):
        b = d[i:i + 32]
        if any(b):
            out("%06X %s |%s|" % (base + i, b.hex(" ", 4), "".join(chr(c) if 32 <= c < 127 else "." for c in b)))


def text(d, out):
    for m in re.finditer(rb"[ -~]{5,}|(?:[ -~]\0){4,}", d):
        s = m.group()
        out("%06X %s" % (m.start(), (s.replace(b"\0", b"") if b"\0" in s else s).decode()))


def test():
    head = bytearray(512)
    head[0x1F4:0x200] = struct.pack("<I8s", 100 * 512, b"RKnanoFW")
    code = struct.pack("<II", 0x03050000, 2) + struct.pack("<8I", 0x03050B00, 0x03050000, 0x1234, *[0] * 5) * 2 + b"V9.8.7 hello"
    d = bytes(head) + code + bytes(0x800 * 512 - 512 - len(code)) + b"\xFF" * (STEP * 512) + b"S\0a\0v\0e\0d\0"
    d += bytes(-len(d) % (0x800 * 512))
    said = []

    def read(at, n):
        return d[at * 512:(at + n) * 512]

    report(read, len(d) // 512, said.append)
    assert [s[:4] for s in said[:5]] == ["data", "zero", "ff  ", "data", "zero"], said
    assert "2 modules, code 1234 1234" in said[5] and "V9.8.7" in said[7], said
    text(d, said.append)
    assert said[-1].endswith(" Saved")
    hexdump(d[:1024], 0, said.append)
    assert "RKnanoFW" in "".join(said)
    print("backup_info: ok")


def main():
    a = sys.argv[1:]
    if a == ["--test"]:
        return test()
    if not a or len(a) > 1 and a[1] not in ("hex", "text"):
        sys.exit(__doc__)
    f = open(a[0], "rb")

    def read(at, n):
        f.seek(at * 512)
        return f.read(n * 512)

    if len(a) == 1:
        report(read, f.seek(0, 2) // 512, print)
    else:
        at, n = int(a[2], 0), int(a[3], 0) if len(a) > 3 else 1
        hexdump(read(at, n), 0, print) if a[1] == "hex" else text(read(at, n), print)


if __name__ == "__main__":
    main()
