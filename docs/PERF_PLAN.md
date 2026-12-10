# TFT 幀率改善實作計劃

給接手實作的 AI 助理與 Alex 使用。目標是在**不改變畫面外觀**的前提下提高 TFT 的實際更新率（先做 `bars`，`mode_b` 排在最後），並提供可靠的實機量測工具，讓 Alex 能在現場逐一套用、比較每個方案。

> **螢幕已改為 ILI9341（2026-12-10）**：原本的 ST7789 模組是硬體瑕疵，換成 ILI9341 後正常顯示。組員的 PR #1 已經把主程式換成 ILI9341，但初始化用了 `tft.begin(4000000)`（4 MHz）；本分支 `alex/integrate-ili9341-perf` 的預設環境已修正為 20 MHz，並保留 4 MHz 的 PlatformIO 環境 `perf0_pr_4mhz` 當比較基準。

> 本計劃動到共用檔案（`firmware/src/main.cpp`、`protocol.h`、`pc/` 主程式、`platformio.ini`、`tools/`、`docs/`），依 [DEVELOPMENT.md](DEVELOPMENT.md) 需要開 PR，並請組員確認後再合併。

## 1. 結論

1. 最直接的瓶頸是 PR #1 的 SPI 時脈只有 4 MHz。模擬 bars 每幀約寫入 30,000 像素，4 MHz 下光是傳輸就要約 120 ms，也就是每秒約 8 幀，和 Alex 目測「幀率只有個位數」吻合；改回 20 MHz 約 25 ms（方案 1）。
2. 改回 20 MHz 後，瓶頸仍在韌體繪圖：`bars` 每一幀都會把有變化的柱子整根重畫。用合成音樂模擬時，每幀平均寫入約 30,000 像素，其中真正變色的只有約 6,000 像素；在 20 MHz 下，光是傳輸就要約 25 ms。
3. 柱子是一根一根、一段一段畫上去的，所以每一幀畫面會由左往右逐漸「刷」過去。音樂突然變大聲時，幾乎每根柱子都要重畫，這段刷新時間會拉長到肉眼看得出來。這是目測「幀率很低」的主要原因。
4. bars 的序列埠不是瓶頸。115200 baud 每秒能傳約 11,520 位元組，每秒 62.5 幀、每幀 54 位元組只占約 29%。組員新版 Mode B 的 payload 是 144 位元組（封包 150 位元組），每秒 62.5 幀約占 81%，已接近上限，量測時要特別看 Mode B 的 `rx` 欄位。這部分屬於組員的程式，列在最後的 Mode B 方案（方案 7），優先級最低。
5. Mode B 的瓶頸和 bars 不同：每幀只寫約 2,500 像素，但呼叫約 1,700 次寬 1 像素的 `fillRect`／`drawFastHLine`，時間主要花在每次呼叫的固定開銷，提高 SPI 時脈幫助很小（見方案 6）。
6. 電腦端送封包的頻率有可能低於設定的 62.5 幀（預覽和送封包綁在同一個 Tk 迴圈裡），但目前沒有實測數據。所以只把它列成「量測後才決定要不要做」的條件式方案。

### 影片逐格觀察（2026-12-10 上傳，30 fps、約 2.8 秒）

- 相鄰兩格的柱高幾乎每格都不同，所以 TFT 實際上並不是每秒只更新個位數次。
- 第 49 到 52 格（約 100 ms），可以看到新的高柱從最左邊一路往右出現；第 4、5、16、17 格也有單根柱子只畫了一半（柱頂顏色和柱身對不上）。這符合第 2、3 點：單幀繪圖時間長，而且看得到繪製過程。
- 影片是手持拍攝，而且只有 30 fps，無法精確量出更新率，所以要靠實機量測（方案 2 的除錯覆蓋層）確認。拍攝時燒的是哪一版韌體（4 MHz 或 20 MHz）沒有確認，`perf0_pr_4mhz` 和 `perf1_spi20` 的比較可以釐清。

## 本分支的整合內容

