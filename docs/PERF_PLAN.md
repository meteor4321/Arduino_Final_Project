# TFT 幀率改善實作計劃

給接手實作的 AI 助理與 Alex 使用。目標是在**不改變畫面外觀**的前提下提高 TFT 的實際更新率（先做 `bars`，`mode_b` 排在最後），並提供可靠的實機量測工具，讓 Alex 能在現場逐一套用、比較每個方案。

> **螢幕已改為 ILI9341（2026-12-10）**：原本的 ST7789 模組是硬體瑕疵，換成 ILI9341 後正常顯示。組員的 PR #1 已經把主程式換成 ILI9341，但初始化用了 `tft.begin(4000000)`（4 MHz）；本分支 `alex/integrate-ili9341-perf` 的預設環境已修正為 20 MHz，並保留 4 MHz 的 PlatformIO 環境 `perf0_pr_4mhz` 當比較基準。

> 本計劃動到共用檔案（`firmware/src/main.cpp`、`pc/` 主程式、`platformio.ini`、`tools/`、`docs/`），依 [DEVELOPMENT.md](DEVELOPMENT.md) 需要開 PR，並請組員確認後再合併。

## 1. 結論

1. 最直接的瓶頸是 PR #1 的 SPI 時脈只有 4 MHz。模擬 bars 每幀約寫入 30,000 像素，4 MHz 下光是傳輸就要約 120 ms，也就是每秒約 8 幀，和 Alex 目測「幀率只有個位數」吻合；改回 20 MHz 約 25 ms（方案 1）。
2. 改回 20 MHz 後，瓶頸仍在韌體繪圖：`bars` 每一幀都會把有變化的柱子整根重畫。用合成音樂模擬時，每幀平均寫入約 30,000 像素，其中真正變色的只有約 6,000 像素；在 20 MHz 下，光是傳輸就要約 25 ms。
3. 柱子是一根一根、一段一段畫上去的，所以每一幀畫面會由左往右逐漸「刷」過去。音樂突然變大聲時，幾乎每根柱子都要重畫，這段刷新時間會拉長到肉眼看得出來。這是目測「幀率很低」的主要原因。
4. bars 的序列埠不是瓶頸。115200 baud 每秒能傳約 11,520 位元組，每秒 62.5 幀、每幀 54 位元組只占約 29%。組員新版 Mode B 的 payload 原本是 144 位元組（封包 150 位元組），每秒 62.5 幀約占 81%；2026-12-11 改成參數化傳送（perf7）後只剩 14 位元組，約占 8%。這部分屬於組員的程式，列在最後的 Mode B 方案（方案 7），優先級最低。
5. Mode B 的瓶頸和 bars 不同：每幀只寫約 2,500 像素，但呼叫約 1,700 次寬 1 像素的 `fillRect`／`drawFastHLine`，時間主要花在每次呼叫的固定開銷，提高 SPI 時脈幫助很小（見方案 6）。
6. 電腦端送封包的頻率有可能低於設定的 62.5 幀（預覽和送封包綁在同一個 Tk 迴圈裡），但目前沒有實測數據。所以只把它列成「量測後才決定要不要做」的條件式方案。

### 影片逐格觀察（2026-12-10 上傳，30 fps、約 2.8 秒）

- 相鄰兩格的柱高幾乎每格都不同，所以 TFT 實際上並不是每秒只更新個位數次。
- 第 49 到 52 格（約 100 ms），可以看到新的高柱從最左邊一路往右出現；第 4、5、16、17 格也有單根柱子只畫了一半（柱頂顏色和柱身對不上）。這符合第 2、3 點：單幀繪圖時間長，而且看得到繪製過程。
- 影片是手持拍攝，而且只有 30 fps，無法精確量出更新率，所以要靠實機量測（方案 2 的除錯覆蓋層）確認。拍攝時燒的是哪一版韌體（4 MHz 或 20 MHz）沒有確認，`perf0_pr_4mhz` 和 `perf1_spi20` 的比較可以釐清。

## 最終版本（2026-12-11）

Alex 實測方案 9（Mode B 逐欄合成）有效，採用「無反鋸齒的逐欄合成＋每秒約 100 幀」為最終版本：

- 韌體預設（`nodemcu-32s`）：SPI 40 MHz、bars dirty span、Mode B 批次繪圖＋逐欄合成（`PERF_MODEB_COLUMN=1`），反鋸齒關，覆蓋層關。
- 電腦端預設：`REFRESH_MS = 10`、`HOP_SIZE = 256`、`--paced`、Mode B 逐欄合成（`--no-column` 可關閉），`--aa` 預設關。
- 現場只要執行 `python -m pc --serial COMx`；要看覆蓋層數字時加 `--debug`。
- 反鋸齒（方案 8）程式與 `perf8_modeb_aa`、`perf9b_modeb_column_aa` 環境保留，之後要比較時再用。

## 現場實測結果（2026-12-11）

Alex 依「現場測試步驟」逐一燒錄測試，畫面都正常，40 MHz 沒有雜點或錯位。測試途中有換音樂，數字只能粗略比較。

