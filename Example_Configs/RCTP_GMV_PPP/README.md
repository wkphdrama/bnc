# RCTP 站使用 SSRA00GMV0 SSR 的後處理 PPP

用 `testdata/` 的 2026 年 DOY 364 資料，以 BNC 2.13.7 做動態浮點 PPP。

## 執行

```bash
cd Example_Configs/RCTP_GMV_PPP
python3 prepare.py                     # 合併 00-03 時、30 秒取樣；可用 --start --end --interval
# 自備 IGS20 天線檔，放在 Input/igs20.atx
QT_QPA_PLATFORM=offscreen /path/to/bnc --nw --conf RCTP_PPP_GMV.bnc
```

`Input/`（`RCTP.CRD` 除外）和 `Output/` 的內容是產生的，不納入版本控制。
天線檔也可以從 `feat/raw-ssr-output` 分支取得：

```bash
git show origin/feat/raw-ssr-output:Example_Configs/MADOCA_PPP/Input/igs20.atx.gz | gunzip > Input/igs20.atx
```

這一版缺 E06、E23、E28、E29 的天線資料，建議改用較新的版本。

## 設定重點

- 無電離層組合 `P3&L3`，GPS、GLONASS、Galileo、BDS，仰角遮罩 10°，座標雜訊 100 m（動態）。
- 改正檔名要以 `SSRA` 開頭，BNC 才會當成天線相位中心（APC）改正。
- `PPP/mapSpeedSlider` 要設 100。設 0 或沒設，BNC 會卡在第一個 epoch。
- SSR 沒有相位偏差，不能做模糊度固定；也沒有 VTEC。
- SSR 沒有 GLONASS 2C 的碼偏差，可把 `lcGLONASS` 設為 `no` 比較。

## 測試結果

相對 `RCTP.CRD` 的差值。該座標取自觀測檔標頭，是概略值，**不能當作絕對精度**。

| 時間 | N (cm) | E (cm) | U (cm) |
|---|---|---|---|
| 00:04（第一個解） | +29.3 | -41.2 | +52.5 |
| 00:14 | -0.9 | +7.1 | +11.6 |
| 00:34 | -2.8 | +15.0 | +7.4 |
| 01:04 | -2.3 | +6.8 | +2.4 |
| 01:54 | -2.5 | +6.7 | -2.3 |

- 這次執行有 100 秒時限，只處理到 02:00:30，沒有跑完 3 小時。
- 當時用絕對路徑的設定檔執行；本目錄的設定檔只改了路徑，還沒有用它重跑過 BNC。
- 本 repo 的原始碼不完整（缺 `bnctime.h`、`bncrawfile.*`、`bnc.qrc`、`qwt/` 等），測試用的程式以
  BNC 2.12.18 的檔案和 Qwt 6.3 補齊後編譯，不是官方版本。
