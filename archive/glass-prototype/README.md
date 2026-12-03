# 玻璃頻譜材質預覽

網頁與本機桌面視窗共用 `scene.js`，使用相同的 `MeshPhysicalMaterial`、sRGB 頻帶配色、程序化棚燈環境、HDR Bloom、斜側視角與地面倒影。網頁產生模擬頻帶訊號；桌面以 `spectrum_webgl.py` 接入 Python 的即時 CABLE Output 音訊、平滑柱高、峰值漸白及殘影。

## 啟動

在專案根目錄先執行 `npm --prefix archive/glass-prototype ci`。依賴已安裝時，可用 `powershell -File .\archive\glass-prototype\start-preview.ps1` 開啟瀏覽器及本機伺服器；預設連接埠被占用時加 `-Port 8766`。停止伺服器請在終端按 Ctrl+C。

本機桌面版則執行 `.\.venv\Scripts\python.exe archive\legacy_preview.py`，不需先啟動網頁伺服器；程式會自動啟停 loopback 資產服務。Python 依賴見 `archive/requirements-legacy.txt`。

安裝後不需連外載入套件或 HDR 貼圖。不要直接雙擊 HTML，ES 模組需要透過本機 HTTP 服務載入。

## 調整與比較

`scene.js` 的 `sceneDefaults` 是網頁的預設值，與 Python 預設值一致。`main.js` 保留光學、煙燻、磨砂及水晶材質滑桿；`desktop.js` 只負責將 Python 輸入送入共用場景。材質、燈光、幾何、鏡面和色彩處理均由 `scene.js` 負責，避免兩份著色器外觀分歧。

預設斜側觀看，拖曳可旋轉、滾輪可縮放；可切換正面、暫停並開啟折射格線。材質滑桿新增正面發光占比、細倒角、殘影亮度與地面反射／粗糙度／長度倍率／亮度衰減。網頁使用與 Python 相同的 HSV sRGB 配色，不再把同一組數字當作不同色彩空間。

地面只畫一層半透明主柱色殘像，移除重複的玻璃反光與拖尾投影；殘像位於 XZ 平面，與 +Y 方向的主柱垂直 90°，沿 +Z 朝前伸縮。`floorLength` 控制長度／柱高倍率（預設 1.5），`floorFade` 僅控制遠端亮度衰減，`floorRoughness` 控制整個外框的柔化程度，預設 0.65；`floorReflection` 控制不透明度，預設 0.22。兩側與末端平滑漸淡，原本垂直拖尾不受影響。相機旋轉不會改變倒影在地面的方向。殘影位於柱後，參與物理玻璃的透射取樣；透明度由原本的垂直漸層與額外亮度倍率控制。

實際材質仍受 Three.js 畫面空間透射限制，沒有透明物件彼此間完整多重折射，也不是離線路徑追蹤。Bloom 是亮部擴散，並非真實間接照明。

套件固定為 Three.js 0.180.0，`package-lock.json` 記錄版本。參考：[MeshPhysicalMaterial](https://threejs.org/docs/pages/MeshPhysicalMaterial.html)、[透射範例](https://threejs.org/examples/webgl_materials_physical_transmission.html)。