| 環境 | fps | rx | drw 平均／最大（ms） | gap（ms） | spi（MHz） |
| --- | --- | --- | --- | --- | --- |
| `perf0_pr_4mhz` | 10 | 57 | 89.4／102.5 | 111 | 4.0 |
| `perf1_spi20` | 56 | 57 | 6.0／7.9 | 33 | 20.0 |
| `perf2_dirty` | 62 | 63 | 5.6／9.4 | 31 | 20.0 |
| `perf3_spi40` | 59 | 59 | 5.3／7.7 | 30 | 40.0 |
| `perf4_modeb_batch` | 58 | 59 | 9.8／15.0 | 33 | 40.0 |

結論：

1. 方案 1（4 MHz 改回 20 MHz）是決定性的修正：fps 從 10 提高到約 56～62，每幀繪圖時間從約 89 ms 降到約 6 ms。
2. 從 `perf1` 開始，fps 都等於 rx，代表 ESP32 每收到一幀就能畫完，幀率上限已經由電腦端送出的頻率（約 60）決定。方案 3、4 主要是把每幀繪圖時間再壓低、留更多餘裕，對 fps 的數字影響不大。
3. gap 約 30 ms，表示偶爾有兩幀之間隔了約兩個幀時間。來源推測是電腦端計時（Tk 的 `after()` 精度），尚未用 `--paced` 驗證。
4. `perf4` 那一列是在 Mode B 下量的（Alex 確認），fps 58、繪圖時間 9.8 ms，畫面正常，沒有看到負面效果，所以保留批次繪圖。但沒有在 `perf3`（不開批次繪圖）下量 Mode B 作為對照，批次繪圖本身省下多少時間還沒有單獨量到。
5. 依 Alex 決定，全部方案都採用：程式預設值改為 40 MHz、bars dirty span、Mode B 批次繪圖，覆蓋層預設關閉。預設環境 `nodemcu-32s` 就是正式版；`perf*` 環境都明確寫出各自的旗標，保留作為之後重測的對照。Mode B 批次繪圖屬於組員的模式，合併到 `main` 前要請組員確認。

## 實作狀態（2026-12-10）

方案 1～6 都已在 `alex/integrate-ili9341-perf` 實作完成，並已現場測試（見上一節）；方案 7 是條件式，交給組員決定。

| 編號 | 方案 | 狀態 | 怎麼測 |
| --- | --- | --- | --- |
| 1 | SPI 改回 20 MHz | 已完成 | `perf0_pr_4mhz` 對 `perf1_spi20` |
| 2 | 除錯覆蓋層 | 已完成 | 所有 `perf*` 環境都會顯示；電腦端加 `--debug` |
| 3 | bars dirty span | 已完成，`check.py` 確認新舊路徑逐像素相同 | `perf2_dirty` |
| 4 | SPI 40 MHz（退路 26.67 MHz） | 已完成 | `perf3_spi40`、`perf3b_spi27` |
| 5 | 電腦端獨立送封包節奏 | 已完成，2026-12-11 起為預設（`--no-paced` 關閉） | 預設就是 |
| 6 | Mode B 批次繪圖 | 已完成，`check.py` 確認畫面不變 | `perf4_modeb_batch`，最後才測 |
| 7 | Mode B 序列埠頻寬 | 未實作（條件式，屬組員） | 看 Mode B 的 `rx` |

預設環境 `nodemcu-32s` 已改為測試後選定的組合：40 MHz、dirty span 開啟、Mode B 批次繪圖開啟、覆蓋層關閉（各旗標的預設值寫在 `main.cpp` 與 `bars_draw.h`）。之後若要清理，再另開 commit 移除舊路徑、旗標與 `perf*` 環境。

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
| 2 | 除錯覆蓋層（編譯旗標 `PERF_OVERLAY`） | 前提：沒有實測就無法判斷 | 必做，是量測工具，所有 `perf*` 環境都會開 | 只在 `perf*` 環境顯示 |
| 3 | bars 改成只重畫每根柱子變色的範圍（dirty span） | 重畫量是實際變化的約 5 倍 | 高。實作後模擬寫入量從 30,045 降到 8,845 像素（29%），fillRect 每幀約 43 次；`tools/check.py` 確認新舊路徑逐像素相同 | 無 |
| 4 | SPI 時脈從 20 MHz 提高到 40 MHz（不穩定時退到 26.7 MHz） | 傳輸時間與時脈成反比 | 高（傳輸速度一定會加倍）。ILI9341 規格書寫的寫入時脈上限只有 10 MHz，但 Adafruit_ILI9341 在 ESP32 上的預設值就是 40 MHz，實務上普遍可用；是否穩定要靠現場目視確認 | 無（不穩定時會出現雜點） |
| 5 | 條件式：把送封包移出 Tk 預覽迴圈（`--paced`） | 電腦端送封包頻率可能不足 | 已做成選用參數，只在方案 2 量到 `rx` 明顯低於 60、且 `--debug` 的送出幀數也不足時才用 | 預覽視窗降到約每秒 30 次 |
| 6 | Mode B：整幀包成一次 SPI 交易（批次繪圖） | Mode B 每幀約 1,700 次呼叫，時間花在每次呼叫的固定開銷 | 中。省下的是每次呼叫的交易開始／結束與 CS 切換，`setAddrWindow` 仍然每次都要送；實際效果要用覆蓋層的 `drw` 量。**優先級最低**，見方案 6 | 無 |
| 7 | Mode B 序列埠頻寬（perf7：參數化傳送） | Mode B 封包約占 115200 baud 的 81% | 已實作（2026-12-11，組員同意）：封包 150→14 B，波形改由韌體逐像素計算 | 波形更貼近理想曲線（見 perf7 一節） |

