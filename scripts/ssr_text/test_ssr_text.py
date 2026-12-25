#!/usr/bin/env python3
"""Round-trip tests for ssr_text.py.  Run: python3 test_ssr_text.py [FILE.rtcm3 ...]"""

import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ssr_text as st  # noqa: E402

SAMPLE = """\
# BNC SSR text v1
MSG 1060 GPS COMBINED epoch=345600 ui=2 mmi=0 refd=1 iod=3 prov=258 sol=1
  SAT G05 iod=45 dr=0.1234 da=-0.0400 dc=0.0012 ddr=0.000123 dda=-0.000008 ddc=0.000004 c0=-1.2345 c1=0.000010 c2=0.00000002
  SAT G31 iod=7 dr=-0.0001 da=0.0004 dc=0.0000 ddr=0.000000 dda=0.000000 ddc=0.000000 c0=0.0000 c1=0.000000 c2=0.00000000
MSG 1066 GLO COMBINED epoch=86399 ui=1 mmi=1 refd=0 iod=1 prov=1 sol=0
  SAT R24 iod=90 dr=1.0000 da=2.0000 dc=-3.0000 ddr=0.001000 dda=0.000400 ddc=-0.000400 c0=0.5000 c1=0.000001 c2=0.00000000
MSG 1062 GPS HR epoch=345605 ui=0 mmi=0 iod=3 prov=258 sol=1
  SAT G05 hr=0.0123
MSG 1252 SBS ORBIT epoch=345600 ui=2 mmi=0 refd=0 iod=3 prov=258 sol=1
  SAT S07 toe=300 iod=12345678 dr=0.1000 da=0.2000 dc=0.3000 ddr=0.000000 dda=0.000000 ddc=0.000000
MSG 1258 BDS ORBIT epoch=345600 ui=2 mmi=0 refd=0 iod=3 prov=258 sol=1
  SAT C19 toe=1000 iod=200 dr=0.1000 da=0.2000 dc=0.3000 ddr=0.000000 dda=0.000000 ddc=0.000000
MSG 1258 BDS ORBIT epoch=345600 ui=2 mmi=0 refd=0 iod=3 prov=258 sol=1 layout=rtklib
  SAT C20 iod=1000 iodcrc=16000000 dr=0.1000 da=0.2000 dc=0.3000 ddr=0.000000 dda=0.000000 ddc=0.000000
MSG 1246 QZS ORBIT epoch=345600 ui=2 mmi=0 refd=0 iod=3 prov=258 sol=1
  SAT J02 iod=17 dr=0.1000 da=0.2000 dc=0.3000 ddr=0.000000 dda=0.000000 ddc=0.000000
MSG 1243 GAL COMBINED epoch=345600 ui=2 mmi=0 refd=0 iod=3 prov=258 sol=1
  SAT E11 iod=1000 dr=0.1000 da=0.2000 dc=0.3000 ddr=0.000000 dda=0.000000 ddc=0.000000 c0=0.1000 c1=0.000000 c2=0.00000000
MSG 1242 GAL CBIAS epoch=345600 ui=2 mmi=0 iod=3 prov=258 sol=1
  SAT E11
    BIAS sig=2 b=-1.23
    BIAS sig=7 b=40.95
MSG 1267 GAL PBIAS epoch=345600 ui=2 mmi=0 iod=3 prov=258 sol=1 disp=1 mw=1
  SAT E11 yaw=359.296875 yawrate=-0.02197265625
    BIAS sig=2 int=1 wl=2 disc=15 b=-0.1234
MSG 1244 GAL URA epoch=345600 ui=2 mmi=0 iod=3 prov=258 sol=1
  SAT E11 ura=63
MSG 1264 ALL VTEC epoch=345600 ui=5 mmi=0 iod=3 prov=258 sol=1 q=1.50
  LAYER h=450000 deg=2 ord=1
    C d=0 o=0 v=10.000
    C d=1 o=0 v=-0.005
    C d=2 o=0 v=0.500
    C d=1 o=1 v=1.000
    C d=2 o=1 v=-2.000
    S d=1 o=1 v=0.250
    S d=2 o=1 v=163.835
MSG 4076 v=1 GPS COMBINED epoch=345600 ui=2 mmi=0 iod=3 prov=258 sol=1 refd=0
  SAT G05 iod=45 dr=0.1234 da=-0.0400 dc=0.0012 ddr=0.000123 dda=-0.000008 ddc=0.000004 c0=-1.2345 c1=0.000010 c2=0.00000002
MSG 4076 v=1 GLO ORBIT epoch=345600 ui=2 mmi=0 iod=3 prov=258 sol=1 refd=0
  SAT R24 iod=45 dr=0.1234 da=-0.0400 dc=0.0012 ddr=0.000123 dda=-0.000008 ddc=0.000004
MSG 4076 v=1 BDS PBIAS epoch=345600 ui=2 mmi=0 iod=3 prov=258 sol=1 disp=0 mw=1
  SAT C30 yaw=0.703125 yawrate=0.00000000000
    BIAS sig=1 int=0 wl=1 disc=3 b=0.0001
MSG 4076 v=1 QZS CBIAS epoch=345600 ui=2 mmi=0 iod=3 prov=258 sol=1
  SAT J01
    BIAS sig=0 b=0.01
MSG 4076 v=1 SBS URA epoch=345600 ui=2 mmi=0 iod=3 prov=258 sol=1
  SAT S07 ura=10
MSG 4076 v=1 GAL HR epoch=345600 ui=2 mmi=0 iod=3 prov=258 sol=1
  SAT E03 hr=-0.0010
MSG 4076 v=1 GPS CLOCK epoch=345600 ui=2 mmi=0 iod=3 prov=258 sol=1
MSG 4076 v=1 ALL VTEC epoch=345600 ui=5 mmi=0 iod=3 prov=258 sol=1 q=0.05
  LAYER h=350000 deg=1 ord=1
    C d=0 o=0 v=1.000
    C d=1 o=0 v=2.000
    C d=1 o=1 v=3.000
    S d=1 o=1 v=4.000
MSG 1058 GPS CLOCK epoch=345600 ui=2 mmi=0 iod=3 prov=258 sol=1 len=40
  SAT G01 c0=0.0001 c1=0.000000 c2=0.00000000
HEX d300133ed7d30200970000000000000000000000000000ab4d2b  # RTCM3 message 1005
HEX 0102030405
"""