`alex/integrate-ili9341-perf` 以 PR #1 的 head 為基礎，保留組員的 commit，再合併 `main`：

- `firmware/src/main.cpp`：以 `main` 為基礎，驅動換成 `Adafruit_ILI9341`，初始化是 `tft.begin(PERF_SPI_HZ)` 再 `setRotation(TFT_ROTATION)`。`PERF_SPI_HZ` 預設 20 MHz，可由 PlatformIO 環境覆寫。開機流程是紅綠藍自檢 → 組員的「Music Visualizer／ILI9341 Ready」開機畫面 1.5 秒 → READY 待機畫面（最下面一行顯示 SPI 時脈，用來確認燒的是哪個環境）。開機預設模式為模式 0（`bars`，PR #1 原本設成 Mode B，依 Alex 指示改回）。不採用 PR 的 `SPI.begin(18,19,23,CS)`（Adafruit 函式庫會用 ESP32 預設的 VSPI 腳位，結果相同）。
- `platformio.ini`：新增 `perf0_pr_4mhz`、`perf1_spi20` 兩個環境（方案 1）；主環境改用 `adafruit/Adafruit ILI9341@^1.6.0`，並移除先前排查螢幕用的測試韌體與它的 PlatformIO 環境。`pc/preview.py` 的視窗標題也改成 ILI9341。
- 兩顆控制器的 SPI 寫入方式相同（0x2A／0x2B 設定範圍、0x2C 寫入 RGB565），Adafruit_ILI9341 也繼承自 `Adafruit_SPITFT`，`fillRect` 走同一段程式，所以後面的模擬數字和 parity 測試都適用。
- 待現場確認：開機紅、綠、藍自檢的顏色正確，柱狀圖方向（低頻在左、柱子由下往上）和電腦預覽一致。

## 2. 方案總覽（依測試順序）

| 編號 | 方案 | 對應原因 | 信心度與依據 | 外觀變化 |
| --- | --- | --- | --- | --- |
| 1 | 修正 PR #1 的 4 MHz SPI，改回 20 MHz | 4 MHz 下 bars 每幀傳輸約 120 ms（約每秒 8 幀） | 高。傳輸時間與時脈成反比，20 MHz 約 25 ms。以 PlatformIO 環境 `perf0_pr_4mhz`（4 MHz 基準）對 `perf1_spi20` 比較；預設環境 `nodemcu-32s` 也是 20 MHz | 無 |
| 2 | 除錯覆蓋層與延遲量測（`--debug`） | 前提：沒有實測就無法判斷 | 必做，是量測工具，所有環境都會帶，要最先實作 | 只在除錯時顯示 |
| 3 | bars 改成只重畫每根柱子變色的範圍（dirty span） | 重畫量是實際變化的約 5 倍 | 高。模擬顯示寫入量從約 30,000 降到約 8,800 像素（降到原本的 29%），畫面逐像素相同，可用 `tools/check.py` 驗證 | 無 |
| 4 | SPI 時脈從 20 MHz 提高到 40 MHz（不穩定時退到 26.7 MHz） | 傳輸時間與時脈成反比 | 高（傳輸速度一定會加倍）。ILI9341 規格書寫的寫入時脈上限只有 10 MHz，但 Adafruit_ILI9341 在 ESP32 上的預設值就是 40 MHz，實務上普遍可用；是否穩定要靠現場目視確認 | 無（不穩定時會出現雜點） |
| 5 | 條件式：把送封包移出 Tk 預覽迴圈 | 電腦端送封包頻率可能不足 | 只在方案 2 量到「ESP32 每秒收到的幀數明顯低於 60」時才做 | 無 |
| 6 | Mode B：整幀包成一次 SPI 交易（批次繪圖） | Mode B 每幀約 1,700 次呼叫，時間花在每次呼叫的固定開銷 | 中。省下的是每次呼叫的交易開始／結束與 CS 切換，`setAddrWindow` 仍然每次都要送；實際效果要用覆蓋層的 `drw` 量。**優先級最低**，見方案 6 | 無 |
| 7 | Mode B 條件式：序列埠頻寬 | Mode B 封包約占 115200 baud 的 81% | 只在 Mode B 的 `rx` 明顯低於電腦送出的幀數時才處理，做法由組員決定 | 視做法而定 |

