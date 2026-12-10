# TFT 幀率改善實作計劃

給接手實作的 AI 助理與 Alex 使用。目標是在**不改變畫面外觀**的前提下提高 `bars` 模式在 TFT 上的實際更新率，並提供可靠的實機量測工具，讓 Alex 能在現場逐一套用、比較每個方案。

> **螢幕已改為 ILI9341（2026-12-10）**：原本的 ST7789 模組是硬體瑕疵，換成 ILI9341 後正常顯示。repo 的主程式（`main.cpp`）目前仍是 ST7789 驅動，所以實作時要先完成下面的「前置步驟：主程式改用 ILI9341」。

> 本計劃動到共用檔案（`firmware/src/main.cpp`、`protocol.h`、`pc/` 主程式、`platformio.ini`、`tools/`、`docs/`），依 [DEVELOPMENT.md](DEVELOPMENT.md) 需要開 PR，並請組員確認後再合併。

## 1. 結論

1. 主要瓶頸在韌體繪圖：`bars` 每一幀都會把有變化的柱子整根重畫。用合成音樂模擬時，每幀平均寫入約 30,000 像素，其中真正變色的只有約 6,000 像素；在 20 MHz 下，光是傳輸就要約 25 ms。
2. 柱子是一根一根、一段一段畫上去的，所以每一幀畫面會由左往右逐漸「刷」過去。音樂突然變大聲時，幾乎每根柱子都要重畫，這段刷新時間會拉長到肉眼看得出來。這是目測「幀率很低」的主要原因。
3. 序列埠不是瓶頸。115200 baud 每秒能傳約 11,520 位元組，每秒 62.5 幀、每幀 54 位元組只占約 29%。
4. 電腦端送封包的頻率有可能低於設定的 62.5 幀（預覽和送封包綁在同一個 Tk 迴圈裡），但目前沒有實測數據。所以只把它列成「量測後才決定要不要做」的條件式方案。

### 影片逐格觀察（2026-12-10 上傳，30 fps、約 2.8 秒）

- 相鄰兩格的柱高幾乎每格都不同，所以 TFT 實際上並不是每秒只更新個位數次。
- 第 49 到 52 格（約 100 ms），可以看到新的高柱從最左邊一路往右出現；第 4、5、16、17 格也有單根柱子只畫了一半（柱頂顏色和柱身對不上）。這符合第 1、2 點：單幀繪圖時間長，而且看得到繪製過程。
- 影片是手持拍攝，而且只有 30 fps，無法精確量出更新率，所以第一步要先做實機量測（方案 0）。

## 前置步驟：主程式改用 ILI9341

兩顆控制器的 SPI 寫入方式相同：設定繪圖範圍用 0x2A／0x2B，寫入像素用 0x2C，每個像素都是 RGB565 的 16 位元。Adafruit_ILI9341 和 Adafruit_ST7789 也都繼承自 `Adafruit_SPITFT`，`fillRect` 走同一段程式。所以後面的模擬數字、方案 1 的做法和 parity 測試都不受影響，只需要改初始化的部分：

- `firmware/src/main.cpp`：`#include <Adafruit_ILI9341.h>`，宣告 `Adafruit_ILI9341 tft(PIN_TFT_CS, PIN_TFT_DC, PIN_TFT_RST);` 和 `Screen<Adafruit_ILI9341>`。初始化改成 `tft.begin(PERF_SPI_HZ);`（ILI9341 在 `begin()` 直接帶入時脈，不需要 `init()` 加 `setSPISpeed()`），再接 `setRotation(TFT_ROTATION)`。`ST77XX_RED` 等顏色常數改成 `ILI9341_RED` 等。
- `platformio.ini` 的 `[env:nodemcu-32s]`：`lib_deps` 把 `Adafruit ST7735 and ST7789 Library` 換成 `adafruit/Adafruit ILI9341@^1.6.0`。
- `pc/preview.py` 的視窗標題把「ST7789」改成「ILI9341」。
- 方向與色序：Adafruit_ILI9341 的 `setRotation(1)` 是橫向 320×240，並且已經設定 BGR 色序，一般不需要反相。燒錄後用開機的紅、綠、藍自檢確認顏色正確，再確認柱狀圖的方向（低頻在左、柱子由下往上）和電腦預覽一致。
- 驗收：`pio run` 編譯成功、`python tools/check.py` 通過，實機自檢顏色正確。

