# ssr_text：RTCM3 SSR ⇄ 純文字

`ssr_text.py` 把 RTCM3 SSR 二進位檔轉成可閱讀、可編輯的純文字，也能把文字轉回 RTCM3。
同一份檔案轉成文字再轉回來，會得到逐位元相同的檔案。只需要 Python 3.7 以上，不需要其他套件。

BNC 的 **Broadcast Corrections → Directory, raw**（設定鍵 `corrRawPath`）會把收到的 SSR 訊框原封不動存成
`<mountpoint>_S_<YYYYDDDHHMM>_<period>_SSR.rtcm3`，這個程式可以直接讀這種檔案。
其他工具產生的 RTCM3 檔也可以讀，例如 MADOCALIB 的 `cssr2ssr` 輸出、RTKLIB 的 `str2str` 錄檔。

## 用法

```bash
python3 ssr_text.py decode IN.rtcm3 -o OUT.txt     # RTCM3 -> 文字
python3 ssr_text.py encode IN.txt   -o OUT.rtcm3   # 文字 -> RTCM3
python3 ssr_text.py verify IN.rtcm3                # 轉成文字再轉回，與原檔比對
python3 test_ssr_text.py [FILE.rtcm3 ...]          # 測試；可附上實際檔案一起測
```

不加 `-o` 時輸出到 stdout。

## 支援的訊息

與 BNC 解碼的範圍相同：

| 類別 | 訊息 |
|------|------|
| RTCM-SSR 軌道、時鐘、合併、URA、高頻時鐘、碼偏差 | 1057–1068（GPS、GLONASS）、1240–1263（Galileo、QZSS、SBAS、BDS） |
| RTCM-SSR VTEC | 1264 |
| RTCM-SSR 相位偏差 | 1265–1270 |
| IGS-SSR | 4076 的所有子類型（21–127、201） |

以下內容一律以 `HEX` 行保存，保證能還原：
- 其他 RTCM3 訊息
- CRC 錯誤的訊框
- 訊框之間的雜訊位元組
- 版面無法辨識的訊息

## 文字格式

```
# BNC SSR text v1
MSG 1060 GPS COMBINED epoch=345600 ui=2 mmi=0 refd=1 iod=3 prov=258 sol=1
  SAT G05 iod=45 dr=0.1234 da=-0.0400 dc=0.0012 ddr=0.000123 dda=-0.000008 ddc=0.000004 c0=-1.2345 c1=0.000010 c2=0.00000002
MSG 1242 GAL CBIAS epoch=345600 ui=2 mmi=0 iod=3 prov=258 sol=1
  SAT E11
    BIAS sig=2 b=-1.23
MSG 1267 GAL PBIAS epoch=345600 ui=2 mmi=0 iod=3 prov=258 sol=1 disp=1 mw=1
  SAT E11 yaw=359.296875 yawrate=-0.02197265625
    BIAS sig=2 int=1 wl=2 disc=15 b=-0.1234
MSG 1264 ALL VTEC epoch=345600 ui=5 mmi=0 iod=3 prov=258 sol=1 q=1.50
  LAYER h=450000 deg=2 ord=1
    C d=0 o=0 v=10.000
    S d=1 o=1 v=0.250
MSG 4076 v=1 GPS CLOCK epoch=345600 ui=2 mmi=0 iod=3 prov=258 sol=1
  SAT G05 c0=0.0001 c1=0.000000 c2=0.00000000
HEX d300133ed7d3...  # RTCM3 message 1005
```

格式規則：
- 每行第一個字是行類型：`MSG`、`SAT`、`BIAS`、`LAYER`、`C`、`S`、`HEX`。縮排只是為了好讀，不影響解析。
- `#` 之後是註解。
- 衛星數、偏差數、層數都由行數決定，不必另外寫。
- `MSG` 行的格式：
  - RTCM-SSR：`MSG <訊息號> <系統> <類型>`。
  - IGS-SSR：`MSG 4076 v=<版本> <系統> <類型>`。
  - 系統為 `GPS GLO GAL QZS SBS BDS`，VTEC 用 `ALL`。
  - 類型為 `ORBIT CLOCK COMBINED HR URA CBIAS PBIAS VTEC`。
- 衛星以「系統字母 + 訊息中的原始衛星 ID」表示，與 BNC 的慣例相同。
  - QZSS 在 RTCM-SSR 是 4 bits 的 ID，所以 `J01` 代表 ID 1。
  - SBAS 同樣使用原始 ID。

| 欄位 | 單位 | 量化間隔 |
|------|------|----------|
| `epoch` | s（GPS 週內秒；GLONASS 為日內秒） | 1 |
| `dr` / `da` / `dc` | m | 0.0001 / 0.0004 / 0.0004 |
| `ddr` / `dda` / `ddc` | m/s | 0.000001 / 0.000004 / 0.000004 |
| `c0` / `c1` / `c2` | m、m/s、m/s² | 0.0001 / 0.000001 / 0.00000002 |
| `hr` | m | 0.0001 |
| `ura` | URA 索引（0–63，原始值） | 1 |
| `b`（碼偏差） | m | 0.01 |
| `b`（相位偏差） | m | 0.0001 |
| `yaw` / `yawrate` | 度、度/s | 0.703125 / 0.02197265625 |
| `h` | m | 10000 |
| `q`、VTEC 係數 `v` | TECU | 0.05 / 0.005 |

編輯數值時，寫入的值會四捨五入到最近的量化間隔；超出欄位範圍會報錯並指出行號。

### 特殊欄位

- `layout=rtklib`：只會出現在 BDS 軌道（1258）和合併（1261）訊息。
  - RTKLIB 與 MADOCALIB 的編碼器把 BDS 的 IOD 寫成 10 + 24 bits（`iod`、`iodcrc`）。
  - RTCM 標準和 BNC 用的是 toe 10 bits + IOD 8 bits（`toe`、`iod`）。
  - 程式會自動辨識兩種寫法。
  - BNC 用標準寫法解這種訊息，會得到錯誤的 BDS 軌道改正。
- `tail=<bits>:<hex>`：訊息結尾的填充位元不是 0 時，記下原值，讓還原結果逐位元相同。
- `len=<bytes>`：只用在手寫文字檔，在訊息後補 0 到指定長度。解碼時不會產生這個欄位。