模擬數字（`python tools/perf_sim.py`，使用合成音樂；換算假設 SPI 沒有空檔，只能當相對比較）：

| | 平均像素／幀 | 4 MHz 平均（p95） | 20 MHz 平均（p95） | 40 MHz 平均（p95） |
| --- | --- | --- | --- | --- |
| 現行 | 30,045 | 121.0 ms（141.7） | 24.9 ms（29.1） | 12.9 ms（15.0） |
| 方案 3（實作後實測寫入量） | 8,845 | 35.8 ms（55.1） | 7.5 ms（11.5） | 4.0 ms（6.0） |
| 理論下限（只畫變色像素） | 6,185 | 24.9 ms | 5.1 ms | 2.6 ms |

Mode B（同一段合成音樂、PR #1 的 `mode_b`）：每幀平均寫入 2,497 像素、呼叫 1,716 次（p95 1,855），真正變色只有 932 像素。每次呼叫的固定開銷沒有實測，假設 5～10 µs 時，20 MHz 每幀約 11～19 ms，40 MHz 約 10～18 ms，時脈加倍幾乎沒差。

### 評估後不採用的方案

| 方案 | 不採用原因 |
| --- | --- |
| 提高 baud rate | bars 只用了約 29%；Mode B 改成參數化傳送後只用約 8%，都不需要提高 |
| 換成 TFT_eSPI／LovyanGFX 並使用 DMA | Adafruit_GFX 只在 ESP32-S2／S3 上啟用 DMA（`Adafruit_SPITFT.h`），我們用的是第一代 ESP32；它已經是每 32 像素一批、透過硬體 FIFO 連續送出，接近線路速度。換函式庫要改寫繪圖層與 parity 測試，工程量大，收益又不確定 |
| 殘影漸層改成固定在絕對高度 | 模擬結果和方案 3 幾乎一樣（8,801 對 8,845 像素），還會改變外觀 |
| bars 用 `startWrite()` 把整幀包成一次 SPI 交易 | bars 每幀只有幾十次呼叫，省下的時間不到 1 ms。Mode B 呼叫次數多，另列為方案 6 |
| Mode B 合併 1 像素寬的欄、或減少 `SEGMENTS` | 會改變外觀，屬於組員的設計決定 |
| 用 TE 腳位和面板掃描同步 | 模組沒有拉出 TE 腳位（未確認），而且需要改硬體 |

## 3. 測試流程設計

### 同一份程式碼，用 PlatformIO 環境切換

所有方案都以編譯旗標控制。`platformio.ini` 有下列環境，每一個都在前一個的基礎上多開一項，名稱前綴數字讓 PlatformIO 側欄照測試順序排列。Alex 在 VS Code 的 PlatformIO 側欄選環境、按 Upload，就能燒入對應的組合，**不需要切 branch，電腦端程式也不用動**（每個方案的畫面都和現行逐像素相同，電腦端完全共用）。除錯覆蓋層（方案 2）在所有 `perf*` 環境都以 `-D PERF_OVERLAY=1` 開啟，預設環境 `nodemcu-32s` 不開。

2026-12-11 現場測試後，`perf0_pr_4mhz`、`perf1_spi20`、`perf2_dirty`、`perf3_spi40`、`perf3b_spi27`、`perf4_modeb_batch` 已套用為預設並移除，對應的舊程式路徑（`PERF_DIRTY_SPAN=0` 的整根重畫、`PERF_MODEB_BATCH=0` 的逐次交易）也一併刪除；它們的實測數字保留在「現場實測結果」一節。目前的環境：

| 環境 | 內容 | 電腦端參數 |
| --- | --- | --- |
| `nodemcu-32s`（預設） | 正式版：40 MHz、bars dirty span、Mode B 批次繪圖，覆蓋層關（`--debug` 可叫出） | 無 |
| `perf5_panel119` | 正式版＋覆蓋層＋面板 119 Hz | `--refresh-ms 10 --hop 256` |
| `perf8_modeb_aa` | 正式版＋覆蓋層＋Mode B 反鋸齒（方案 8） | `--aa` |
| `perf9_modeb_column` | 正式版＋覆蓋層＋Mode B 逐欄合成（方案 9） | `--column` |
| `perf9b_modeb_column_aa` | 正式版＋覆蓋層＋Mode B 逐欄合成＋反鋸齒 | `--column --aa` |

旗標沒有設定時的預設值：`PERF_SPI_HZ`、`PERF_OVERLAY`、`PERF_PANEL_HZ` 在 `main.cpp`，`PERF_MODEB_AA`、`PERF_MODEB_COLUMN` 在 `modes/mode_b/mode_b_draw.h`。電腦端參數要和燒錄的環境一致，預覽才會和 TFT 相同。

### 現場測試步驟（2026-12-11 第一輪，已完成）

依序燒入 `perf0_pr_4mhz` → `perf1_spi20` → `perf2_dirty` → `perf3_spi40`（有雜點改 `perf3b_spi27`）→ `perf4_modeb_batch`，每一步執行 `python -m pc --serial COMx --debug` 播放同一段音樂 30 秒，記錄覆蓋層數字。結果見「現場實測結果」。之後的測試步驟寫在各方案的章節（方案 8、9 與「突破 60 幀」）。

