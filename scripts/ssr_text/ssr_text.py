#!/usr/bin/env python3
"""Convert RTCM3 SSR files to plain text and back, bit for bit.

Supported messages (the same set BNC decodes):
  RTCM-SSR  1057-1068 GPS/GLONASS, 1240-1263 Galileo/QZSS/SBAS/BDS,
            1264 VTEC, 1265-1270 phase biases
  IGS-SSR   4076, all subtypes (orbit, clock, combined, HR clock,
            code bias, phase bias, URA, VTEC)

Anything else (other RTCM3 messages, frames with a bad CRC, bytes between
frames) is kept as a HEX line, so
    text2ssr(ssr2text(data)) == data
holds for every input file.

Usage:
  ssr_text.py decode  IN.rtcm3 [-o OUT.txt]
  ssr_text.py encode  IN.txt   [-o OUT.rtcm3]
  ssr_text.py verify  IN.rtcm3            (decode, encode, compare)
  ssr_text.py bnc     IN.rtcm3|IN.txt [-o OUT.ssr] [--ref TIME] [--staid NAME] [--format 2.13|2.12]
                      (BNC ASCII correction file for BNC's post-processing PPP)
"""

import argparse
import datetime
import math
import os
import re
import sys

FORMAT_LINE = "# BNC SSR text v1"

# --------------------------------------------------------------------------
# CRC-24Q and bit access
# --------------------------------------------------------------------------
_CRC_TABLE = []
for _i in range(256):
    _c = _i << 16
    for _ in range(8):
        _c <<= 1
        if _c & 0x1000000:
            _c ^= 0x1864CFB
    _CRC_TABLE.append(_c & 0xFFFFFF)


def crc24q(data):
    crc = 0
    for b in data:
        crc = ((crc << 8) & 0xFFFFFF) ^ _CRC_TABLE[(crc >> 16) ^ b]
    return crc


class BitReader:
    def __init__(self, data):
        self.value = int.from_bytes(data, "big") if data else 0
        self.nbits = len(data) * 8
        self.pos = 0

    def u(self, n):
        if self.pos + n > self.nbits:
            raise ValueError("message too short")
        v = (self.value >> (self.nbits - self.pos - n)) & ((1 << n) - 1)
        self.pos += n
        return v

    def s(self, n):
        v = self.u(n)
        return v - (1 << n) if v & (1 << (n - 1)) else v

    def rest(self):
        n = self.nbits - self.pos
        return n, self.u(n) if n else 0


class BitWriter:
    def __init__(self):
        self.value = 0
        self.nbits = 0

    def u(self, n, v):
        if v < 0 or v >= (1 << n):
            raise ValueError("value %d does not fit in %d unsigned bits" % (v, n))
        self.value = (self.value << n) | v
        self.nbits += n

    def s(self, n, v):
        if v < -(1 << (n - 1)) or v >= (1 << (n - 1)):
            raise ValueError("value %d does not fit in %d signed bits" % (v, n))
        self.u(n, v & ((1 << n) - 1))

    def tobytes(self, nbytes=None):
        need = (self.nbits + 7) // 8
        if nbytes is None:
            nbytes = need
        if nbytes < need:
            raise ValueError("len=%d is shorter than the content" % nbytes)
        pad = nbytes * 8 - self.nbits
        return (self.value << pad).to_bytes(nbytes, "big")


# --------------------------------------------------------------------------
# Field definitions: name, bits, signed, scale, decimals, unit
# Values in the text are physical values (raw integer * scale); a field
# with scale None is printed as its raw integer.
# --------------------------------------------------------------------------
def F(name, bits, signed=False, scale=None, dec=0, add=0):
    return (name, bits, signed, scale, dec, add)


ORBIT = [F("dr", 22, True, 1e-4, 4), F("da", 20, True, 4e-4, 4),
         F("dc", 20, True, 4e-4, 4), F("ddr", 21, True, 1e-6, 6),
         F("dda", 19, True, 4e-6, 6), F("ddc", 19, True, 4e-6, 6)]
CLOCK = [F("c0", 22, True, 1e-4, 4), F("c1", 21, True, 1e-6, 6),
         F("c2", 27, True, 2e-8, 8)]
HRCLK = [F("hr", 22, True, 1e-4, 4)]
URA = [F("ura", 6)]
CBIAS_SAT = []
CBIAS_ONE = [F("sig", 5), F("b", 14, True, 1e-2, 2)]
# yaw angle pi/256 rad = 0.703125 deg, yaw rate pi/8192 rad/s = 0.02197265625 deg/s
PBIAS_SAT = [F("yaw", 9, False, 180.0 / 256, 6), F("yawrate", 8, True, 180.0 / 8192, 11)]
PBIAS_ONE = [F("sig", 5), F("int", 1), F("wl", 2), F("disc", 4),
             F("b", 20, True, 1e-4, 4)]

SYS_LETTER = {"GPS": "G", "GLO": "R", "GAL": "E", "QZS": "J", "SBS": "S", "BDS": "C"}
LETTER_SYS = {v: k for k, v in SYS_LETTER.items()}

