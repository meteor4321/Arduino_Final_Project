# 序列埠封包格式

USB 序列埠 115200 baud、8N1。電腦端實作在 `pc/protocol.py`，韌體在 `firmware/src/protocol.h`，常數由 `python -m pc.gen_headers` 同步到 `generated/common_spec.h`。改格式屬於共用修改，見 [DEVELOPMENT.md](DEVELOPMENT.md)。

## 電腦 → ESP32：畫面幀

每 `REFRESH_MS`（預設 16 ms）送一個。

| 位元組 | 欄位 | 說明 |
| --- | --- | --- |
| 0–1 | 同步碼 | `A5 5A` |
| 2 | mode | 模式編號，等於 `pc/modes/__init__.py` 的 `MODES` 順序 |
| 3 | seq | 序號，每幀加 1，255 之後回到 0 |
| 4 | len | payload 長度，最多 200 |
| 5… | payload | 內容由各模式自己定義，長度必須等於該模式的 `PAYLOAD_SIZE` |
| 最後 | crc | CRC-8（多項式 0x07、初值 0），範圍是 mode 到 payload 最後一個位元組 |

ESP32 逐位元組尋找同步碼。CRC 錯誤、len 超過 200，或者模式不是目前模式、長度不符的幀都會丟棄（CRC 錯誤會累計在 `FrameReader` 的計數器，供除錯覆蓋層顯示）。一次讀完緩衝區，只畫最新的一幀。開機時依序顯示紅綠藍自檢、Music Visualizer 開機畫面（1.5 秒），再進入待機畫面（READY、waiting for PC、目前模式、baud 與 SPI 時脈），收到目前模式的第一幀才呼叫該模式的 `begin()` 開始繪製；超過 500 ms（`SIGNAL_TIMEOUT_MS`）沒收到可用的幀，就回到待機畫面。待機畫面只存在實機上，電腦預覽不模擬。每收到一個 CRC 正確的幀（不論模式），板載 LED（GPIO2）會閃一下。

各模式的 payload：

| 模式 | 長度 | 內容 |
| --- | --- | --- |
| `bars` | 48 B | 16 根柱高、16 個殘影高度、16 個峰值漸白程度，皆為 0–255，由低頻到高頻 |
| `mode_b` | 8 B | 參數化音浪：位元組 0–1 是流動相位（uint16，0–65535 對應 0–4π），之後 3 層（低頻 25–250 Hz、中頻 250–2000 Hz、高頻 2000–12000 Hz）各 2 B 振幅（uint16，單位 1/256 像素），皆為 little-endian。波形由韌體與預覽用相同的整數公式逐像素算出，公式見 `pc/modes/mode_b/spec.py` |

以 `bars` 為例，一幀 54 B，每秒 62.5 幀約 3.4 KB/s；115200 baud 約可傳 11.5 KB/s，占約 29%。`mode_b` 一幀 14 B，每秒 62.5 幀約 0.9 KB/s，占約 8%；每秒 100 幀也只占約 12%（2026-12-11 以前每幀 150 B、占約 81%，見 [PERF_PLAN.md](PERF_PLAN.md) 的 perf7）。新模式的 payload 建議控制在 100 B 以內，才能穩定維持每秒 60 幀。

## 電腦 → ESP32：除錯控制

只有電腦端加 `--debug` 時才送，每秒一個。

| 位元組 | 欄位 | 說明 |
| --- | --- | --- |
| 0–1 | 同步碼 | `A5 5C` |
| 2 | flags | bit0＝顯示除錯覆蓋層（`DEBUG_OVERLAY`），其他位元保留為 0 |
| 3 | crc | `flags` 這一個位元組的 CRC-8 |

ESP32 用同一個 `FrameReader` 解析，不影響畫面幀。收到 bit0＝1 就在畫面最上方顯示除錯覆蓋層，超過 3 秒沒收到就關閉並重畫畫面。燒的是 `perf*` 環境（`PERF_OVERLAY=1`）時覆蓋層開機就顯示，不需要這個封包。覆蓋層的欄位見 [PERF_PLAN.md](PERF_PLAN.md)。

## ESP32 → 電腦：模式回報

| 位元組 | 欄位 | 說明 |
| --- | --- | --- |
| 0–1 | 同步碼 | `A5 5B` |
| 2 | mode | ESP32 目前的模式 |
| 3 | crc | `mode` 這一個位元組的 CRC-8 |

ESP32 會在開機時、按下按鈕切換時，以及每隔 1 秒（`MODE_REPORT_INTERVAL_MS`）回報一次。電腦收到和自己不同的模式時，就換成那個模式的計算，下一幀開始送新模式的資料。在這之前送出的舊模式幀，ESP32 會因為模式不符直接忽略，所以切換時不會畫錯。