## 4. 方案 2：除錯覆蓋層

### 使用方式

- 任何環境（包括預設的 `nodemcu-32s`）：執行 `python -m pc --serial COMx --debug`，電腦每秒送一個除錯控制封包（`A5 5C`，格式見 [PROTOCOL.md](PROTOCOL.md)），ESP32 收到就顯示覆蓋層；關掉 `--debug` 後超過 3 秒沒收到，覆蓋層自動關閉並重畫畫面。
- `perf*` 環境：`build_flags` 有 `-D PERF_OVERLAY=1`，開機就顯示，不需要 `--debug`。
- 電腦端的 `--debug` 也會每秒在終端機印一行實際送出幀數與 `write` 失敗次數，例如 `[debug] 送出  62.5 幀/秒　write 失敗 0`。`--debug` 需要搭配 `--serial`；不加時行為和原本完全相同。

### 顯示內容（螢幕最上方一行，每秒更新一次）

```
fps 58 rx 61 drw 4.1/9.8ms gap 31 spi 20.0M
```

覆蓋層只畫在第 0～8 列（一行 6×8 的文字）。bars 的柱頂最高到第 17 列（`BASELINE_Y − MAX_BAR_H` = 224 − 207），組員新版 `mode_b` 的波形在第 20～220 列，所以不會蓋到圖形。只在收到資料、正在繪圖時顯示，待機畫面不畫。

| 欄位 | 白話 | 定義（全部實測，不是估算） |
| --- | --- | --- |
| `fps` | 實際幀率，最重要的數字 | 過去 1 秒實際呼叫 `screen.onFrame` 並畫完的次數 |
| `rx` | 收到幾幀，用來判斷瓶頸在電腦端／序列埠還是畫圖 | 過去 1 秒 CRC 正確的幀數 |
| `drw` | 畫一幀要多久，各方案就是在縮短它 | `screen.onFrame` 前後用 `micros()` 量的繪圖時間，平均／最大（ms）。Adafruit 的寫入是阻塞式的，量到的就是實際傳輸時間 |
| `gap` | 最卡的一下 | 過去 1 秒兩次繪圖完成之間的最大間隔（ms） |
| `spi` | 確認燒對環境 | 編譯設定的 SPI 時脈（`PERF_SPI_HZ`），顯示一位小數，26.67 MHz 顯示為 `26.6M` |
| `crc` | 傳輸中壞掉的幀 | 過去 1 秒的 CRC 錯誤數（`FrameReader` 加計數器）。只在大於 0 時才附加在行尾，例如 `crc 3`，平常不占位置 |

- 覆蓋層本身的繪圖時間不計入 `drw`，也從 `gap` 扣除（每秒畫一次文字約需數 ms，不扣會被誤算成卡頓）。
- 文字用 `setTextColor(前景, 背景)` 直接覆寫，不需要先清除；行長變短時在行尾補空白，把上一次較長的文字蓋掉。
- 模式切換或逾時重畫整個畫面時，覆蓋層會被清掉，下一秒自動畫回來。

往返延遲量測（畫面比聲音晚多少）不屬於幀率優化，延後到 [PROGRESS.md](PROGRESS.md) 第 6 項量測聲畫時間差時再做。

### 實作內容

- `firmware/src/main.cpp`：統計（`PerfStats`）與覆蓋層繪圖（`perfDrawOverlay`）在所有環境都編譯進去；`overlayActive()` 決定是否顯示（`PERF_OVERLAY=1`，或 3 秒內收到要求顯示的除錯控制封包）。覆蓋層只在韌體上有，`Screen`／模式繪圖不變，所以 parity 測試不受影響。
- `firmware/src/protocol.h`、`pc/protocol.py`：`FrameReader` 加 CRC 錯誤計數，並解析除錯控制封包（`SYNC_DEBUG = 0x5C`，常數由 `python -m pc.gen_headers` 同步）；`tools/check.py` 測試除錯控制封包夾在畫面幀之間時不影響解析，parity 的位元組流也夾帶這種封包。
- `platformio.ini`：所有 `perf*` 環境的 `build_flags` 有 `-D PERF_OVERLAY=1`。
- `pc/main.py`：`--debug` 參數，每秒送除錯控制封包，並印出實際送出幀數與 `write` 失敗次數（`link.dropped` 的增量）。

## 5. 方案 3：bars 只重畫變色的範圍（dirty span）

### 原因

`drawColumn` 只要柱高、殘影高度或顏色有一項改變，就會把整根柱子從殘影頂端到底部全部重畫。殘影的 12 段漸層是依殘影高度等分的，殘影高度一變，所有分段的邊界都會移動；主柱則每次都從底部整段重畫，即使只有柱頂動了幾個像素。

### 做法（輸出必須和現行逐像素相同）

