# TFT 腳位筆記（ST7789 × ESP32）

螢幕為 ST7789 2.4 吋 240×320，介面是 SPI。板上標示的 SCL、SDA 只是沿用 I2C 的名稱，實際上是 SPI 的時脈線和資料線，不能接到 ESP32 的 I2C 腳位。

| TFT 腳位 | 接 ESP32 | 用途 |
|---|---|---|
| GND | GND | 共地 |
| VCC | 3.3V | 模組供電。板上有穩壓 IC 也可以接 5V，不確定的話接 3.3V 最安全 |
| SCL | GPIO18 | SPI 時脈（SCK），ESP32 用它控制資料傳送的節奏 |
| SDA | GPIO23 | SPI 資料（MOSI），指令和像素都從這條送進螢幕 |
| RES / RESET | GPIO25 | 硬體重置，開機時拉低一下讓螢幕重新初始化 |
| DC | GPIO26 | 告訴螢幕目前送來的是指令（低電位）還是像素資料（高電位） |
| CS | GPIO27 | 晶片選擇，拉低時螢幕才接收 SPI 資料 |
| BL / BLK | GPIO32 或 3.3V | 背光。韌體開機時會把 GPIO32 拉高，接 GPIO32 或直接接 3.3V 都會常亮；之後也可以用 PWM 調亮度 |

模式切換按鈕：一端接 GPIO33，另一端接 GND。韌體使用內建上拉電阻，不需要另外接電阻；按下時讀到低電位，穩定 30 ms 後切到下一個模式。腳位定義在 `pc/config.py` 的 `PIN_MODE_BUTTON`，改了要執行 `python -m pc.gen_headers`。

GPIO18 和 GPIO23 是 ESP32 硬體 SPI（VSPI）的預設腳位，速度最快，建議不要換。RESET、DC、CS、BL 可以改接其他一般 GPIO，只要韌體裡的腳位設定跟著改就好。ST7789 這邊不需要 MISO，因為只寫入、不從螢幕讀資料。

## CS 可以直接接 GND 嗎

SPI 的時脈線和資料線可以讓好幾個裝置共用，例如螢幕、SD 卡、感測器都掛在同一組線上，ESP32 送資料時大家都聽得到，所以每個裝置各有一支 CS 腳，用來決定現在是在跟誰溝通。CS 被拉到低電位的裝置才會接收資料，其他裝置的 CS 維持高電位，就會忽略線上的訊號。

這個專案的 SPI 線上只接了螢幕一個裝置，所以 CS 可以直接接 GND，讓螢幕一直處於接收狀態，還能省下一支 GPIO。

不過仍建議接 GPIO27。GPIO 數量足夠，而且接到 GPIO 時，萬一傳輸途中有雜訊導致螢幕收錯資料，韌體可以把 CS 拉高再拉低讓螢幕重新同步；之後若要加 SD 卡之類的 SPI 裝置，也不用重新接線。

## 疑難排解

### 燒錄失敗：Serial data stream stopped / [upload] Error 2

燒錄時出現 `Serial data stream stopped: Possible serial noise or corruption`，接著 `[upload] Error 2`，代表 ESP32 收到的燒錄資料被干擾。

- **TFT 的 VCC 接在 5V（本專案實測的原因）**：燒錄時 TFT 從同一條 USB 取電，造成電源雜訊。解法是燒錄前先拔掉 TFT 的 VCC 線，燒完再插回去。長期建議 VCC 改接 3.3V。
- **COM 埠被其他程式占用**：關掉 `python -m pc --serial`、PlatformIO 的序列埠監看視窗或 Arduino IDE 再燒錄。
- **燒錄速度太快**：在 `platformio.ini` 把 `upload_speed` 改成 `115200` 再試。
- **資料線品質不佳**：換一條短一點、確定能傳資料的 USB 線，也可以換一個 USB 埠，避免透過集線器連接。

### 燒錄成功，但螢幕不亮

背光沒亮時，畫面內容再正確也看不到。依序檢查：

1. BL 腳：韌體會把 GPIO32 拉高。也可以把 BL 直接接 3.3V，排除韌體的問題。
2. VCC 和 GND：用三用電表量模組的 VCC 對 GND，應該接近 3.3V（或 5V）。
3. 如果 BL 直接接 3.3V 背光仍然不亮，問題多半在硬體，例如杜邦線或麵包板接觸不良、排針沒焊好，或模組本身故障。可以換線，或換一塊模組測試。