## 2. 方案總覽（依信心度由高到低）

| 順序 | 方案 | 對應原因 | 信心度與依據 | 外觀變化 |
| --- | --- | --- | --- | --- |
| 0 | 除錯覆蓋層與延遲量測（`--debug`） | 前提：沒有實測就無法判斷 | 必做，是後續所有比較的依據 | 只在除錯時顯示 |
| 1 | bars 改成只重畫每根柱子變色的範圍（dirty span） | 重畫量是實際變化的約 5 倍 | 高。模擬顯示寫入量從約 30,000 降到約 8,800 像素（降到原本的 29%），畫面逐像素相同，可用 `tools/check.py` 驗證 | 無 |
| 2 | SPI 時脈從 20 MHz 提高到 40 MHz（不穩定時退到 26.7 MHz） | 傳輸時間與時脈成反比 | 高（傳輸速度一定會加倍）。ILI9341 規格書寫的寫入時脈上限只有 10 MHz，但 Adafruit_ILI9341 在 ESP32 上的預設值就是 40 MHz，實務上普遍可用；是否穩定要靠現場目視確認 | 無（不穩定時會出現雜點） |
| 3 | 條件式：把送封包移出 Tk 預覽迴圈 | 電腦端送封包頻率可能不足 | 只在方案 0 量到「ESP32 每秒收到的幀數明顯低於 60」時才做 | 無 |

模擬數字（`python tools/perf_sim.py`，使用合成音樂；換算假設 SPI 沒有空檔，只能當相對比較）：

| | 平均像素／幀 | 20 MHz 平均（p95） | 40 MHz 平均（p95） |
| --- | --- | --- | --- |
| 現行 | 30,045 | 24.9 ms（29.1） | 12.9 ms（15.0） |
| 方案 1 | 8,845 | 7.2 ms（11.1） | 3.7 ms（5.6） |
| 理論下限（只畫變色像素） | 6,185 | 5.1 ms | 2.6 ms |

### 評估後不採用的方案

| 方案 | 不採用原因 |
| --- | --- |
| 提高 baud rate | 頻寬只用了約 29%，提高也不會讓幀率變高 |
| 換成 TFT_eSPI／LovyanGFX 並使用 DMA | Adafruit_GFX 只在 ESP32-S2／S3 上啟用 DMA（`Adafruit_SPITFT.h`），我們用的是第一代 ESP32；它已經是每 32 像素一批、透過硬體 FIFO 連續送出，接近線路速度。換函式庫要改寫繪圖層與 parity 測試，工程量大，收益又不確定 |
| 殘影漸層改成固定在絕對高度 | 模擬結果和方案 1 幾乎一樣（8,801 對 8,845 像素），還會改變外觀 |
| 用 `startWrite()` 把整幀包成一次 SPI 交易 | `fillRect` 內部也會呼叫 `startWrite`，巢狀取得 ESP32 SPI 互斥鎖有死結風險；省下的時間不到 1 ms |
| 用 TE 腳位和面板掃描同步 | 模組沒有拉出 TE 腳位（未確認），而且需要改硬體 |

## 3. 測試流程設計

### 為什麼不用「每個方案一個 commit，再 git switch」

- 韌體和電腦端要用同一個版本，切 commit 很容易出現一邊沒更新的情況。
- 現場每次切換都要確認工作區乾淨、PlatformIO 有重新編譯，容易出錯。
- 沒辦法自由組合方案（例如「只開方案 2」）。