RTCM_BASE = {1057: "GPS", 1063: "GLO", 1240: "GAL", 1246: "QZS", 1252: "SBS", 1258: "BDS"}
RTCM_OFS = ["ORBIT", "CLOCK", "CBIAS", "COMBINED", "URA", "HR"]
RTCM_PBIAS = {1265: "GPS", 1266: "GLO", 1267: "GAL", 1268: "QZS", 1269: "SBS", 1270: "BDS"}
RTCM_VTEC = 1264

IGS_BASE = {21: "GPS", 41: "GLO", 61: "GAL", 81: "QZS", 101: "BDS", 121: "SBS"}
IGS_OFS = ["ORBIT", "CLOCK", "COMBINED", "HR", "CBIAS", "PBIAS", "URA"]
IGS_VTEC = 201


def rtcm_type(num):
    """(sys, kind) for an RTCM-SSR message number, or None."""
    if num == RTCM_VTEC:
        return (None, "VTEC")
    if num in RTCM_PBIAS:
        return (RTCM_PBIAS[num], "PBIAS")
    for base, sys_ in RTCM_BASE.items():
        if base <= num < base + len(RTCM_OFS):
            return (sys_, RTCM_OFS[num - base])
    return None


def rtcm_number(sys_, kind):
    if kind == "VTEC":
        return RTCM_VTEC
    if kind == "PBIAS":
        return {v: k for k, v in RTCM_PBIAS.items()}[sys_]
    base = {v: k for k, v in RTCM_BASE.items()}[sys_]
    return base + RTCM_OFS.index(kind)


def igs_type(sub):
    if sub == IGS_VTEC:
        return (None, "VTEC")
    for base, sys_ in IGS_BASE.items():
        if base <= sub < base + len(IGS_OFS):
            return (sys_, IGS_OFS[sub - base])
    return None


def igs_number(sys_, kind):
    if kind == "VTEC":
        return IGS_VTEC
    base = {v: k for k, v in IGS_BASE.items()}[sys_]
    return base + IGS_OFS.index(kind)


def header_fields(igs, sys_, kind):
    """Header fields after the message number (and IGS version/subtype)."""
    epoch_bits = 17 if (sys_ == "GLO" and not igs) else 20
    h = [F("epoch", epoch_bits), F("ui", 4), F("mmi", 1)]
    refd = kind in ("ORBIT", "COMBINED")
    if refd and not igs:
        h.append(F("refd", 1))
    h += [F("iod", 4), F("prov", 16), F("sol", 4)]
    if refd and igs:
        h.append(F("refd", 1))
    if kind == "PBIAS":
        h += [F("disp", 1), F("mw", 1)]
    return h


def satid_bits(igs, sys_):
    if igs:
        return 6
    return {"GLO": 5, "QZS": 4}.get(sys_, 6)


def iod_fields(igs, sys_, layout="std"):
    if igs:
        return [F("iod", 8)]
    if sys_ == "BDS" and layout == "rtklib":
        return [F("iod", 10), F("iodcrc", 24)]   # RTKLIB / MADOCALIB encoder
    if sys_ == "GAL":
        return [F("iod", 10)]
    if sys_ == "SBS":
        return [F("toe", 9), F("iod", 24)]   # t0 modulo (x16 s), IODCRC
    if sys_ == "BDS":
        return [F("toe", 10), F("iod", 8)]   # toe modulo (x8 s), IOD
    return [F("iod", 8)]


def sat_fields(igs, sys_, kind, layout="std"):
    if kind == "ORBIT":
        return iod_fields(igs, sys_, layout) + ORBIT
    if kind == "CLOCK":
        return CLOCK
    if kind == "COMBINED":
        return iod_fields(igs, sys_, layout) + ORBIT + CLOCK
    if kind == "HR":
        return HRCLK
    if kind == "URA":
        return URA
    if kind == "CBIAS":
        return CBIAS_SAT
    if kind == "PBIAS":
        return PBIAS_SAT
    raise ValueError(kind)


VTEC_HEAD = [F("epoch", 20), F("ui", 4), F("mmi", 1), F("iod", 4), F("prov", 16),
             F("sol", 4), F("q", 9, False, 0.05, 2)]
VTEC_LAYER = [F("h", 8, False, 10000.0, 0)]
COEF = F("v", 16, True, 0.005, 3)


# --------------------------------------------------------------------------
# Field value <-> text
# --------------------------------------------------------------------------
def fmt_value(field, raw):
    name, bits, signed, scale, dec, add = field
    if scale is None:
        return str(raw + add)
    return "%.*f" % (dec, raw * scale)


def parse_value(field, text):
    name, bits, signed, scale, dec, add = field
    if scale is None:
        return int(text) - add
    return int(round(float(text) / scale))


def read_fields(br, fields, out):
    for f in fields:
        out[f[0]] = br.s(f[1]) if f[2] else br.u(f[1])


def write_fields(bw, fields, vals):
    for f in fields:
        if f[0] not in vals:
            raise ValueError("missing field '%s'" % f[0])
        (bw.s if f[2] else bw.u)(f[1], vals[f[0]])


def kv(fields, vals):
    return " ".join("%s=%s" % (f[0], fmt_value(f, vals[f[0]])) for f in fields)