class RoundTrip(unittest.TestCase):

    def test_text_binary_text(self):
        data = st.text_to_bytes(SAMPLE.splitlines())
        text = st.bytes_to_text(data)
        self.assertEqual(st.text_to_bytes(text.splitlines()), data)
        # every MSG comes back as text except the one padded with len=40:
        # whole zero bytes after the content are kept as HEX
        self.assertEqual(text.count("\nMSG "), SAMPLE.count("\nMSG ") - 1)
        self.assertIn("HEX d30028", text)
        self.assertIn("layout=rtklib", text)

    def test_values(self):
        data = st.text_to_bytes(SAMPLE.splitlines())
        text = st.bytes_to_text(data)
        for needle in ("c2=0.00000002", "yaw=359.296875", "yawrate=-0.02197265625",
                       "iod=12345678", "S d=2 o=1 v=163.835", "b=40.95", "SAT J02"):
            self.assertIn(needle, text)

    def test_random_bytes(self):
        rng = random.Random(1)
        good = st.text_to_bytes(SAMPLE.splitlines())
        for _ in range(200):
            data = bytearray(good)
            for _ in range(rng.randint(1, 5)):   # damage some bytes
                data[rng.randrange(len(data))] = rng.randrange(256)
            data = bytes(data)
            self.assertEqual(st.text_to_bytes(st.bytes_to_text(data).splitlines()), data)

    def test_tail_bits(self):
        payload = bytearray(st.encode_payload(st.text_message(
            "MSG 1058 GPS CLOCK epoch=1 ui=0 mmi=0 iod=0 prov=0 sol=0".split())))
        payload[-1] |= 0x01                       # non-zero padding bit
        frame = st.frame(bytes(payload))
        text = st.bytes_to_text(frame)
        self.assertIn("tail=", text)
        self.assertEqual(st.text_to_bytes(text.splitlines()), frame)

    def test_errors(self):
        for bad in ("MSG 1058 GPS ORBIT epoch=1 ui=0 mmi=0 iod=0 prov=0 sol=0",
                    "MSG 1058 GPS CLOCK epoch=1 ui=0 mmi=0 iod=0 prov=0",
                    "MSG 1058 GPS CLOCK epoch=2000000 ui=0 mmi=0 iod=0 prov=0 sol=0",
                    "SAT G01 c0=0"):
            with self.assertRaises(ValueError):
                st.text_to_bytes([bad])


class Files(unittest.TestCase):
    files = []

    def test_files(self):
        for path in self.files:
            with open(path, "rb") as f:
                data = f.read()
            self.assertEqual(st.text_to_bytes(st.bytes_to_text(data).splitlines()), data, path)


if __name__ == "__main__":
    Files.files = [a for a in sys.argv[1:] if not a.startswith("-")]
    sys.argv = [sys.argv[0]] + [a for a in sys.argv[1:] if a.startswith("-")]
    unittest.main()