模擬數字（`python tools/perf_sim.py`，使用合成音樂；換算假設 SPI 沒有空檔，只能當相對比較）：

| | 平均像素／幀 | 4 MHz 平均（p95） | 20 MHz 平均（p95） | 40 MHz 平均（p95） |
| --- | --- | --- | --- | --- |
| 現行 | 30,045 | 121.0 ms（141.7） | 24.9 ms（29.1） | 12.9 ms（15.0） |
| 方案 3 | 8,845 | 35.5 ms（54.7） | 7.2 ms（11.1） | 3.7 ms（5.6） |
| 理論下限（只畫變色像素） | 6,185 | 24.9 ms | 5.1 ms | 2.6 ms |

Mode B（同一段合成音樂、PR #1 的 `mode_b`）：每幀平均寫入 2,497 像素、呼叫 1,716 次（p95 1,855），真正變色只有 932 像素。每次呼叫的固定開銷沒有實測，假設 5～10 µs 時，20 MHz 每幀約 11～19 ms，40 MHz 約 10～18 ms，時脈加倍幾乎沒差。

### 評估後不採用的方案

| 方案 | 不採用原因 |
| --- | --- |
| 提高 baud rate | bars 只用了約 29%，提高也不會讓 bars 幀率變高。Mode B 約用 81%，是否需要調整由組員依 `rx` 量測結果決定 |
| 換成 TFT_eSPI／LovyanGFX 並使用 DMA | Adafruit_GFX 只在 ESP32-S2／S3 上啟用 DMA（`Adafruit_SPITFT.h`），我們用的是第一代 ESP32；它已經是每 32 像素一批、透過硬體 FIFO 連續送出，接近線路速度。換函式庫要改寫繪圖層與 parity 測試，工程量大，收益又不確定 |
| 殘影漸層改成固定在絕對高度 | 模擬結果和方案 3 幾乎一樣（8,801 對 8,845 像素），還會改變外觀 |
| bars 用 `startWrite()` 把整幀包成一次 SPI 交易 | bars 每幀只有幾十次呼叫，省下的時間不到 1 ms。Mode B 呼叫次數多，另列為方案 6 |
| Mode B 合併 1 像素寬的欄、或減少 `SEGMENTS` | 會改變外觀，屬於組員的設計決定 |
| 用 TE 腳位和面板掃描同步 | 模組沒有拉出 TE 腳位（未確認），而且需要改硬體 |

## 3. 測試流程設計

### 為什麼不用「每個方案一個 commit，再 git switch」

- 韌體和電腦端要用同一個版本，切 commit 很容易出現一邊沒更新的情況。
- 現場每次切換都要確認工作區乾淨、PlatformIO 有重新編譯，容易出錯。
- 每次都要重新確認燒進去的是哪一版，比較結果容易對錯版本。

### 建議做法：同一份程式碼，用 PlatformIO 環境切換

所有方案都以編譯旗標控制。`platformio.ini` 有下列環境，每一個都在前一個的基礎上多開一項，名稱前綴數字讓 PlatformIO 側欄照測試順序排列。Alex 在 VS Code 的 PlatformIO 側欄選環境、按 Upload，就能燒入對應的組合，**不需要切 branch，電腦端程式也不用動**（每個方案的畫面都和現行逐像素相同，電腦端完全共用）。除錯覆蓋層（方案 2）在所有環境都有。