# --------------------------------------------------------------------------
# Message model: dict with
#   num, igs(bool), ver, sub, sys, kind, head{}, sats[], layers[], len, tail
# --------------------------------------------------------------------------
def decode_payload(payload):
    """Decode one payload; None if the message is not SSR or not understood."""
    m = _decode_payload(payload, "std")
    if m is not None and m["tail"][0] >= 8 and m["sys"] == "BDS" \
            and m["kind"] in ("ORBIT", "COMBINED") and not m["igs"]:
        alt = _decode_payload(payload, "rtklib")
        if alt is not None and alt["tail"][0] < 8:
            return alt
    if m is not None and m["tail"][0] >= 8:
        return None   # whole bytes left over: layout not understood
    return m


def _decode_payload(payload, layout):
    try:
        return _decode_payload_raw(payload, layout)
    except ValueError:
        return None


def _decode_payload_raw(payload, layout):
    br = BitReader(payload)
    num = br.u(12)
    m = {"num": num, "igs": num == 4076, "sats": [], "layers": [], "layout": layout}
    if m["igs"]:
        m["ver"] = br.u(3)
        m["sub"] = br.u(8)
        t = igs_type(m["sub"])
    else:
        t = rtcm_type(num)
    if t is None:
        return None
    m["sys"], m["kind"] = t
    m["head"] = {}
    if m["kind"] == "VTEC":
        read_fields(br, VTEC_HEAD, m["head"])
        nlay = br.u(2) + 1
        for _ in range(nlay):
            lay = {}
            read_fields(br, VTEC_LAYER, lay)
            deg = br.u(4) + 1
            order = br.u(4) + 1
            lay["deg"], lay["ord"] = deg, order
            lay["C"] = [[None] * (order + 1) for _ in range(deg + 1)]
            lay["S"] = [[None] * (order + 1) for _ in range(deg + 1)]
            for o in range(order + 1):
                for d in range(o, deg + 1):
                    lay["C"][d][o] = br.s(16)
            for o in range(1, order + 1):
                for d in range(o, deg + 1):
                    lay["S"][d][o] = br.s(16)
            m["layers"].append(lay)
    else:
        igs, sys_, kind = m["igs"], m["sys"], m["kind"]
        read_fields(br, header_fields(igs, sys_, kind), m["head"])
        nsat = br.u(6)
        for _ in range(nsat):
            sat = {"id": br.u(satid_bits(igs, sys_)), "biases": []}
            if kind in ("CBIAS", "PBIAS"):
                nb = br.u(5)
                read_fields(br, sat_fields(igs, sys_, kind, layout), sat)
                one = CBIAS_ONE if kind == "CBIAS" else PBIAS_ONE
                for _ in range(nb):
                    b = {}
                    read_fields(br, one, b)
                    sat["biases"].append(b)
            else:
                read_fields(br, sat_fields(igs, sys_, kind, layout), sat)
            m["sats"].append(sat)
    used = br.pos
    m["len"] = len(payload)
    ntail, tail = br.rest()
    m["tail"] = (ntail, tail)
    m["_bits"] = used
    return m


def encode_payload(m):
    bw = BitWriter()
    bw.u(12, m["num"])
    if m["igs"]:
        bw.u(3, m["ver"])
        bw.u(8, m["sub"])
    if m["kind"] == "VTEC":
        write_fields(bw, VTEC_HEAD, m["head"])
        bw.u(2, len(m["layers"]) - 1)
        for lay in m["layers"]:
            write_fields(bw, VTEC_LAYER, lay)
            bw.u(4, lay["deg"] - 1)
            bw.u(4, lay["ord"] - 1)
            for o in range(lay["ord"] + 1):
                for d in range(o, lay["deg"] + 1):
                    bw.s(16, lay["C"][d][o])
            for o in range(1, lay["ord"] + 1):
                for d in range(o, lay["deg"] + 1):
                    bw.s(16, lay["S"][d][o])
    else:
        igs, sys_, kind = m["igs"], m["sys"], m["kind"]
        write_fields(bw, header_fields(igs, sys_, kind), m["head"])
        bw.u(6, len(m["sats"]))
        for sat in m["sats"]:
            bw.u(satid_bits(igs, sys_), sat["id"])
            if kind in ("CBIAS", "PBIAS"):
                bw.u(5, len(sat["biases"]))
                write_fields(bw, sat_fields(igs, sys_, kind, m.get("layout", "std")), sat)
                one = CBIAS_ONE if kind == "CBIAS" else PBIAS_ONE
                for b in sat["biases"]:
                    write_fields(bw, one, b)
            else:
                write_fields(bw, sat_fields(igs, sys_, kind, m.get("layout", "std")), sat)
    ntail, tail = m.get("tail") or (0, 0)
    if tail:
        # non-zero trailing bits fix the length: content + tail = whole bytes
        bw.u(ntail, tail)
        if bw.nbits % 8:
            raise ValueError("tail=%d bits does not end on a byte boundary" % ntail)
        return bw.tobytes()
    return bw.tobytes(m.get("len"))


def frame(payload):
    if len(payload) > 1023:
        raise ValueError("payload longer than 1023 bytes")
    head = bytes([0xD3, (len(payload) >> 8) & 0x03, len(payload) & 0xFF])
    body = head + payload
    return body + crc24q(body).to_bytes(3, "big")


