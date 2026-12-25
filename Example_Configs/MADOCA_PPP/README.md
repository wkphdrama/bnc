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
| `compare.py` | 把兩套解換算成相對 SINEX 座標的 N/E/U 誤差並統計 |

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

## 注意

- **`PPP/mapSpeedSlider` 一定要設**：設定檔沒有這個鍵時，BNC 後處理會停在第一個 epoch 不動，也不報錯。原因是 `pppRun.cpp` 用 `2.0 / _speed` 計算每個 epoch 的等待時間，預設值 0 會讓等待時間變成無限大。本設定檔設為 100，也就是不等待。
- **改正只涵蓋第一小時**：觀測檔是全天的，但改正只到 01:00，之後的 epoch 不會有解。
- **G05 和 G22 沒用到**：這兩顆衛星改正的 IOD 一直找不到對應的廣播星曆，所以它們的改正沒有被使用。
- **只用了三個系統**：本範例沒用 BDS 和 QZSS。
- **編譯版本**：本範例使用的 BNC 2.13.7 不是從這個 repo 單獨編譯出來的。這個 repo 缺了一些原始檔（例如 `bnctime.h`、`gnss.h`、`bncrawfile.*`、`qwt/`），我從 BNC 2.13.6 的原始碼補齊後才編譯。