1. 新增一個純整數函式 `columnColorAt(i, y, barH, trailH, color)`，依照現行 `drawColumn` 的規則，回傳第 `i` 根柱子在第 `y` 列的顏色：`y < trailTop` 是背景色；`trailTop ≤ y < barTop` 是第 `k` 段殘影色（`k` 用和現行相同的 `ys`／`ye` 公式找，`ye` 同樣截到 `barTop`）；`y ≥ barTop` 是主柱顏色。
2. `draw()` 對每根有變化的柱子，從圖表頂端（`BASELINE_Y − MAX_BAR_H`）往下找第一個新舊顏色不同的列 `y0`，再從底部往上找最後一個不同的列 `y1`。舊狀態用 `View` 裡已經記錄的 `prevBarH`、`prevTrailH`、`prevColor`。
3. 用現行的分段方式重畫，但每一段 `fillRect` 都截到 `[y0, y1]` 範圍內；背景段改成畫 `[y0, trailTop)` 與範圍的交集。這樣仍然只用 `fillRect`，符合繪圖規則，不需要新增繪圖指令。
4. `begin()` 之後 `View.reset()` 把舊狀態設成高度 0，用 `columnColorAt` 算出來整欄都是背景色，和 `begin()` 實際畫出的畫面一致。`prevColor = -1` 只出現在高度 0 的狀態，不會被拿來比較。
5. Python `pc/modes/bars/draw.py` 同步做相同修改，函式與變數名稱一一對應。
6. 韌體以 `#if PERF_DIRTY_SPAN`（預設 1）保留舊的 `drawColumn` 路徑，供 `perf0_pr_4mhz`／`perf1_spi20` 比較。Python 以 `draw.DIRTY_SPAN`（預設 True）對應，舊路徑留給 `tools/perf_sim.py` 比較寫入量。測試結束、選定版本後，在後續 PR 移除舊路徑與旗標。

每列的掃描最多 207 列 × 16 根，而且都是整數比較，ESP32 上只要幾十微秒，可以忽略。

### 驗收（已通過）

- `python tools/check.py`：parity 用預設（`PERF_DIRTY_SPAN=1`）與 `-DPERF_DIRTY_SPAN=0` 各編一次，兩條韌體路徑都和 Python 預覽逐像素一致，等於證明新舊畫面相同。
- `python tools/perf_sim.py`：同時用新舊路徑畫同一串 payload，20 秒內畫面不同的幀數為 0；新路徑實際寫入平均 8,845 像素（p95 13,645）、fillRect 約 43 次，和預估的 dirty span 寫入量相同。

## 6. 方案 4：SPI 時脈

- 已完成：`main.cpp` 用 `PERF_SPI_HZ` 巨集（預設 20 MHz），由 `platformio.ini` 的 `build_flags` 覆寫；新增 `perf3_spi40` 與 `perf3b_spi27`。ESP32 的 SPI 時脈是 80 MHz 整數分頻，所以只選 40、26.67、20 MHz 這幾個值（`perf0_pr_4mhz` 的 4 MHz 只用來重現 PR #1 的基準）。
- 覆蓋層的 `spi` 欄位顯示實際設定值。
- ILI9341 的規格書把寫入時脈週期下限定為 100 ns，也就是 10 MHz；目前用的 20 MHz 本來就已經超出規格。實務上多數模組在 40 MHz 都能正常運作，Adafruit_ILI9341 在 ESP32 上的預設時脈也是 40 MHz（`Adafruit_ILI9341.cpp` 的 `SPI_DEFAULT_FREQ`）。超出規格時常見的失敗現象是色塊、錯位或雜點，所以要用目視驗收。
- 驗收：`perf3_spi40` 連續播放 1 分鐘，畫面沒有雜點、錯位或殘留色塊。有問題就改用 `perf3b_spi27`（26.67 MHz）。

## 7. 方案 5（條件式）：電腦端送封包脫離 Tk 迴圈

**2026-12-11 起改為預設（`--no-paced` 可以關閉）。** 現場用 `--paced --refresh-ms 10` 實測，bars 可以收到並畫出約 100 幀，送幀節奏比 Tk 計時穩定。

- 用法：預設即開啟；要改回舊的 Tk 計時，用 `python -m pc --serial COMx --debug --no-paced`。
- 原因推測：`preview.py` 每個 tick 要把 960×720 的畫面編碼成 PPM 交給 Tk 解碼，而且 Windows 上 `root.after` 的計時精度約 15.6 ms，兩者都可能讓 tick 間隔超過 16 ms。這部分目前沒有實測，所以列為條件式方案。
- 做法（`pc/preview.py` 的 `PacedTicker`）：計算與送封包在獨立執行緒以 `time.perf_counter()` 固定 `REFRESH_MS` 節奏呼叫 `app.tick()`，落後超過一幀時重新對齊、不連續補送；Tk 只負責約每秒 30 次顯示最新畫面。兩個執行緒以同一把鎖存取 `app`（包括空白鍵模擬按鈕）。`App.tick()` 介面不變，`tools/check.py` 照常可測。用測試音實測每秒 62.3 次 tick（目標 62.5）。
- 驗收：`--debug` 的終端機輸出中，實際送出幀數穩定在 60 以上，覆蓋層 `rx` 跟著提高。

## 8. 方案 6、7：Mode B（優先級最低）

**只有在 Mode A（bars）完成前面所有方案並確認有效後才測。Mode B 是組員負責的程式，實作前要先和組員確認。**

### 依據