### 建議做法：同一份程式碼，用 PlatformIO 環境切換

所有方案都以編譯旗標控制，預設全部開啟。`platformio.ini` 新增下列環境，Alex 在 VS Code 的 PlatformIO 側欄選環境、按 Upload，就能燒入對應的組合，**不需要切 branch，電腦端程式也不用動**（每個方案的畫面都和現行逐像素相同，電腦端完全共用）：

| 環境 | `PERF_DIRTY_SPAN` | `PERF_SPI_HZ` | 用途 |
| --- | --- | --- | --- |
| `perf_base` | 0 | 20000000 | 現行行為，作為基準 |
| `perf_dirty` | 1 | 20000000 | 只開方案 1 |
| `perf_spi40` | 0 | 40000000 | 只開方案 2 |
| `perf_all` | 1 | 40000000 | 兩者都開 |
| `perf_all_spi27` | 1 | 26666666 | 40 MHz 出現雜點時的退路 |
| `nodemcu-32s`（預設） | 1 | 由測試結果決定 | 正式版本 |

`perf_*` 環境繼承 `nodemcu-32s`，只多加 `build_flags`。開發仍照規則在分支上進行，每個方案各自一個 commit，方便審查；方案 3 若要做，也是另外一個 commit。

### 現場測試步驟（明天）

1. 燒入 `perf_base`，執行 `python -m pc --serial COMx --debug`，播放同一段音樂 30 秒，拍下螢幕上方的覆蓋層數字。
2. 依序燒入 `perf_dirty`、`perf_spi40`、`perf_all`，重複步驟 1。燒錄前記得先關掉電腦端程式（COM 埠會被占用）。
3. 用 `perf_all` 目視檢查畫面有沒有雜點或錯位；有的話改用 `perf_all_spi27`。
4. 看覆蓋層的 `rx` 欄位：如果明顯低於 60，代表電腦端送得不夠快，再實作方案 3。
5. 把結果記到 `docs/PROGRESS.md`，並把預設環境的 `PERF_SPI_HZ` 設成選定的值。

## 4. 方案 0：除錯覆蓋層與延遲量測

### 使用方式

- 電腦端：`python -m pc --serial COMx --debug`。不加 `--debug` 時行為和現在完全相同。
- 韌體：不需要另外燒錄。收到電腦送來的除錯開啟封包才顯示覆蓋層；超過 3 秒沒收到就自動關閉，並把覆蓋區塗回背景。

### 顯示內容（螢幕最上方 0～16 列，每秒更新一次）

bars 的柱頂最高到第 17 列（`BASELINE_Y − MAX_BAR_H` = 224 − 207），`mode_b` 的圖形從第 100 列開始，所以 0～16 列可以放兩行 6×8 的文字，不會蓋到圖形。

```
rx 61 draw 58 skip 3 crc 0 spi 40M
drw 4.1/9.8ms gap 31ms lat 12/19ms
```

| 欄位 | 定義（全部實測，不是估算） |
| --- | --- |
| `rx` | 過去 1 秒內 CRC 正確的幀數 |
| `draw` | 過去 1 秒內實際呼叫 `screen.onFrame` 並畫完的次數 |
| `skip` | 收到但被同一輪較新的幀取代、沒有畫出的幀數 |
| `crc` | 過去 1 秒的 CRC 錯誤數（`FrameReader` 加計數器） |
| `spi` | 目前編譯設定的 SPI 時脈，確認燒對環境 |
| `drw` | `screen.onFrame` 前後用 `micros()` 量的繪圖時間，平均／最大。Adafruit 的寫入是阻塞式的，量到的就是實際傳輸時間 |
| `gap` | 兩次繪圖完成之間的最大間隔，反映最卡的一下 |
| `lat` | 電腦端量測的往返延遲，平均／最大，見下節 |

