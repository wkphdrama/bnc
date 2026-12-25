#!/usr/bin/env python3
"""Keep only the given observation types in a RINEX 3 observation file.

BNC 2.12 has no signal selection: per band it uses the last code in the file.
This writes a file that holds only the signals BNC 2.13 used here
(G: C1C C2W, R: C1C C2C, E: C1C C5Q, with their phases).

usage: python3 select_signals.py IN.obs OUT.obs
"""
import sys

KEEP = {"G": ["C1C", "L1C", "C2W", "L2W"],
        "R": ["C1C", "L1C", "C2C", "L2C"],
        "E": ["C1C", "L1C", "C5Q", "L5Q"]}


def main(src_path, out_path):
    src = open(src_path).read().splitlines()
    types, hdr, i, cur = {}, [], 0, None
    while True:
        line = src[i]; i += 1
        if line[60:].startswith("SYS / # / OBS TYPES"):
            if line[0] != " ":
                cur = line[0]; types[cur] = []
            types[cur] += line[7:60].split()
            continue
        if line[60:].startswith("END OF HEADER"):
            end = line
            break
        hdr.append(line)
    keep, tl = {}, []
    for s, ts in types.items():
        k = [t for t in ts if t in KEEP.get(s, [])]
        if k:
            keep[s] = k
            tl.append((f"{s}  {len(k):3d} " + " ".join(k)).ljust(60) + "SYS / # / OBS TYPES")
    out = hdr + tl + [end]
    while i < len(src):
        line = src[i]; i += 1
        if line.startswith(">"):
            sats = []
            for _ in range(int(line[32:35])):
                s = src[i]; i += 1
                if s[0] not in keep:
                    continue
                vals = {t: s[3 + 16 * j:3 + 16 * (j + 1)] for j, t in enumerate(types[s[0]])}
                sats.append(s[:3] + "".join(vals.get(t, "").ljust(16) for t in keep[s[0]]).rstrip())
            out.append(line[:32] + f"{len(sats):3d}" + line[35:])
            out += sats
    open(out_path, "w").write("\n".join(out) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:3])