# --------------------------------------------------------------------------
# Message <-> text
# --------------------------------------------------------------------------
def message_to_text(m):
    igs, sys_, kind = m["igs"], m["sys"], m["kind"]
    parts = ["MSG", str(m["num"])]
    if igs:
        parts.append("v=%d" % m["ver"])
    parts.append(sys_ if sys_ else "ALL")
    parts.append(kind)
    head = VTEC_HEAD if kind == "VTEC" else header_fields(igs, sys_, kind)
    parts.append(kv(head, m["head"]))
    ntail, tail = m["tail"]
    if m["layout"] != "std":
        parts.append("layout=%s" % m["layout"])
    if tail:
        parts.append("tail=%d:%x" % (ntail, tail))   # non-zero padding bits
    lines = [" ".join(parts)]
    if kind == "VTEC":
        for lay in m["layers"]:
            lines.append("  LAYER %s deg=%d ord=%d" % (kv(VTEC_LAYER, lay), lay["deg"], lay["ord"]))
            for cs in ("C", "S"):
                o0 = 0 if cs == "C" else 1
                for o in range(o0, lay["ord"] + 1):
                    for d in range(o, lay["deg"] + 1):
                        lines.append("    %s d=%d o=%d v=%s" % (cs, d, o, fmt_value(COEF, lay[cs][d][o])))
    else:
        letter = SYS_LETTER[sys_]
        sf = sat_fields(igs, sys_, kind, m["layout"])
        for sat in m["sats"]:
            s = "  SAT %s%02d" % (letter, sat["id"])
            if sf:
                s += " " + kv(sf, sat)
            lines.append(s)
            one = CBIAS_ONE if kind == "CBIAS" else PBIAS_ONE
            for b in sat["biases"]:
                lines.append("    BIAS " + kv(one, b))
    return lines


def parse_kv(tokens):
    d = {}
    for t in tokens:
        if "=" not in t:
            raise ValueError("expected key=value, got '%s'" % t)
        k, v = t.split("=", 1)
        d[k] = v
    return d


def take(fields, d, out):
    for f in fields:
        if f[0] not in d:
            raise ValueError("missing field '%s'" % f[0])
        out[f[0]] = parse_value(f, d.pop(f[0]))


def text_message(tokens):
    num = int(tokens[1])
    rest = tokens[2:]
    m = {"num": num, "igs": num == 4076, "sats": [], "layers": []}
    if m["igs"]:
        if not rest[0].startswith("v="):
            raise ValueError("IGS-SSR message needs v=<version>")
        m["ver"] = int(rest[0][2:])
        rest = rest[1:]
    sys_ = rest[0]
    m["sys"] = None if sys_ == "ALL" else sys_
    m["kind"] = rest[1]
    if m["igs"]:
        m["sub"] = igs_number(m["sys"], m["kind"])
    elif rtcm_number(m["sys"], m["kind"]) != num:
        raise ValueError("message %d is not %s %s" % (num, sys_, m["kind"]))
    d = parse_kv(rest[2:])
    head = VTEC_HEAD if m["kind"] == "VTEC" else header_fields(m["igs"], m["sys"], m["kind"])
    m["head"] = {}
    take(head, d, m["head"])
    m["layout"] = d.pop("layout", "std")
    if m["layout"] not in ("std", "rtklib"):
        raise ValueError("layout must be std or rtklib")
    m["len"] = int(d.pop("len")) if "len" in d else None
    if "tail" in d:
        n, v = d.pop("tail").split(":")
        m["tail"] = (int(n), int(v, 16))
    if d:
        raise ValueError("unknown field(s): %s" % ", ".join(d))
    return m