| 環境 | `PERF_SPI_HZ` | `PERF_DIRTY_SPAN` | 用途 | 狀態 |
| --- | --- | --- | --- | --- |
| `perf0_pr_4mhz` | 4000000 | 0 | PR #1 原本的 4 MHz，作為基準 | 已加入 |
| `perf1_spi20` | 20000000 | 0 | 方案 1：修正為 20 MHz | 已加入 |
| `perf2_dirty` | 20000000 | 1 | 再加方案 3：dirty span | 尚未實作 |
| `perf3_spi40` | 40000000 | 1 | 再加方案 4：40 MHz | 尚未實作 |
| `perf3b_spi27` | 26666666 | 1 | 40 MHz 出現雜點時的退路 | 尚未實作 |
| `perf4_modeb_batch` | 測試選定的值 | 1 | 再加方案 6：Mode B 批次繪圖 | 尚未實作，最後才做 |
| `nodemcu-32s`（預設） | 20000000，測試後改成選定的值 | 測試後改成 1 | 正式版本 | 已有 |

`perf*` 環境繼承 `nodemcu-32s`，只多加 `build_flags`。尚未實作的環境等對應方案寫好時才加進 `platformio.ini`，不先放空的環境。開發仍照規則在分支上進行，每個方案各自一個 commit，方便審查；方案 5 若要做，也是另外一個 commit。

### 現場測試步驟

每一步都執行 `python -m pc --serial COMx --debug`，播放同一段音樂 30 秒，在 bars 模式下拍下螢幕上方的覆蓋層數字。燒錄前記得先關掉電腦端程式（COM 埠會被占用）。

1. 燒入 `perf0_pr_4mhz`，記錄基準。
2. 燒入 `perf1_spi20`，確認改回 20 MHz 的效果。
3. 燒入 `perf2_dirty`，確認 dirty span 的效果。
4. 燒入 `perf3_spi40`，目視檢查畫面有沒有雜點或錯位；有的話改燒 `perf3b_spi27` 再測一次。
5. 看覆蓋層的 `rx` 欄位：bars 明顯低於 60，代表電腦端送得不夠快，再實作方案 5。
6. 把結果記到 `docs/PROGRESS.md`，並把預設環境的 `PERF_SPI_HZ` 設成選定的值。
7. 以上都確認有效後，才開始 Mode B（方案 6、7）：先和組員確認，再燒入 `perf4_modeb_batch`，切到 Mode B 比較 `drw` 與 `rx`。

## 4. 方案 2：除錯覆蓋層與延遲量測

### 使用方式

- 電腦端：`python -m pc --serial COMx --debug`。不加 `--debug` 時行為和現在完全相同。
- 韌體：不需要另外燒錄。收到電腦送來的除錯開啟封包才顯示覆蓋層；超過 3 秒沒收到就自動關閉，並把覆蓋區塗回背景。

### 顯示內容（螢幕最上方 0～16 列，每秒更新一次）

bars 的柱頂最高到第 17 列（`BASELINE_Y − MAX_BAR_H` = 224 − 207），組員新版 `mode_b` 的波形在第 20～220 列，所以 0～16 列可以放兩行 6×8 的文字，不會蓋到圖形。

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

## 5. 方案 3：bars 只重畫變色的範圍（dirty span）

### 原因

`drawColumn` 只要柱高、殘影高度或顏色有一項改變，就會把整根柱子從殘影頂端到底部全部重畫。殘影的 12 段漸層是依殘影高度等分的，殘影高度一變，所有分段的邊界都會移動；主柱則每次都從底部整段重畫，即使只有柱頂動了幾個像素。

### 做法（輸出必須和現行逐像素相同）