覆蓋層本身的繪圖時間不計入 `drw`。文字用 `setTextColor(前景, 背景)` 直接覆寫，不需要先清除。

### 延遲量測（往返，實測）

1. 除錯模式下，ESP32 每畫完一幀，就回傳確認封包 `A5 5D | seq | crc8(seq)`。
2. 電腦端在 `link.send()` 時記下每個 seq 的 `time.perf_counter()`，收到確認時計算差值。
3. 這個數字是「電腦呼叫 write → 序列傳輸 → ESP32 解析並畫完 → 確認封包傳回電腦」的實測往返時間，是「封包送出到畫面寫入完成」的上限（多算了回程約 1 ms 加上 USB 輪詢延遲）。面板本身的掃描延遲（最多約 16.7 ms）不包含在內。
4. 電腦端每秒送一次除錯封包 `A5 5C | flags | lat_avg_ms | lat_max_ms | crc8`（延遲以 ms 為單位，超過 255 時以 255 表示），ESP32 收到後顯示在 `lat` 欄位。`flags` 的 bit0 = 開啟覆蓋層。
5. 電腦端也在終端機每秒印一行：實際送出幀數、`write` 失敗次數、收到確認數、延遲平均／最大。

### 要改的檔案

- `pc/protocol.py`、`firmware/src/protocol.h`：新增 `SYNC_DEBUG = 0x5C`、`SYNC_ACK = 0x5D` 與編解碼；`FrameReader` 要能分辨幀與除錯封包，並加 CRC 錯誤計數。常數透過 `pc/config.py` 或 `pc/protocol.py`，再由 `python -m pc.gen_headers` 產生到 `generated/common_spec.h`。
- `pc/link.py`：記錄送出時間、解析確認封包（目前的 `ReportReader` 只認 `5B`，要一起處理 `5D`）。
- `pc/main.py`：`--debug` 參數，每秒送除錯封包並印統計。
- `firmware/src/main.cpp`：統計、覆蓋層與確認封包。覆蓋層只在韌體上有，`Screen`／模式繪圖不變，所以 parity 測試不受影響。
- `tools/check.py`：加上新封包的編解碼與重新同步測試，雜訊位元組中夾帶 `5C`／`5D` 封包時，一般幀的解析不能受影響。
- `docs/PROTOCOL.md`、`README.md`：補上 `--debug` 與新封包格式。

## 5. 方案 1：bars 只重畫變色的範圍（dirty span）

### 原因

`drawColumn` 只要柱高、殘影高度或顏色有一項改變，就會把整根柱子從殘影頂端到底部全部重畫。殘影的 12 段漸層是依殘影高度等分的，殘影高度一變，所有分段的邊界都會移動；主柱則每次都從底部整段重畫，即使只有柱頂動了幾個像素。

### 做法（輸出必須和現行逐像素相同）

1. 新增一個純整數函式 `columnColorAt(i, y, barH, trailH, color)`，依照現行 `drawColumn` 的規則，回傳第 `i` 根柱子在第 `y` 列的顏色：`y < trailTop` 是背景色；`trailTop ≤ y < barTop` 是第 `k` 段殘影色（`k` 用和現行相同的 `ys`／`ye` 公式找，`ye` 同樣截到 `barTop`）；`y ≥ barTop` 是主柱顏色。
2. `draw()` 對每根有變化的柱子，從圖表頂端（`BASELINE_Y − MAX_BAR_H`）往下找第一個新舊顏色不同的列 `y0`，再從底部往上找最後一個不同的列 `y1`。舊狀態用 `View` 裡已經記錄的 `prevBarH`、`prevTrailH`、`prevColor`。
3. 用現行的分段方式重畫，但每一段 `fillRect` 都截到 `[y0, y1]` 範圍內；背景段改成畫 `[y0, trailTop)` 與範圍的交集。這樣仍然只用 `fillRect`，符合繪圖規則，不需要新增繪圖指令。
4. `begin()` 之後 `View.reset()` 把舊狀態設成高度 0，用 `columnColorAt` 算出來整欄都是背景色，和 `begin()` 實際畫出的畫面一致。`prevColor = -1` 只出現在高度 0 的狀態，不會被拿來比較。
5. Python `pc/modes/bars/draw.py` 同步做相同修改，函式與變數名稱一一對應。
6. 韌體以 `#if PERF_DIRTY_SPAN` 保留舊的 `drawColumn` 路徑，供 `perf_base`／`perf_spi40` 比較。Python 只實作新路徑（兩條路徑輸出相同）。測試結束、選定版本後，在後續 PR 移除舊路徑與旗標。