`python tools/perf_sim.py` 最後一段用同一段合成音樂模擬 PR #1 的 `mode_b`（建立 `ModeB` 與 `mode_b.draw`，用 `CountingCanvas` 計算每次 `fillRect` 的像素與呼叫次數，再和上一幀的畫布比對變色像素）。結果是每幀約 2,500 像素、1,700 次呼叫。音浪有 283 個寬 1 像素的區段，波形一直流動，幾乎每個區段每幀都會變；每個變動的區段要清掉 3 層舊音浪、補中心線、再畫 3 層新音浪，共 7 次呼叫。Adafruit 的 `fillRect` 每次都會開始與結束一次 SPI 交易（ESP32 上包含取得 SPI 互斥鎖與切換 CS），再送 `setAddrWindow`，所以時間主要花在呼叫次數，不在像素量。

### 方案 6：整幀包成一次 SPI 交易（環境 `perf4_modeb_batch`）

- 做法（`firmware/src/batch_gfx.h`，旗標 `PERF_MODEB_BATCH`，預設 0）：`drawFrameBatched` 做和 `Screen::onFrame` 相同的檢查，前後呼叫 `tft.startWrite()`／`tft.endWrite()`，中間把 `tft` 包成轉接類別 `BatchGfx` 交給模式的 `draw`：`fillRect` 轉呼叫 Adafruit 的 `writeFillRect`，`drawFastHLine`／`drawFastVLine` 轉呼叫 `writeFastHLine`／`writeFastVLine`，`drawPixel` 轉呼叫 `writePixel`。這些 `write*` 方法不會再開始交易，是 Adafruit 設計給批次繪圖用的，所以不會有巢狀交易的問題。
- 因為模式的 `draw` 本來就是樣板（`template <class GFX>`），轉接類別只在韌體端，**不需要改 `mode_b` 的檔案，也不需要在 `pc/gfx.py` 新增繪圖指令**，畫面逐像素不變。`main.cpp` 的 `drawFrame` 只在 Mode B 時走批次繪圖，bars 不變；覆蓋層在交易之外畫。
- `parity.cpp` 的 `MockGfx` 加上 `write*`／`startWrite`／`endWrite`，`tools/check.py` 以 `-DPARITY_MODEB_BATCH=1` 再編一次，確認轉接後的畫面和 Python 預覽逐像素一致。
- 預期：省下每次呼叫的交易開始／結束與 CS 切換；`setAddrWindow` 的命令位元組仍然每次都要送。實際能省多少要看覆蓋層的 `drw`。
- 驗收：`python tools/check.py` 通過；Mode B 下 `drw` 比前一個環境明顯下降，畫面沒有錯位。
- 之後如果還需要，可以請組員考慮只重畫變色的範圍（類似方案 3）：模擬顯示真正變色的像素每幀只有約 930 個，但這要改 `mode_b_draw.h` 與 `draw.py`，由組員決定。

### 方案 7：序列埠頻寬

- 原本 Mode B 封包 150 位元組，每秒 62.5 幀約占 115200 baud 的 81%。
- 2026-12-11 以 perf7（參數化傳送）解決，封包降到 14 位元組，見「突破 60 幀」一節。

## 10. 突破 60 幀（2026-12-11 新增）

現場實測顯示 fps 一直等於 rx（約 60），每幀繪圖只要約 5 ms（bars）或 10 ms（Mode B），所以上限是電腦每 16 ms 送一幀（`REFRESH_MS = 16`）。要再往上，要同時處理三關：

| 關卡 | 限制 | 做法 |
| --- | --- | --- |
| 電腦送幀頻率 | `REFRESH_MS = 16`，約 62.5 幀；Windows 上 Tk 計時精度約 15.6 ms | `--refresh-ms 10`（100 幀）或 `8`（125 幀）；需要 `--paced`（預設已開） |
| 新音訊的頻率 | 每 512 個樣本（約 10.7 ms）一批，超過約 94 幀時有些幀沒有新音訊 | `--hop 256`（約 5.3 ms 一批），分析視窗長度不變 |
| 面板掃描 | Adafruit 初始化設定約 79 Hz，超過的幀看不到 | `perf5_panel119`（`PERF_PANEL_HZ=119`） |
| 序列埠（只有 Mode B） | 原本 Mode B 一幀 150 B，115200 baud 下上限約 77 幀 | `perf7`：Mode B 參數化傳送，一幀 14 B（見下） |

### 電腦端參數（預設行為不變）

- `--refresh-ms N`：覆寫 `REFRESH_MS`。小於 16 時不要加 `--no-paced`，否則會印出提醒。
- `--hop N`：覆寫 `HOP_SIZE`（1～4096），例如 256。bars 的 `Spectrum.push` 改成依實際區塊長度移動，`--hop` 不會出錯；Mode B 的計算只讀 `window.samples`，不受影響。

### `perf5_panel119`

正式版設定（40 MHz、dirty span、Mode B 批次繪圖）＋覆蓋層＋`PERF_PANEL_HZ=119`：`tft.begin` 之後送 `FRMCTR1 = 0x00, 0x10`。待機畫面最下面一行會顯示「SPI 40.0 MHz  119 Hz」，確認燒對。模組沒有拉出 TE 腳，無法和面板掃描同步，提高後可能出現水平撕裂線，要目視確認。

### 測試步驟