1. 新增一個純整數函式 `columnColorAt(i, y, barH, trailH, color)`，依照現行 `drawColumn` 的規則，回傳第 `i` 根柱子在第 `y` 列的顏色：`y < trailTop` 是背景色；`trailTop ≤ y < barTop` 是第 `k` 段殘影色（`k` 用和現行相同的 `ys`／`ye` 公式找，`ye` 同樣截到 `barTop`）；`y ≥ barTop` 是主柱顏色。
2. `draw()` 對每根有變化的柱子，從圖表頂端（`BASELINE_Y − MAX_BAR_H`）往下找第一個新舊顏色不同的列 `y0`，再從底部往上找最後一個不同的列 `y1`。舊狀態用 `View` 裡已經記錄的 `prevBarH`、`prevTrailH`、`prevColor`。
3. 用現行的分段方式重畫，但每一段 `fillRect` 都截到 `[y0, y1]` 範圍內；背景段改成畫 `[y0, trailTop)` 與範圍的交集。這樣仍然只用 `fillRect`，符合繪圖規則，不需要新增繪圖指令。
4. `begin()` 之後 `View.reset()` 把舊狀態設成高度 0，用 `columnColorAt` 算出來整欄都是背景色，和 `begin()` 實際畫出的畫面一致。`prevColor = -1` 只出現在高度 0 的狀態，不會被拿來比較。
5. Python `pc/modes/bars/draw.py` 同步做相同修改，函式與變數名稱一一對應。
6. 韌體以 `#if PERF_DIRTY_SPAN` 保留舊的 `drawColumn` 路徑，供 `perf0_pr_4mhz`／`perf1_spi20` 比較。Python 只實作新路徑（兩條路徑輸出相同）。測試結束、選定版本後，在後續 PR 移除舊路徑與旗標。

每列的掃描最多 207 列 × 16 根，而且都是整數比較，ESP32 上只要幾十微秒，可以忽略。

### 驗收

- `python tools/check.py` 全部通過。有 g++ 時，parity 逐像素比對必須包含新的韌體路徑（預設 `PERF_DIRTY_SPAN=1`）。
- 另外寫一個檢查：用合成音樂跑新舊兩種 `draw`，每一幀的畫布都要完全相同（Python 端可以暫時保留舊函式作為測試基準，或改用 parity 的舊路徑輸出比對）。
- `python tools/perf_sim.py` 的「dirty span 寫入」應該接近實作後量到的寫入量（可在 `CountingCanvas` 統計新 `draw` 的實際寫入量）。

## 6. 方案 4：SPI 時脈

- `main.cpp` 已經用 `PERF_SPI_HZ` 巨集（預設 20 MHz），由 `platformio.ini` 的 `build_flags` 覆寫。ESP32 的 SPI 時脈是 80 MHz 整數分頻，所以只選 40、26.67、20 MHz 這幾個值（`perf0_pr_4mhz` 的 4 MHz 只用來重現 PR #1 的基準）。
- 覆蓋層的 `spi` 欄位顯示實際設定值。
- ILI9341 的規格書把寫入時脈週期下限定為 100 ns，也就是 10 MHz；目前用的 20 MHz 本來就已經超出規格。實務上多數模組在 40 MHz 都能正常運作，Adafruit_ILI9341 在 ESP32 上的預設時脈也是 40 MHz（`Adafruit_ILI9341.cpp` 的 `SPI_DEFAULT_FREQ`）。超出規格時常見的失敗現象是色塊、錯位或雜點，所以要用目視驗收。
- 驗收：`perf3_spi40` 連續播放 1 分鐘，畫面沒有雜點、錯位或殘留色塊。有問題就改用 `perf3b_spi27`（26.67 MHz）。

## 7. 方案 5（條件式）：電腦端送封包脫離 Tk 迴圈

**只在方案 2 量到 `rx` 明顯低於 60（例如低於 55）時才做。**

- 原因推測：`preview.py` 每個 tick 要把 960×720 的畫面編碼成 PPM 交給 Tk 解碼，而且 Windows 上 `root.after` 的計時精度約 15.6 ms，兩者都可能讓 tick 間隔超過 16 ms。這部分目前沒有實測，所以列為條件式方案。
- 做法：計算與送封包改到獨立執行緒，用 `time.perf_counter()` 固定 16 ms 節奏；Tk 只負責顯示最新一幀（可以降到 30 fps）。保留 `App.tick()` 的介面，讓 `tools/check.py` 繼續可以測。
- 驗收：`--debug` 的終端機輸出中，實際送出幀數穩定在 60 以上，覆蓋層 `rx` 跟著提高。