每列的掃描最多 207 列 × 16 根，而且都是整數比較，ESP32 上只要幾十微秒，可以忽略。

### 驗收

- `python tools/check.py` 全部通過。有 g++ 時，parity 逐像素比對必須包含新的韌體路徑（預設 `PERF_DIRTY_SPAN=1`）。
- 另外寫一個檢查：用合成音樂跑新舊兩種 `draw`，每一幀的畫布都要完全相同（Python 端可以暫時保留舊函式作為測試基準，或改用 parity 的舊路徑輸出比對）。
- `python tools/perf_sim.py` 的「dirty span 寫入」應該接近實作後量到的寫入量（可在 `CountingCanvas` 統計新 `draw` 的實際寫入量）。

## 6. 方案 2：SPI 時脈

- `main.cpp` 的 `TFT_SPI_HZ` 改成 `PERF_SPI_HZ` 巨集，預設值由 `platformio.ini` 的 `build_flags` 提供。ESP32 的 SPI 時脈是 80 MHz 整數分頻，所以只選 40、26.67、20 MHz 這幾個值。
- 覆蓋層的 `spi` 欄位顯示實際設定值。
- ILI9341 的規格書把寫入時脈週期下限定為 100 ns，也就是 10 MHz；目前用的 20 MHz 本來就已經超出規格。實務上多數模組在 40 MHz 都能正常運作，Adafruit_ILI9341 在 ESP32 上的預設時脈也是 40 MHz（`Adafruit_ILI9341.cpp` 的 `SPI_DEFAULT_FREQ`）。超出規格時常見的失敗現象是色塊、錯位或雜點，所以要用目視驗收。
- 驗收：`perf_all` 連續播放 1 分鐘，畫面沒有雜點、錯位或殘留色塊。有問題就改用 26.67 MHz。

## 7. 方案 3（條件式）：電腦端送封包脫離 Tk 迴圈

**只在方案 0 量到 `rx` 明顯低於 60（例如低於 55）時才做。**

- 原因推測：`preview.py` 每個 tick 要把 960×720 的畫面編碼成 PPM 交給 Tk 解碼，而且 Windows 上 `root.after` 的計時精度約 15.6 ms，兩者都可能讓 tick 間隔超過 16 ms。這部分目前沒有實測，所以列為條件式方案。
- 做法：計算與送封包改到獨立執行緒，用 `time.perf_counter()` 固定 16 ms 節奏；Tk 只負責顯示最新一幀（可以降到 30 fps）。保留 `App.tick()` 的介面，讓 `tools/check.py` 繼續可以測。
- 驗收：`--debug` 的終端機輸出中，實際送出幀數穩定在 60 以上，覆蓋層 `rx` 跟著提高。

## 8. 交付順序與分支

1. 在分支上依序 commit：前置步驟（主程式改用 ILI9341）→ 方案 0 → 方案 1 → 方案 2（含 `platformio.ini` 環境）→ 文件更新。每個 commit 都要通過 `python tools/check.py`。
2. 開 PR 到 `main`，說明動到哪些共用檔案，並請組員確認。
3. 現場測試後，依結果決定是否做方案 3，以及預設的 SPI 時脈，再開後續 PR 移除比較用的舊路徑。
