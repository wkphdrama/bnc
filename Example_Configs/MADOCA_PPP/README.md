# MADOCA SSR 後處理 PPP 範例（MIZU，2025-04-01）

用 MADOCA 的 RTCM3 SSR 改正，以 BNC 的後處理 PPP 算 MIZU 站 2025-04-01 00:00–01:00 的動態解，
再與 MADOCALIB 對同一份資料算出的解、以及 IGS 週解 SINEX 座標比較。

## 執行

```bash
./run.sh /path/to/bnc
```

`run.sh` 會解開 `Input/*.gz`，執行 `bnc --nw --conf MIZU_PPP_MADOCA.bnc`，再執行 `compare.py`。
在沒有圖形介面的機器上，它會設定 `QT_QPA_PLATFORM=offscreen`。一次約需 7 分鐘。

## 檔案

| 檔案 | 內容 |
|---|---|
| `MIZU_PPP_MADOCA.bnc` | BNC 設定檔，路徑都相對於本目錄 |
| `Input/MIZU00JPN_R_20250910000_01D_30S_MO.obs.gz` | MIZU RINEX 3 觀測檔，30 秒，全天 |
| `Input/BRDM00DLR_S_20250910000_01D_MN.rnx.gz` | 多系統廣播星曆 |
| `Input/MADOCA_2025091A.204_SSR.rtcm3.gz` | MADOCA SSR（RTCM3），00:00–01:00。由 L6E `2025091A.204.l6` 轉出，取自 MADOCALIB 範例資料 |
| `Input/SSRA00MDC0_S_20250910000_01H_MC.ssr.gz` | 上一個檔用 `ssr_text.py bnc` 轉成的 BNC ASCII 改正檔 |
| `Input/igs20.atx.gz` | IGS20 天線檔 |
| `Input/MIZU.CRD` | MIZU 參考座標，取自 IGS 週解 SINEX（GPS 週 2360） |
| `Input/madocalib_MIZU_20250401-0000.pp.pos` | MADOCALIB 2.0 對同一份資料的 PPP 解（L1+L2 無電離層組合，動態） |
| `Output/MIZU00JPN_20250910000_01D_01S.ppp.gz` | BNC 的詳細 PPP 記錄 |
| `Output/bnc.log` | BNC 的逐 epoch 座標 |
| `Output/compare.txt` | `compare.py` 的比較結果 |
| `compare.py` | 把各解換算成相對 SINEX 座標的 N/E/U 誤差並統計，可一次比較多個解 |
| `MIZU_PPP_MADOCA_P3L3.bnc` | 同上，但改用無電離層組合 `P3&L3` |
| `Output/*_P3L3.*`、`Output/compare_versions.txt` | BNC 2.13.7 與 2.12.18 的 `P3&L3` 結果和比較 |
| `bnc212/` | 在 Qt 5 下編譯 BNC 2.12.18 的腳本和 patch，以及只保留指定訊號的 `select_signals.py` |
| `Output/bnc_2.12.18_P3L3_*.log`、`Output/compare_212_causes.txt` | 2.12.18 的對照實驗：選對訊號、修正 APC 公式 |

重新產生改正檔：

```bash
python3 ../../scripts/ssr_text/ssr_text.py bnc Input/MADOCA_2025091A.204_SSR.rtcm3 \
    --ref 2025-04-01 --staid SSRA00MDC0 -o Input/SSRA00MDC0_S_20250910000_01H_MC.ssr
```

改正檔名以 `SSRA` 開頭，BNC 會把軌道改正當作天線相位中心（APC）改正。MADOCA 的定義也是如此。

## 設定

- GPS、GLONASS、Galileo 非組合觀測（`Pi&Li`），訊號為 `G:12&CW R:12&CP E:1&C E:5&Q`。
- 仰角遮罩 10°，模式為動態（座標雜訊 100 m）。
- 沒有做模糊度固定。

## 結果

相對 SINEX 座標的 RMS，共同 epoch 117 筆：

| | N | E | U |
|---|---|---|---|
| BNC，全時段 | 0.212 | 0.127 | 0.420 m |
| MADOCALIB，全時段 | 0.154 | 0.217 | 0.453 m |
| BNC，後 30 分鐘 | 0.066 | 0.101 | 0.348 m |
| MADOCALIB，後 30 分鐘 | 0.079 | 0.132 | 0.401 m |

水平誤差持續小於 10 cm 的起點：BNC 是 00:54:00，MADOCALIB 是 00:53:30。