## 8. 方案 6、7：Mode B（優先級最低）

**只有在 Mode A（bars）完成前面所有方案並確認有效後才測。Mode B 是組員負責的程式，實作前要先和組員確認。**

### 依據

`python tools/perf_sim.py` 最後一段用同一段合成音樂模擬 PR #1 的 `mode_b`（建立 `ModeB` 與 `mode_b.draw`，用 `CountingCanvas` 計算每次 `fillRect` 的像素與呼叫次數，再和上一幀的畫布比對變色像素）。結果是每幀約 2,500 像素、1,700 次呼叫。音浪有 283 個寬 1 像素的區段，波形一直流動，幾乎每個區段每幀都會變；每個變動的區段要清掉 3 層舊音浪、補中心線、再畫 3 層新音浪，共 7 次呼叫。Adafruit 的 `fillRect` 每次都會開始與結束一次 SPI 交易（ESP32 上包含取得 SPI 互斥鎖與切換 CS），再送 `setAddrWindow`，所以時間主要花在呼叫次數，不在像素量。

### 方案 6：整幀包成一次 SPI 交易（環境 `perf4_modeb_batch`）

- 做法：在 `modes.h` 的 `Screen::onFrame` 前後呼叫 `tft.startWrite()`／`tft.endWrite()`，中間把 `tft` 包成一個轉接類別交給模式的 `draw`：`fillRect` 轉呼叫 Adafruit 的 `writeFillRect`，`drawFastHLine`／`drawFastVLine` 轉呼叫 `writeFastHLine`／`writeFastVLine`，`drawPixel` 轉呼叫 `writePixel`。這些 `write*` 方法不會再開始交易，是 Adafruit 設計給批次繪圖用的，所以不會有巢狀交易的問題。
- 因為模式的 `draw` 本來就是樣板（`template <class GFX>`），轉接類別只在韌體端，**不需要改 `mode_b` 的檔案，也不需要在 `pc/gfx.py` 或 `parity.cpp` 新增繪圖指令**，畫面逐像素不變。改到的是共用的 `modes.h`／`main.cpp`，bars 也會一起受惠（但 bars 呼叫次數少，效果不明顯）。以 `#if PERF_BATCH` 控制，方便和前一個環境比較。
- 預期：省下每次呼叫的交易開始／結束與 CS 切換；`setAddrWindow` 的命令位元組仍然每次都要送。實際能省多少要看覆蓋層的 `drw`。
- 驗收：`python tools/check.py` 通過；Mode B 下 `drw` 比前一個環境明顯下降，畫面沒有錯位。
- 之後如果還需要，可以請組員考慮只重畫變色的範圍（類似方案 3）：模擬顯示真正變色的像素每幀只有約 930 個，但這要改 `mode_b_draw.h` 與 `draw.py`，由組員決定。

### 方案 7（條件式）：序列埠頻寬

- Mode B 封包 150 位元組，每秒 62.5 幀約占 115200 baud 的 81%。
- 只有覆蓋層在 Mode B 下量到 `rx` 明顯低於電腦送出的幀數時才處理。做法由組員決定：減少 `POINT_COUNT`（會改變波形的細緻度）或提高 baud（會影響兩種模式與燒錄設定，屬共用修改）。

## 9. 交付順序與分支

1. 在 `alex/integrate-ili9341-perf` 上依序 commit：方案 2（除錯覆蓋層）→ 方案 3 與 `perf2_dirty` → 方案 4 與 `perf3_spi40`／`perf3b_spi27` → 文件更新。方案 1 與 `perf0`／`perf1` 已完成。每個 commit 都要通過 `python tools/check.py`。Mode B 的方案 6、7 等 bars 確認有效、並和組員討論後再做。
2. 開 PR 到 `main`，說明動到哪些共用檔案，並請組員確認。
3. 現場測試後，依結果決定是否做方案 5，以及預設的 SPI 時脈，再開後續 PR 移除比較用的舊路徑。