1. 燒入 `perf5_panel119`，在 bars 模式下依序執行，各播同一段音樂 30 秒，記下覆蓋層的 `fps`、`rx`、`drw`、`gap`：
   - `python -m pc --serial COMx --debug`（16 ms，基準）
   - `python -m pc --serial COMx --debug --refresh-ms 10`
   - `python -m pc --serial COMx --debug --refresh-ms 10 --hop 256`
   - `python -m pc --serial COMx --debug --refresh-ms 8 --hop 256`
2. 目視比較是否明顯更順、有沒有撕裂線。看不出差別或撕裂明顯時，維持 79 Hz 與 16 ms。
3. 切到 Mode B 用同樣的指令再測一次。perf7 之後 Mode B 一幀只有 14 B，`--refresh-ms 10` 時 `rx` 應該跟得上 100。

### `perf7`：Mode B 參數化傳送（2026-12-11，組員已同意修改 mode_b）

原本電腦送 3 層 × 48 點的波形取樣（144 B），韌體在點與點之間線性插值。現在電腦只送會影響波形的參數，韌體和預覽用同一套整數公式逐像素算出波形：

- payload 8 B：流動相位（uint16，0～65535 對應 0～4π）＋3 層振幅（uint16，單位 1/256 像素）。一幀 14 B，每秒 62.5 幀約占 115200 baud 的 8%，每秒 100 幀約 12%。
- 波形公式和原本 `compute.py` 相同：`(0.75·sin(2π·f_k·x + p + 1.4k) + 0.25·sin(4π·x − 0.5·(p + 1.4k) + k)) · sin(πx)^0.8 · amp_k`，`f_k = 1.5 + 0.5k`。節拍效果原本就是乘在振幅上，所以 3 個振幅已經包含節拍。自動增益、平滑、節拍偵測（ece5ce9）仍在電腦端計算。
- 整數實作（`spec.wave_y`／`waveY` 逐行對應）：1024 點 Q14 正弦表、每像素一個 Q14 包絡表與各層相位常數由 `spec.py` 預先算好，經 `gen_headers` 輸出到 `generated/mode_b_spec.h`；每幀只用整數乘法、移位與查表。音浪寬度沿用 283 像素，原本的增量繪圖（清上一幀、補中心線、畫三層）不變。
- 和浮點理想曲線比較（同一段合成音樂、每 5 幀取樣，3 層 × 283 像素）：

| | 平均誤差 | p99 | 最大誤差 | 誤差 ≥ 1 px 的比例 |
| --- | --- | --- | --- | --- |
| 舊：48 點＋線性插值 | 0.37 px | 1.16 px | 1.88 px | 2.8% |
| 新：逐像素整數公式 | 0.25 px | 0.54 px | 0.71 px | 0% |

  新版每個像素都在理想曲線的 1 像素以內（只剩取整誤差），波峰附近不再被折線削平。原本的波形頻率不高（每層最多 2.5 個週期），48 點折線的誤差本來就不大，所以肉眼差異主要在波峰與快速起伏處。
- 繪圖量不變：`tools/perf_sim.py` 模擬每幀約 1,940 次呼叫、3,565 像素（改版前 1,921 次、3,531 像素）。
- 這是 payload 格式的修改，電腦端與韌體要用同一版：燒錄任何環境後，電腦端也要更新到同一個 commit。

## 11. 方案 8：Mode B 反鋸齒（2026-12-11 新增，`perf8_modeb_aa`）

perf7 之後波形已經逐像素計算，但每一欄只能畫整數像素，斜的地方看得到階梯。方案 8 讓邊緣像素依覆蓋率和背景混色。

- 做法（`draw.py` 與 `mode_b_draw.h` 逐行對應，只用整數、`drawPixel` 與 `fillRect`）：
  - 座標改用 1/8 像素的定點數（`spec.wave_y8`／`waveY8`），每一欄的線段範圍是本欄與左邊一欄的 Y 加上線寬。
  - 線段上下邊緣的像素依覆蓋率量化成 8 階，用 `drawPixel` 畫預先算好的混色；完整覆蓋的中段照舊用 `fillRect`。8 階和 4 階的繪圖次數相同（每個邊緣都是一次 `drawPixel`），只差色表大小（3 層 × 9 色），所以用 8 階。
  - 混色表 `AA_565` 由 `spec.py` 用浮點算好，經 `gen_headers` 輸出到 `generated/mode_b_spec.h`，Python 用同一份。
  - 層交錯時只和背景混色，前一層的邊緣像素可能有輕微暗邊。
  - 清除上一幀時涵蓋線段碰到的每一個像素（包含混色的邊緣像素）。
- 切換：韌體 `PERF_MODEB_AA`（預設 0，`nodemcu-32s` 不開），新環境 `perf8_modeb_aa`（正式版設定＋覆蓋層＋反鋸齒）。電腦端預覽用 `python -m pc --aa` 開啟，要和燒錄的韌體一致預覽才相同。
- 驗證：`tools/check.py` 另外用 `draw.AA = True` 重跑一次模擬，和 `-DPERF_MODEB_AA=1`（以及再加批次繪圖）編出的韌體逐像素比對，全部通過；關閉時的畫面和之前完全相同。
- 繪圖量（合成音樂 10 秒，每幀平均）：