**高程偏差**：兩者都偏高約 0.25–0.45 m。觀測檔標頭沒有天線型號和天線高度，所以兩套軟體都沒做接收機天線改正，這很可能就是原因。

## 與 BNC 2.12.18 比較

另外用 BNC 2.12.18 跑了同一份資料。原始碼來自 [easynavtech/bnc-2.12.18-source](https://github.com/easynavtech/bnc-2.12.18-source)，是 BKG 原始碼 ZIP 的鏡像，Rev. 9505。

2.12.18 的原始碼包沒有 `PPP/` 目錄，所以編出來的是舊版 PPP 引擎 `PPP_SSR_I`。這個引擎：
- 只支援無電離層組合 `P3&L3`。
- 會用碼偏差。
- 不用相位偏差和 VTEC。

所以 2.13.7 也用 `P3&L3` 跑了一次（`MIZU_PPP_MADOCA_P3L3.bnc`），兩個版本用同樣的設定比較。

```bash
python3 compare.py "BNC 2.13.7 Pi&Li=Output/bnc.log" "BNC 2.13.7 P3&L3=Output/bnc_2.13.7_P3L3.log" \
    "BNC 2.12.18 P3&L3=Output/bnc_2.12.18_P3L3.log" "MADOCALIB=Input/madocalib_MIZU_20250401-0000.pp.pos"
```

相對 SINEX 座標的 RMS，共同 epoch 117 筆（`Output/compare_versions.txt`）：

| | 全時段 N | E | U | 後 30 分鐘 N | E | U | 水平 <10 cm 起點 |
|---|---|---|---|---|---|---|---|
| BNC 2.13.7 `Pi&Li` | 0.212 | 0.127 | 0.420 | 0.066 | 0.101 | 0.348 | 00:54:00 |
| BNC 2.13.7 `P3&L3` | 0.213 | 0.129 | 0.431 | 0.066 | 0.102 | 0.347 | 00:54:00 |
| BNC 2.12.18 `P3&L3` | 1.190 | 0.622 | 0.768 | 0.023 | 0.202 | 0.497 | 00:57:30 |
| MADOCALIB 2.0 L1+L2 IF | 0.154 | 0.217 | 0.453 | 0.079 | 0.132 | 0.401 | 00:53:30 |

- **2.13.7 的兩種組合**：非組合和無電離層組合的結果幾乎一樣。
- **2.12.18 起始誤差大**：第一個解北向偏了 5.6 m，2.13.7 只偏 1.2 m。2.12.18 的全時段誤差最大，收斂也最慢。
- **2.12.18 後半段**：最後 30 分鐘北向最小，但東向和高程比 2.13.7 大。
- **`ANTEX: antenna ... not found`**：2.12.18 的記錄裡大量出現這行訊息，但天線名稱是空白的。這是找不到接收機天線（觀測檔沒寫型號），不是衛星天線，2.13.7 也一樣沒有接收機天線改正。

### 2.12.18 為什麼起步差：兩個原因

我做了兩個對照實驗。結果在 `Output/compare_212_causes.txt`：

| | 全時段 N | E | U | 後 30 分鐘 N | E | U | 水平 <10 cm 起點 |
|---|---|---|---|---|---|---|---|
| BNC 2.13.7 `P3&L3` | 0.213 | 0.129 | 0.431 | 0.066 | 0.102 | 0.347 | 00:54:00 |
| 2.12.18 原始 | 1.190 | 0.622 | 0.768 | 0.023 | 0.202 | 0.497 | 00:57:30 |
| 2.12.18 改 APC 公式 | 0.822 | 0.652 | 0.646 | 0.017 | 0.133 | 0.402 | 00:47:30 |
| 2.12.18 選對訊號 | 0.617 | 0.138 | 0.615 | 0.061 | 0.013 | 0.493 | 00:32:30 |
| 2.12.18 選對訊號 + 改 APC | 0.304 | 0.212 | 0.513 | 0.059 | 0.073 | 0.384 | 00:42:00 |

1. **訊號選擇（主因）**：2.12 不讀 `staTable` 的訊號設定。每個頻段的碼觀測，都用觀測檔裡排在最後的那個。碼偏差則要訊號代碼完全相同才套用（`PPP_SSR_I/pppClient.cpp`，原始碼有一行 `FIXME: use C/Q bias for X observations`）。

   | 系統 | 2.12 用的碼 | MADOCA 提供的碼偏差 | 結果 |
   |---|---|---|---|
   | GPS | C1L、C2L | 1C、2W、2X、5Q | 兩頻都沒有偏差 |
   | GLONASS | C1P、C2C | 1C、2C | 只有 2C 有偏差 |
   | Galileo | C1C、C5Q | 1X、5X、6B、7X | C/Q 對不上 X，沒有偏差 |

   碼偏差缺漏時，每顆衛星的無電離層碼觀測可能帶有公尺級的偏差，開頭幾乎只靠碼定位，所以起始誤差很大。

   `bnc212/select_signals.py` 會從觀測檔裡只留下 2.13.7 用的訊號（G：C1C、C2W；R：C1C、C2C；E：C1C、C5Q）。用這份觀測檔跑，北向 RMS 從 1.19 降到 0.62 m，收斂起點從 00:57:30 提前到 00:32:30。

2. **APC 公式**：改正檔名以 `SSRA` 開頭時，2.12 在 `PPP_SSR_I/pppFilter.cpp` 寫的是 `lkB·PCO(f1) + lkB·PCO(f2)`。照 2.13 的做法，扣掉參考頻率的 PCO 後應為 `lkB·(PCO(f2) − PCO(f1))`，也就是第一項的正負號相反。

   只改這個正負號，後 30 分鐘的高程從 0.497 降到 0.402 m，東向從 0.202 降到 0.133 m。兩個問題都修正後，全時段北向 RMS 是 0.30 m，和 2.13.7 的 0.21 m 已經接近。

   這個修正只用在實驗上，`bnc212/bnc-2.12.18-qt5.patch` 沒有包含它。

**2.13.7 本身很穩定**：後 30 分鐘的標準差是 N 2.1、E 2.2、U 5.0 cm，在四組解中最小。全程也沒有任何異常值剔除或模糊度重設。它後半段剩下的誤差，是緩慢漂移的偏差，不是跳動。2.12.18 則有 17 次異常值剔除，其中 15 次是 G02 的碼觀測，這顆衛星正好缺碼偏差。

**改正檔格式**：2.12 的改正檔，軌道速率和時鐘一、二次項是 m/s、m/s²。2.13 以後改成 mm/s、mm/s²。
- `ssr_text.py bnc` 可以用 `--format 2.12` 輸出 2.12 的單位。
- MADOCA 這份資料的速率項全是 0，所以兩種格式的檔案內容相同，本例直接共用同一個改正檔。

**在 Qt5 下編譯 2.12.18**：用 `bnc212/build_bnc212.sh WORKDIR BNC213_TREE`。

```bash
./bnc212/build_bnc212.sh /tmp/b212 /path/to/BNC_2.13_source
```

它會 clone 上述鏡像，然後做三件事：
- 用 BNC 2.13 原始碼裡的 `qwt` 和 `qwtpolar` 取代 2.12.18 內附的 qwt 6.0，因為後者在 Qt 5 下編不過。
- 套用 `bnc212/bnc-2.12.18-qt5.patch`。這是 Qt 4 到 Qt 5 的語法替換，例如：
  - `toAscii` 改成 `toLatin1`
  - `setResizeMode` 改成 `setSectionResizeMode`
  - `QUrl::encodedPath` 改成 `path(QUrl::FullyEncoded)`
  - 少數 qwt 6.1 的介面差異

  PPP 的計算邏輯沒有更動。
- 在 `src.pri` 加上 `QT += widgets printsupport concurrent`，並自動引入 `QtWidgets`。

用這個腳本重新編譯再跑一次 PPP，結果和上表那次逐行相同。

## 注意

- **`PPP/mapSpeedSlider` 一定要設**：設定檔沒有這個鍵時，BNC 後處理會停在第一個 epoch 不動，也不報錯。原因是 `pppRun.cpp` 用 `2.0 / _speed` 計算每個 epoch 的等待時間，預設值 0 會讓等待時間變成無限大。本設定檔設為 100，也就是不等待。
- **改正只涵蓋第一小時**：觀測檔是全天的，但改正只到 01:00，之後的 epoch 不會有解。
- **G05 和 G22 沒用到**：這兩顆衛星改正的 IOD 一直找不到對應的廣播星曆，所以它們的改正沒有被使用。
- **只用了三個系統**：本範例沒用 BDS 和 QZSS。
- **編譯版本**：本範例使用的 BNC 2.13.7 不是從這個 repo 單獨編譯出來的。這個 repo 缺了一些原始檔（例如 `bnctime.h`、`gnss.h`、`bncrawfile.*`、`qwt/`），我從 BNC 2.13.6 的原始碼補齊後才編譯。
