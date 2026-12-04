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

ESP32 逐位元組尋找同步碼。CRC 錯誤、len 超過 200，或者模式不是目前模式、長度不符的幀都會丟棄。一次讀完緩衝區，只畫最新的一幀。開機時先顯示待機畫面（READY、waiting for PC、目前模式），收到目前模式的第一幀才呼叫該模式的 `begin()` 開始繪製；超過 500 ms（`SIGNAL_TIMEOUT_MS`）沒收到可用的幀，就回到待機畫面。待機畫面只存在實機上，電腦預覽不模擬。每收到一個 CRC 正確的幀（不論模式），板載 LED（GPIO2）會閃一下。

各模式的 payload：

| 模式 | 長度 | 內容 |
| --- | --- | --- |
| `bars` | 48 B | 16 根柱高、16 個殘影高度、16 個峰值漸白程度，皆為 0–255，由低頻到高頻 |
| `mode_b` | 1 B | 範本：整體音量 0–255 |

以 `bars` 為例，一幀 54 B，每秒 60 幀約 3.2 KB/s；115200 baud 約可傳 11.5 KB/s。新模式的 payload 建議控制在 100 B 以內，才能維持每秒 60 幀。

## ESP32 → 電腦：模式回報

| 位元組 | 欄位 | 說明 |
| --- | --- | --- |
| 0–1 | 同步碼 | `A5 5B` |
| 2 | mode | ESP32 目前的模式 |
| 3 | crc | `mode` 這一個位元組的 CRC-8 |

ESP32 會在開機時、按下按鈕切換時，以及每隔 1 秒（`MODE_REPORT_INTERVAL_MS`）回報一次。電腦收到和自己不同的模式時，就換成那個模式的計算，下一幀開始送新模式的資料。在這之前送出的舊模式幀，ESP32 會因為模式不符直接忽略，所以切換時不會畫錯。