def text_to_bytes(lines):
    out = bytearray()
    m = None

    def flush():
        if m is not None:
            payload = encode_payload(m)
            out.extend(frame(payload))

    for lineno, raw in enumerate(lines, 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        tokens = line.split()
        tag = tokens[0]
        try:
            if tag == "MSG":
                flush()
                m = text_message(tokens)
            elif tag == "HEX":
                flush()
                m = None
                out.extend(bytes.fromhex("".join(tokens[1:])))
            elif tag == "SAT":
                if m is None or m["kind"] == "VTEC":
                    raise ValueError("SAT outside an orbit/clock/bias message")
                prn = tokens[1]
                if LETTER_SYS.get(prn[0]) != m["sys"]:
                    raise ValueError("satellite %s in a %s message" % (prn, m["sys"]))
                sat = {"id": int(prn[1:]), "biases": []}
                d = parse_kv(tokens[2:])
                take(sat_fields(m["igs"], m["sys"], m["kind"], m["layout"]), d, sat)
                if d:
                    raise ValueError("unknown field(s): %s" % ", ".join(d))
                m["sats"].append(sat)
            elif tag == "BIAS":
                if m is None or not m["sats"] or m["kind"] not in ("CBIAS", "PBIAS"):
                    raise ValueError("BIAS outside a satellite of a bias message")
                b = {}
                d = parse_kv(tokens[1:])
                take(CBIAS_ONE if m["kind"] == "CBIAS" else PBIAS_ONE, d, b)
                if d:
                    raise ValueError("unknown field(s): %s" % ", ".join(d))
                m["sats"][-1]["biases"].append(b)
            elif tag == "LAYER":
                if m is None or m["kind"] != "VTEC":
                    raise ValueError("LAYER outside a VTEC message")
                d = parse_kv(tokens[1:])
                lay = {}
                take(VTEC_LAYER, d, lay)
                lay["deg"], lay["ord"] = int(d.pop("deg")), int(d.pop("ord"))
                if d:
                    raise ValueError("unknown field(s): %s" % ", ".join(d))
                lay["C"] = [[None] * (lay["ord"] + 1) for _ in range(lay["deg"] + 1)]
                lay["S"] = [[None] * (lay["ord"] + 1) for _ in range(lay["deg"] + 1)]
                m["layers"].append(lay)
            elif tag in ("C", "S"):
                if m is None or not m["layers"]:
                    raise ValueError("coefficient outside a LAYER")
                d = parse_kv(tokens[1:])
                lay = m["layers"][-1]
                lay[tag][int(d["d"])][int(d["o"])] = parse_value(COEF, d["v"])
            else:
                raise ValueError("unknown line type '%s'" % tag)
        except (ValueError, KeyError, IndexError) as e:
            raise ValueError("line %d: %s" % (lineno, e)) from None
    flush()
    return bytes(out)


# --------------------------------------------------------------------------
# File scanning
# --------------------------------------------------------------------------
def frames(data):
    """Yield (kind, bytes): kind 'frame' for a CRC-valid RTCM3 frame, 'junk' otherwise."""
    i, n, junk_start = 0, len(data), 0
    while i < n:
        if data[i] == 0xD3 and i + 3 <= n and (data[i + 1] & 0xFC) == 0:
            length = ((data[i + 1] & 0x03) << 8) | data[i + 2]
            end = i + 3 + length + 3
            if end <= n and crc24q(data[i:end - 3]) == int.from_bytes(data[end - 3:end], "big"):
                if junk_start < i:
                    yield "junk", data[junk_start:i]
                yield "frame", data[i:end]
                i = junk_start = end
                continue
        i += 1
    if junk_start < n:
        yield "junk", data[junk_start:n]


def hex_lines(b, comment=None, width=32):
    lines = []
    for k in range(0, len(b), width):
        s = "HEX " + b[k:k + width].hex()
        if comment and k == 0:
            s += "  # " + comment
        lines.append(s)
    return lines


def bytes_to_text(data):
    lines = [FORMAT_LINE]
    for kind, b in frames(data):
        if kind == "junk":
            lines += hex_lines(b, "not an RTCM3 frame")
            continue
        payload = b[3:-3]
        num = (payload[0] << 4) | (payload[1] >> 4) if len(payload) >= 2 else -1
        m = None
        try:
            m = decode_payload(payload)
            # keep the text only if it rebuilds the frame exactly
            if m is not None and frame(encode_payload(m)) != b:
                m = None
        except (ValueError, IndexError):
            m = None
        if m is None:
            lines += hex_lines(b, "RTCM3 message %d" % num)
        else:
            lines += message_to_text(m)
    return "\n".join(lines) + "\n"



# --------------------------------------------------------------------------
# BNC ASCII correction file ("Directory, ASCII" format, read by PPP/corrFile)
#
# Follows RTCM3coDecoder::setEpochTime/sendResults and the writeEpoch
# functions of satObs.cpp in BNC 2.13.7:
#  - clock corrections are written only for satellites whose IOD is known
#    from an earlier orbit or combined message;
#  - a high-rate clock is added to the last clock correction of the satellite;
#  - code and phase biases are written with BNC's signal code table;
#    signals that BNC does not know are left out, as BNC does;
#  - URA messages are not written (BNC does not write them either).
# Unlike BNC's real-time writer, which writes an epoch as soon as a message
# with a later epoch arrives (so late messages, e.g. BDS epochs 14 s ahead,
# split epochs and break the time order), the file is written at the end,
# sorted by epoch, one block per epoch and type, the last epoch included.
# --------------------------------------------------------------------------
# signal identifier -> RINEX code, generated from BNC's codeTypeToRnxType()
RTCM_CODES = {
    "G": {0: "1C", 1: "1P", 2: "1W", 5: "2C", 6: "2D", 7: "2S", 8: "2L", 9: "2X", 10: "2P", 11: "2W", 14: "5I", 15: "5Q", 18: "1L", 19: "1X"},
    "R": {0: "1C", 1: "1P", 2: "2C", 3: "2P", 4: "4A", 5: "4B", 6: "4X", 7: "6A", 8: "6B", 9: "6X", 10: "3I", 11: "3Q", 12: "3X"},
    "E": {0: "1A", 1: "1B", 2: "1C", 3: "1X", 4: "1Z", 5: "5I", 6: "5Q", 7: "5X", 8: "7I", 9: "7Q", 10: "7X", 11: "8I", 12: "8Q", 13: "8X", 14: "6A", 15: "6B", 16: "6C", 17: "6X", 18: "6Z"},
    "J": {0: "1C", 1: "1S", 2: "1L", 3: "2S", 4: "2L", 5: "2X", 6: "5I", 7: "5Q", 8: "5X", 9: "6S", 10: "6L", 11: "6X", 12: "1X", 13: "1Z", 14: "5D", 15: "5P", 16: "5Z", 17: "6E", 18: "6Z"},
    "S": {0: "1C", 1: "5I", 2: "5Q", 3: "5X"},
    "C": {0: "2I", 1: "2Q", 2: "2X", 3: "6I", 4: "6Q", 5: "6X", 6: "7I", 7: "7Q", 8: "7X", 9: "1D", 10: "1P", 11: "1X", 12: "5D", 13: "5P", 14: "5X"},
}
IGS_CODES = {
    "G": {0: "1C", 1: "1P", 2: "1W", 3: "1S", 4: "1L", 5: "2C", 6: "2D", 7: "2S", 8: "2L", 10: "2P", 11: "2W", 14: "5I", 15: "5Q"},
    "R": {0: "1C", 1: "1P", 2: "2C", 3: "2P", 4: "4A", 5: "4B", 6: "6A", 7: "6B", 8: "3I", 9: "3Q"},
    "E": {0: "1A", 1: "1B", 2: "1C", 5: "5I", 6: "5Q", 8: "7I", 9: "7Q", 14: "6A", 15: "6B", 16: "6C"},
    "J": {0: "1C", 1: "1S", 2: "1L", 3: "2S", 4: "2L", 6: "5I", 7: "5Q", 9: "6S", 10: "6L", 17: "6E"},
    "S": {0: "1C", 1: "5I", 2: "5Q"},
    "C": {0: "2I", 1: "2Q", 3: "6I", 4: "6Q", 6: "7I", 7: "7Q", 9: "1D", 10: "1P", 12: "5D", 13: "5P", 15: "1A", 18: "6A"},
}

# GPS-UTC leap seconds: (first day in effect, seconds)
LEAPS = [((1981, 7, 1), 1), ((1982, 7, 1), 2), ((1983, 7, 1), 3), ((1985, 7, 1), 4),
         ((1988, 1, 1), 5), ((1990, 1, 1), 6), ((1991, 1, 1), 7), ((1992, 7, 1), 8),
         ((1993, 7, 1), 9), ((1994, 7, 1), 10), ((1996, 1, 1), 11), ((1997, 7, 1), 12),
         ((1999, 1, 1), 13), ((2006, 1, 1), 14), ((2009, 1, 1), 15), ((2012, 7, 1), 16),
         ((2015, 7, 1), 17), ((2017, 1, 1), 18)]
GPS_EPOCH = datetime.datetime(1980, 1, 6)
WEEK = 604800
DAY = 86400


def leap_seconds(t):
    d = (GPS_EPOCH + datetime.timedelta(seconds=t)).date()
    ls = 0
    for (y, m, dd), n in LEAPS:
        if d >= datetime.date(y, m, dd):
            ls = n
    return ls


def nearest(value, period, ref):
    """value + k*period closest to ref."""
    return value + round((ref - value) / period) * period


def parse_ref(text):
    for f in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return (datetime.datetime.strptime(text, f) - GPS_EPOCH).total_seconds()
        except ValueError:
            pass
    raise ValueError("--ref must look like YYYY-MM-DD [HH:MM:SS] (GPS time)")


def ref_from_name(path):
    """Approximate GPS time from a BNC file name: <mount>_S_<YYYYDDD><HHMM>_..."""
    m = re.search(r"_S_(\d{4})(\d{3})(\d{2})(\d{2})", os.path.basename(path))
    if not m:
        return None
    y, doy, hh, mm = (int(x) for x in m.groups())
    t = datetime.datetime(y, 1, 1) + datetime.timedelta(days=doy - 1, hours=hh, minutes=mm)
    return (t - GPS_EPOCH).total_seconds()


def staid_from_name(path):
    base = os.path.basename(path)
    if "_S_" in base:
        return base.split("_S_")[0]
    return base.split(".")[0]


def epoch_gps(m, ref):
    """GPS time (s since 1980-01-06) of a message, as BNC's setEpochTime does."""
    v = m["head"]["epoch"]
    sys_ = m["sys"]
    if sys_ == "GLO":
        if m["igs"]:   # IGS-SSR: seconds of week, UTC
            return nearest(v + leap_seconds(ref), WEEK, ref)
        # RTCM-SSR: GLONASS time of day (UTC + 3 h)
        return nearest(v - 3 * 3600 + leap_seconds(ref), DAY, ref)
    if sys_ == "BDS":
        return nearest((v + 14) % WEEK, WEEK, ref)
    return nearest(v, WEEK, ref)     # GPS, Galileo, QZSS, SBAS and VTEC


def bnc_time_str(t):
    """bncTime::datestr(' ') + ' ' + timestr(1, ' ')"""
    d = GPS_EPOCH + datetime.timedelta(seconds=round(t * 10) / 10)
    sec = d.second + d.microsecond / 1e6
    return "%04d %02d %02d %02d %02d %04.1f" % (d.year, d.month, d.day, d.hour, d.minute, sec)


def out_of_range(m, sat):
    """RTCM3coDecoder::corrIsOutOfRange (values in m, m/s, m/s^2)."""
    v = {k: 0.0 for k in ("c0", "c1", "c2", "dr", "da", "dc", "ddr", "dda", "ddc")}
    for f in ORBIT + CLOCK:
        if f[0] in sat:
            v[f[0]] = sat[f[0]] * f[3]
    c2max = 1.3421772 if m["igs"] else 1.34217726
    return (abs(v["c0"]) > 209.7151 or abs(v["c1"]) > 1.048575 or abs(v["c2"]) > c2max or
            abs(v["dr"]) > 209.7151 or abs(v["da"]) > 209.7148 or abs(v["dc"]) > 209.7148 or
            abs(v["ddr"]) > 1.048575 or abs(v["dda"]) > 1.048572 or abs(v["ddc"]) > 1.048572)


def bnc_iod(m, sat):
    if m["igs"] or m["sys"] != "BDS":
        return sat["iod"]
    # BDS: the 8-bit IOD (standard layout) or the 24-bit IOD CRC (RTKLIB layout)
    return sat["iodcrc"] if m["layout"] == "rtklib" else sat["iod"]


class BncAsciiWriter:
    def __init__(self, out, staid, ref, version="2.13"):
        self.out, self.staid, self.ref = out, staid, ref
        # BNC >= 2.13 writes orbit rates and clock terms 1, 2 in mm/s, mm/s^2;
        # BNC 2.12 in m/s, m/s^2 and leaves out satellites without biases
        self.rate = 1e3 if version == "2.13" else 1.0
        self.v212 = version == "2.12"
        self.orb, self.clk, self.cb, self.pb, self.tec = {}, {}, {}, {}, {}
        self.iods, self.last_clk = {}, {}
        self.skipped = 0

    def add(self, m):
        if m["kind"] == "URA":
            return
        if m["kind"] == "VTEC":
            if not m["layers"]:
                return
        elif not m["sats"]:
            return              # BNC: no epoch time, message ignored
        t = epoch_gps(m, self.ref)
        self.ref = t
        ui = m["head"]["ui"]
        kind, letter = m["kind"], SYS_LETTER.get(m["sys"], "")
        sc = lambda f, sat: sat[f[0]] * f[3]
        if kind in ("ORBIT", "CLOCK", "COMBINED", "HR"):
            for sat in m["sats"]:
                if out_of_range(m, sat):
                    self.skipped += 1
                    continue
                prn = "%s%02d" % (letter, sat["id"])
                if kind in ("ORBIT", "COMBINED"):
                    iod = bnc_iod(m, sat)
                    vals = [sat[f[0]] * f[3] for f in ORBIT]
                    self.orb.setdefault(t, []).append((prn, iod, ui, vals))
                    self.iods[prn] = iod
                if kind in ("CLOCK", "COMBINED"):
                    c = [sat[f[0]] * f[3] for f in CLOCK]
                    self.last_clk[prn] = c
                    if prn in self.iods:
                        self.clk.setdefault(t, []).append((prn, self.iods[prn], ui, c))
                if kind == "HR" and prn in self.last_clk:
                    c = list(self.last_clk[prn])
                    c[0] += sc(HRCLK[0], sat)
                    if prn in self.iods:
                        self.clk.setdefault(t, []).append((prn, self.iods[prn], ui, c))
        elif kind in ("CBIAS", "PBIAS"):
            table = (IGS_CODES if m["igs"] else RTCM_CODES)[letter]
            for sat in m["sats"]:
                prn = "%s%02d" % (letter, sat["id"])
                biases = []
                for b in sat["biases"]:
                    code = table.get(b["sig"])
                    if code is None:
                        continue
                    if kind == "CBIAS":
                        biases.append((code, b["b"] * CBIAS_ONE[1][3]))
                    else:
                        biases.append((code, b["b"] * PBIAS_ONE[4][3], b["int"], b["wl"], b["disc"]))
                if kind == "CBIAS":
                    self.cb.setdefault(t, []).append((prn, ui, biases))
                else:
                    yaw = sat["yaw"] * PBIAS_SAT[0][3]
                    rate = sat["yawrate"] * PBIAS_SAT[1][3]
                    self.pb.setdefault(t, []).append(
                        (prn, ui, m["head"]["disp"], m["head"]["mw"], yaw, rate, biases))
        elif kind == "VTEC":
            # BNC appends the layers of every VTEC message with the same epoch
            layers = self.tec[t][1] if t in self.tec else []
            self.tec[t] = (ui, layers + m["layers"])

    def flush(self):
        stores = ((self.orb, self.write_orb), (self.clk, self.write_clk),
                  (self.cb, self.write_cb), (self.pb, self.write_pb),
                  (self.tec, self.write_tec))
        for t in sorted(set().union(*(st for st, _ in stores))):
            for store, write in stores:
                if t in store:
                    write(t, store.pop(t))

    def write_orb(self, t, lst):
        w = self.out.write
        w("> ORBIT %s %d %d %s\n" % (bnc_time_str(t), lst[0][2], len(lst), self.staid))
        for prn, iod, ui, v in lst:
            w("%s %11d %10.4f %10.4f %10.4f    %10.4f %10.4f %10.4f\n"
              % (prn, iod, v[0], v[1], v[2], v[3] * self.rate, v[4] * self.rate, v[5] * self.rate))

    def write_clk(self, t, lst):
        w = self.out.write
        w("> CLOCK %s %d %d %s\n" % (bnc_time_str(t), lst[0][2], len(lst), self.staid))
        for prn, iod, ui, c in lst:
            w("%s %11d %10.4f %10.4f %10.4f\n" % (prn, iod, c[0], c[1] * self.rate, c[2] * self.rate))

    def write_cb(self, t, lst):
        w = self.out.write
        ui0 = lst[0][1]
        if self.v212:
            lst = [x for x in lst if x[2]]
            if not lst:
                return
        w("> CODE_BIAS %s %d %d %s\n" % (bnc_time_str(t), ui0, len(lst), self.staid))
        for prn, ui, biases in lst:
            w("%s   %2d" % (prn, len(biases)))
            for code, val in biases:
                w("   %s %10.4f" % (code, val))
            w("\n")

    def write_pb(self, t, lst):
        w = self.out.write
        w("> PHASE_BIAS %s %d %d %s\n" % (bnc_time_str(t), lst[0][1], len(lst), self.staid))
        w(" %d   %d\n" % (lst[0][2], lst[0][3]))
        for prn, ui, disp, mw, yaw, rate, biases in lst:
            w("%s %12.8f %12.8f   %2d" % (prn, yaw, rate, len(biases)))
            for code, val, fix, wl, jump in biases:
                w("   %s %10.4f %3d %3d %3d" % (code, val, fix, wl, jump))
            w("\n")

    def write_tec(self, t, item):
        ui, layers = item
        w = self.out.write
        w("> VTEC %s %d %d %s\n" % (bnc_time_str(t), ui, len(layers), self.staid))
        for i, lay in enumerate(layers, 1):
            deg, order = lay["deg"], lay["ord"]
            w("%2d %2d %2d %10.1f\n" % (i, deg, order, lay["h"] * VTEC_LAYER[0][3]))
            for cs in ("C", "S"):
                for d in range(deg + 1):
                    row = []
                    for o in range(order + 1):
                        raw = lay[cs][d][o] if o <= d else None
                        row.append("%10.4f " % ((raw or 0) * COEF[3]))
                    w("".join(row) + "\n")


def to_bnc_ascii(data, out, staid, ref, version="2.13"):
    wr = BncAsciiWriter(out, staid, ref, version)
    n = 0
    for kind, b in frames(data):
        if kind != "frame":
            continue
        m = decode_payload(b[3:-3])
        if m is None:
            continue
        wr.add(m)
        n += 1
    wr.flush()
    return n, wr.skipped

# --------------------------------------------------------------------------
def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, help_ in (("decode", "RTCM3 SSR -> text"), ("encode", "text -> RTCM3 SSR")):
        q = sub.add_parser(name, help=help_)
        q.add_argument("input")
        q.add_argument("-o", "--output", help="output file (default: stdout)")
    q = sub.add_parser("verify", help="decode and encode again, compare with the input")
    q.add_argument("input")
    q = sub.add_parser("bnc", help="RTCM3 SSR (or its text) -> BNC ASCII correction file")
    q.add_argument("input")
    q.add_argument("-o", "--output", help="output file (default: stdout)")
    q.add_argument("--ref", help="approximate GPS time of the data, YYYY-MM-DD [HH:MM:SS]; "
                   "needed unless the file name is a BNC one (<mount>_S_<YYYYDDDHHMM>_...)")
    q.add_argument("--staid", help="mountpoint name written into the file "
                   "(default: from the file name)")
    q.add_argument("--format", choices=("2.13", "2.12"), default="2.13",
                   help="BNC version that reads the file: 2.13 and later use mm/s for orbit "
                   "rates and clock terms, 2.12 uses m/s (default: 2.13)")
    a = p.parse_args(argv)

    if a.cmd == "bnc":
        with open(a.input, "rb") as f:
            data = f.read()
        if data.startswith(FORMAT_LINE.encode()):
            data = text_to_bytes(data.decode("ascii").splitlines())
        ref = parse_ref(a.ref) if a.ref else ref_from_name(a.input)
        if ref is None:
            p.error("give --ref YYYY-MM-DD: the SSR epochs carry no week or date")
        out = open(a.output, "w", encoding="ascii") if a.output else sys.stdout
        try:
            n, skipped = to_bnc_ascii(data, out, a.staid or staid_from_name(a.input), ref, a.format)
        finally:
            if a.output:
                out.close()
        msg = "%d SSR messages converted" % n
        if skipped:
            msg += ", %d satellite entries out of range (left out, as BNC does)" % skipped
        print(msg, file=sys.stderr)
        return 0

    if a.cmd == "decode":
        with open(a.input, "rb") as f:
            text = bytes_to_text(f.read())
        if a.output:
            with open(a.output, "w", encoding="ascii") as f:
                f.write(text)
        else:
            sys.stdout.write(text)
    elif a.cmd == "encode":
        with open(a.input, encoding="ascii") as f:
            data = text_to_bytes(f.read().splitlines())
        if a.output:
            with open(a.output, "wb") as f:
                f.write(data)
        else:
            sys.stdout.buffer.write(data)
    else:
        with open(a.input, "rb") as f:
            data = f.read()
        text = bytes_to_text(data)
        back = text_to_bytes(text.splitlines())
        nmsg = sum(1 for l in text.splitlines() if l.startswith("MSG "))
        nhex = sum(1 for l in text.splitlines() if l.startswith("HEX ") and "#" in l)
        if back == data:
            print("OK: %d bytes, %d SSR messages as text, %d blocks kept as HEX" % (len(data), nmsg, nhex))
            return 0
        print("MISMATCH: input %d bytes, rebuilt %d bytes" % (len(data), len(back)))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
