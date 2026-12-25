#!/usr/bin/env python3
"""Compare PPP solutions of MIZU against the IGS weekly SINEX position.

usage: python3 compare.py Output/bnc.log Input/madocalib_MIZU_20250401-0000.pp.pos
       python3 compare.py [LABEL=]FILE ...      (BNC log files or RTKLIB .pos files)
"""
import math
import re
import sys

# MIZU, IGS weekly SINEX, GPS week 2360 (IGS0OPSSNX_20250890000_07D_07D_SOL)
REF = (-3.85717127109887e+06, 3.10869276029177e+06, 4.00404009876827e+06)
A = 6378137.0
F = 1 / 298.257223563
E2 = F * (2 - F)


def ell2xyz(lat, lon, h):
    lat, lon = math.radians(lat), math.radians(lon)
    n = A / math.sqrt(1 - E2 * math.sin(lat) ** 2)
    return ((n + h) * math.cos(lat) * math.cos(lon),
            (n + h) * math.cos(lat) * math.sin(lon),
            (n * (1 - E2) + h) * math.sin(lat))


def xyz2latlon(x, y, z):
    lon = math.atan2(y, x)
    p = math.hypot(x, y)
    lat = math.atan2(z, p * (1 - E2))
    for _ in range(10):
        n = A / math.sqrt(1 - E2 * math.sin(lat) ** 2)
        lat = math.atan2(z + E2 * n * math.sin(lat), p)
    return lat, lon


LAT, LON = xyz2latlon(*REF)


def neu(x):
    d = [x[i] - REF[i] for i in range(3)]
    sl, cl, so, co = math.sin(LAT), math.cos(LAT), math.sin(LON), math.cos(LON)
    return (-sl * co * d[0] - sl * so * d[1] + cl * d[2],
            -so * d[0] + co * d[1],
            cl * co * d[0] + cl * so * d[1] + sl * d[2])


def read_bnc(path):
    out = {}
    for line in open(path):
        m = re.search(r"\d{4}-\d\d-\d\d_(\d\d:\d\d:\d\d)\.000 \S+ X = (\S+) Y = (\S+) Z = (\S+)", line)
        if m:
            out[m.group(1)] = neu(tuple(map(float, m.group(2, 3, 4))))
    return out


def read_pos(path):
    out = {}
    for line in open(path):
        if line.startswith("%") or not line.strip():
            continue
        p = line.split()
        out[p[1][:8]] = neu(ell2xyz(float(p[2]), float(p[3]), float(p[4])))
    return out


def rms(d, keys):
    return [math.sqrt(sum(d[k][i] ** 2 for k in keys) / len(keys)) for i in range(3)]


def converged(d, limit=0.10):
    keys = sorted(d)
    for i, k in enumerate(keys):
        if all(math.hypot(d[j][0], d[j][1]) < limit for j in keys[i:]):
            return k
    return None


def read_any(path):
    with open(path) as f:
        head = f.read(4096)
    return read_pos(path) if head.lstrip().startswith("%") else read_bnc(path)


def main():
    args = sys.argv[1:]
    if len(args) == 2 and "=" not in "".join(args):
        return main_two(*args)
    sols = []
    for a in args:
        label, _, path = a.rpartition("=")
        sols.append((label or path, read_any(path)))
    common = sorted(set.intersection(*(set(d) for _, d in sols)))
    w = max(len(l) for l, _ in sols)
    print(f"共同 epoch {len(common)} 筆（{common[0]}–{common[-1]}）")
    print(f"{'':{w}}  {'全時段 RMS N/E/U (m)':>24}  {'後30分 RMS N/E/U (m)':>24}  {'水平<10cm起點':>12}")
    late = [k for k in common if k >= "00:30:00"]
    for label, d in sols:
        a, b = rms(d, common), rms(d, late)
        print(f"{label:{w}}  {a[0]:7.3f} {a[1]:7.3f} {a[2]:7.3f}   {b[0]:7.3f} {b[1]:7.3f} {b[2]:7.3f}   "
              f"{converged({k: d[k] for k in common}) or '-':>12}")


def main_two(bnc_path, pos_path):
    bnc, mad = read_bnc(bnc_path), read_pos(pos_path)
    common = sorted(set(bnc) & set(mad))
    print(f"BNC 解 {len(bnc)} 筆, MADOCALIB 解 {len(mad)} 筆, 共同 {len(common)} 筆")
    for name, d in (("BNC", bnc), ("MADOCALIB", mad)):
        for label, keys in (("全時段", common), ("後30分", [k for k in common if k >= "00:30:00"])):
            r = rms(d, keys)
            print(f"{name:10s} {label}  N {r[0]:6.3f}  E {r[1]:6.3f}  U {r[2]:6.3f} m RMS  ({len(keys)} 筆)")
    print("水平誤差持續 <10 cm 起點: BNC", converged(bnc), " MADOCALIB", converged(mad))
    for k in ("00:05:00", "00:10:00", "00:20:00", "00:30:00", "00:45:00", "00:59:30"):
        if k in bnc and k in mad:
            b, m = bnc[k], mad[k]
            print(f"{k}  BNC N{b[0]:+.3f} E{b[1]:+.3f} U{b[2]:+.3f}   "
                  f"MADOCALIB N{m[0]:+.3f} E{m[1]:+.3f} U{m[2]:+.3f}")


if __name__ == "__main__":
    main()
