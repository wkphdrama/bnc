#!/usr/bin/env python3
"""把 testdata 的 5 分鐘觀測檔、每小時 BRDC 和 SSR 合併成 BNC 後處理 PPP 的輸入檔。

用法: python3 prepare.py [--start 0] [--end 3] [--interval 30]
"""
import argparse
import datetime as dt
from pathlib import Path

HERE = Path(__file__).resolve().parent


def header_end(lines):
    return next(i for i, l in enumerate(lines) if "END OF HEADER" in l) + 1


def epoch(line, first):
    p = line.split()[first:first + 6]
    return dt.datetime(*map(int, p[:5])) + dt.timedelta(seconds=float(p[5]))


def read(path):
    return path.read_text().splitlines(keepends=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, default=HERE.parent.parent / "testdata")
    ap.add_argument("--out", type=Path, default=HERE / "Input")
    ap.add_argument("--year", type=int, default=2026)
    ap.add_argument("--doy", type=int, default=364)
    ap.add_argument("--start", type=int, default=0, help="開始小時")
    ap.add_argument("--end", type=int, default=3, help="結束小時（不含）")
    ap.add_argument("--interval", type=int, default=30, help="觀測取樣間隔 [秒]")
    a = ap.parse_args()
    if not 0 <= a.start < a.end <= 24:
        ap.error("需要 0 <= start < end <= 24")
    day = dt.datetime(a.year, 1, 1) + dt.timedelta(days=a.doy - 1)
    t0, t1 = (day + dt.timedelta(hours=h) for h in (a.start, a.end))

    def hourly(prefix, suffix, first, last):
        for h in range(first, last):
            t = day + dt.timedelta(hours=h)
            f = a.data / f"{prefix}_S_{t:%Y%j%H}00_01H_{suffix}"
            if f.exists():
                yield f

    a.out.mkdir(parents=True, exist_ok=True)

    # 觀測檔：標頭的觀測類型必須一致才能直接接起來
    types, n = None, 0
    with open(a.out / "RCTP.rnx", "w") as out:
        for f in sorted(a.data.glob(f"RCTP{a.doy:03d}[0-9][0-9][0-9][0-9].{a.year % 100:02d}o")):
            if not a.start <= int(f.name[7:9]) < a.end:
                continue
            lines = read(f)
            i = header_end(lines)
            cur = [l for l in lines[:i] if "OBS TYPES" in l]
            if types is None:
                types = cur
                out.writelines(lines[:i])
            elif cur != types:
                raise SystemExit(f"{f.name}: 觀測類型和前面的檔案不同")
            keep = False
            for l in lines[i:]:
                if l[0] == ">":
                    s = (epoch(l, 1) - day).total_seconds()
                    keep = abs(s - round(s / a.interval) * a.interval) < 1e-3
                    n += keep
                if keep:
                    out.write(l)
    if not n:
        raise SystemExit("找不到觀測資料")

    # 星曆：前一日最後一小時（若有）到隔日第一小時，BNC 會依 IOD 挑選
    nav = list(hourly("BRDC00WRD", "MN.rnx", -1, 25))
    if not nav:
        raise SystemExit("找不到 BRDC")
    with open(a.out / "BRDC.rnx", "w") as out:
        for k, f in enumerate(nav):
            lines = read(f)
            out.writelines(lines if k == 0 else lines[header_end(lines):])

    # SSR：輸出檔名必須以 SSRA 開頭，BNC 才會當成 APC 改正
    m, keep = 0, False
    with open(a.out / "SSRA00GMV0.ssr", "w") as out:
        for f in hourly("SSRA00GMV0", "MC.ssr", a.start, a.end + 1):
            with open(f) as src:
                for l in src:
                    if l[0] == ">":
                        # 從開始前 1 分鐘取起
                        keep = t0 - dt.timedelta(minutes=1) <= epoch(l, 2) < t1
                        m += keep
                    if keep:
                        out.write(l)
    if not m:
        raise SystemExit("找不到 SSR")
    print(f"{t0} - {t1}: {n} 個觀測 epoch, {len(nav)} 個星曆檔, {m} 個 SSR 區塊 -> {a.out}")


if __name__ == "__main__":
    main()