| | fillRect | drawPixel | 合計呼叫 | 寫入像素 | 40 MHz 估計（每次呼叫 5／10 µs） |
| --- | --- | --- | --- | --- | --- |
| 反鋸齒關 | 1,940 次（3,570 像素） | 0 | 1,940 | 3,570 | 11.1／20.8 ms |
| 反鋸齒開 | 1,782 次（3,619 像素） | 1,474 | 3,256 | 5,093 | 18.3／34.6 ms |

  呼叫次數多約 68%。現場實測 Mode B（批次繪圖）每幀 9.8 ms，換算每次呼叫約 4 µs，反鋸齒開啟後估計每幀約 15～17 ms，每秒 60 幀還夠，但 `--refresh-ms 10` 的 100 幀會吃不消。要現場用覆蓋層的 `drw` 確認。
- 測試：燒 `perf8_modeb_aa`，執行 `python -m pc --serial COMx --debug --aa`，切到 Mode B，目視比較邊緣是否平滑、交錯處暗邊是否明顯，記錄 `fps`、`drw`；再燒 `perf4_modeb_batch`（不加 `--aa`）比較。

## 12. 方案 9：Mode B 逐欄合成後合併寫入（2026-12-11 新增，`perf9_modeb_column`／`perf9b_modeb_column_aa`）

### 原因

ece5ce9（靈敏度調整）之後 Mode B 波動變大，現場實測 `perf4` 每幀繪圖 20.6 ms（約 46 幀）、`perf8`（反鋸齒）31.4 ms（約 31 幀），畫不完的幀被丟掉，造成頓挫。Mode B 每一欄要畫 7 次以上（清 3 層、補中心線、畫 3 層，反鋸齒再加邊緣像素），每次都要重設一次繪圖範圍，時間幾乎都花在這上面。

### 做法

- 新增繪圖指令 `writeColumn`：一次寫入一段垂直像素（韌體用 `setAddrWindow(x, y, 1, h)`＋`writePixels`）。
- 每一欄先把舊、新線段碰到的列區間合併成幾組（間隔不超過 `COLUMN_GAP` 的併成一組），每組在記憶體分別合成舊幀與新幀的顏色：背景、中心線、三層由下往上疊。舊幀用上一幀存的座標重算，不需要存整張畫面。
- 逐列比對舊、新顏色，只寫有變色的列；兩段變色之間沒變色的列不超過 `COLUMN_GAP` 就合併成一次寫入。
- 反鋸齒開啟時，邊緣像素和「下面那層的實際顏色」混色（`blend565`），層交錯處不再有暗邊。反鋸齒關閉時，畫面和現行路徑逐像素相同（合成音樂 625 幀全部相同）。
- `draw.py`（`COLUMN`、`python -m pc --column`）和 `mode_b_draw.h`（`PERF_MODEB_COLUMN`）逐行對應；`tools/check.py` 涵蓋逐欄合成與反鋸齒的四種組合，全部和韌體逐像素一致。

### 合併間隔 `COLUMN_GAP` 的選擇（`python tools/perf_sim.py`，合成音樂每幀平均，40 MHz）

| | 呼叫次數 | 寫入像素 | 每次呼叫 5 µs | 每次呼叫 10 µs |
| --- | --- | --- | --- | --- |
| 現行，反鋸齒關 | 1,940 | 3,565 | 11.1 ms | 20.8 ms |
| 方案 9 G=0 | 1,103 | 2,341 | 6.5 ms | 12.0 ms |
| 方案 9 G=4 | 669 | 3,048 | 4.6 ms | 7.9 ms |
| 方案 9 G=8 | 598 | 3,496 | 4.4 ms | 7.4 ms |
| **方案 9 G=16（採用）** | **507** | **4,615** | **4.4 ms** | **6.9 ms** |
| 方案 9 G=32 | 390 | 7,370 | 4.9 ms | 6.9 ms |
| 現行，反鋸齒開 | 3,256 | 5,089 | 18.3 ms | 34.6 ms |
| 方案 9 G=16，反鋸齒開 | 530 | 5,730 | 4.9 ms | 7.6 ms |

現場實測 `perf4` 20.6 ms 對應的是「每次呼叫約 10 µs」那一欄，所以預期方案 9 的 Mode B 每幀約 7～8 ms（反鋸齒開關差不多），約為現在的 1/3（反鋸齒開時約 1/4）。G=16 在兩種假設下都是最低或並列最低。

### 測試

1. 燒 `perf9_modeb_column`，執行 `python -m pc --serial COMx --debug --column`，切到 Mode B，記錄 `fps`、`rx`、`drw`、`gap`。
2. 燒 `perf9b_modeb_column_aa`，執行 `python -m pc --serial COMx --debug --column --aa`，再記錄一次，並目視比較邊緣與交錯處。
3. 兩者都可以再加 `--refresh-ms 10 --hop 256` 測 100 幀。

## 9. 交付順序與分支

1. 方案 1～6 已在 `alex/integrate-ili9341-perf` 依序 commit，每個 commit 都通過 `python tools/check.py`，所有環境都能編譯。
2. 現場依「現場測試步驟」測試，把結果記到 `docs/PROGRESS.md`。
3. 把選定的組合寫進 `nodemcu-32s`，開 PR 到 `main`，說明動到哪些共用檔案，並請組員確認（Mode B 的方案 6 一定要組員同意）。
4. 之後再開 PR 移除沒選上的舊路徑、旗標與 `perf*` 環境。
