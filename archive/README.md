# 封存的電腦預覽

這裡保留三代比 TFT 華麗的電腦預覽：Three.js 物理玻璃、ModernGL 材質與 Tkinter 光暈版。它們的畫面和 ST7789 實際能顯示的效果不同，不能用來判斷 TFT 的樣子，只留作影片素材或外觀比較。日常調整請使用專案根目錄的 `test_spectrum_bars.py`（TFT 忠實預覽）。

頻譜計算與共用參數仍來自根目錄的 `test_spectrum_bars.py`；玻璃、Bloom、光暈等只屬於舊預覽的參數移到 `legacy_preview.py` 開頭。

```powershell
# 在專案根目錄執行
.\.venv\Scripts\python.exe archive\legacy_preview.py                       # Three.js 物理玻璃（需先安裝 archive/requirements-legacy.txt 與 npm 套件）
.\.venv\Scripts\python.exe archive\legacy_preview.py --renderer moderngl   # ModernGL 材質
.\.venv\Scripts\python.exe archive\legacy_preview.py --renderer cpu        # Tkinter 光暈版
.\.venv\Scripts\python.exe archive\legacy_preview.py --tone 1000           # 定頻測試，可與上述任一模式搭配
```

Three.js 版需要先執行 `npm --prefix archive/glass-prototype ci`。網頁版材質預覽見 [glass-prototype/README.md](glass-prototype/README.md)。

| 檔案 | 內容 |
| --- | --- |
| `legacy_preview.py` | 舊預覽入口、玻璃與光暈參數、Tkinter 繪圖 |
| `spectrum_webgl.py` | Qt 桌面視窗與 Three.js 場景的橋接 |
| `spectrum_gpu.py`、`spectrum_glass.py` | ModernGL 實心柱與手寫近似玻璃 |
| `glass-prototype/` | Three.js 玻璃場景（桌面與網頁共用） |
| `requirements-legacy.txt` | 舊預覽需要的 Python 套件 |
| `scripts/start-scrcpy-audio.bat` | 舊的 scrcpy 手機音訊方案，已改用 AudioShare |

## 舊預覽參數說明（原 docs/PARAMETERS.md）

參數位於 `archive/legacy_preview.py` 開頭，修改後重新啟動。預設 `--renderer gpu` 在 Qt 桌面視窗中使用與網頁相同的 `archive/glass-prototype/scene.js`、`MeshPhysicalMaterial` 及 HDR Bloom。網頁預設值位於同一模組的 `sceneDefaults`，Python 啟動時會將下列設定送入共用場景。

| 參數 | 預設值 | 調整效果 |
| --- | --- | --- |
| `BAR_GLASS_ENABLED` | `True` | 設為 `False` 使用原本的 ModernGL 實心柱。 |
| `GLASS_ROUGHNESS` | `0.12` | 0～1；越大反光越柔和，越小越清晰。 |
| `GLASS_IOR` | `1.50` | 1～2.2；1 不偏折，越大背景及殘影折射越明顯。 |
| `GLASS_DEPTH` | `1.00` | 大於 0；同時改變幾何柱深與物理透射厚度。 |
| `GLASS_ATTENUATION_DISTANCE` | `1.20` | 大於 0；越小體積吸收越強、透色越深。 |
| `GLASS_DISPERSION` | `0.20` | 0～0.5；增加折射邊緣的細微彩色分光。 |
| `GLASS_EXPOSURE` | `1.10` | 大於 0；共用 ACES 色調映射前的曝光。 |
| `GLASS_EMISSION` | `0.80` | 大於等於 0；整體自發光強度，0 關閉。 |
| `GLASS_ENVIRONMENT` | `0.80` | 大於等於 0；中性攝影棚環境反射強度。 |
| `GLASS_BEVEL` | `0.035` | 0.01～0.20；倒角半徑占柱寬比例，越小亮邊越細。 |
| `GLASS_BACKDROP_LIGHT` | `0.60` | 大於等於 0；開啟參考格線後的格線亮度。 |
| `GLASS_BODY_EMISSION` | `0.12` | 大於等於 0；正面自發光占比，過高會遮住透射。 |
| `GLASS_CAMERA_YAW` | `20.0` | -55～55 度；0 正面，正值從右側觀看。 |
| `GLASS_CAMERA_PITCH` | `12.0` | 3～45 度；越高越能看見頂面與平貼地面的倒影。 |
| `GLASS_FLOOR_REFLECTION` | `0.22` | 0～1；單層地面殘像不透明度，越小越透明，0 關閉。 |
| `GLASS_FLOOR_LENGTH` | `1.50` | 大於 0；朝前投影長度／主柱高度，1 等長，越大越長。 |
| `GLASS_FLOOR_FADE` | `3.0` | 大於 0；亮度衰減距離，越大遠端越亮，不改實際長度。 |
| `GLASS_FLOOR_ROUGHNESS` | `0.65` | 0～1；地面殘像的兩側與末端柔化程度，越大邊界越模糊。 |
| `GLASS_TRAIL_GAIN` | `1.40` | 大於等於 0；殘影亮度倍率，不改時間與高度。 |
| `GLASS_RENDER_SCALE` | `1.0` | 1～2；主場景解析度倍率，預設已有 MSAA 抗鋸齒，調高增加 GPU 與顯存負擔。 |
| `BLOOM_STRENGTH` | `0.20` | 大於等於 0；光暈強度，0 關閉。 |
| `BLOOM_RADIUS` | `0.40` | 0～1；多尺度光暈擴散範圍。 |
| `BLOOM_THRESHOLD` | `0.55` | 大於等於 0；HDR 亮部門檻，越低越容易產生光暈。 |

桌面視窗可拖曳旋轉、滾輪縮放；正面／斜側按鈕回到設定角度，勾選「折射格線」可觀察背景線條經過玻璃的偏移。地面只保留一層半透明的主柱色殘像，不重複投影玻璃前後反光或柱後拖尾：主柱沿 +Y 生長，倒影沿 +Z 朝前伸縮，兩者在世界座標中垂直 90°。每根倒影的實際長度等於柱高乘 `GLASS_FLOOR_LENGTH`；衰減與模糊另行控制。地面殘像使用真正的 alpha 混合，兩側、接地端與末端以距離漸層柔化，朝前逐漸淡出；原本主柱與垂直殘影不受影響。

`TRAIL_HOLD_SECONDS`、`TRAIL_RELEASE_SECONDS`、`TRAIL_OPACITY`、`TRAIL_FADE_POWER` 保留原本的保持、下降與漸層邏輯。殘影光幕只畫高於目前主柱的部分，讓柱身下方仍可透射背景；高處殘影可被玻璃折射取樣，地面殘像只跟隨目前主柱高度。其顯示亮度會補償曝光與色調映射，`GLASS_TRAIL_GAIN` 可進一步加強。

兩邊共用場景與材質程式，可比較相同設定下的外觀；仍採 Three.js 的畫面空間透射，沒有透明柱之間完整的多重折射或路徑追蹤間接照明。Bloom 不代表光真的照亮了附近物體。

`--renderer moderngl` 是保留的手寫材質比較模式；`--renderer cpu` 是早期簡化材質，不包含新的共用物理材質與地面倒影。`GLASS_OPACITY`、`GLASS_REFLECTION_*`、`GLASS_EDGE_*`、`GLASS_TOP_*` 僅用於 CPU；`BAR_GLOW_STRENGTH`／`BAR_GLOW_RADIUS_PX` 用於 CPU 或關閉玻璃時的舊式光暈。`BAR_GAP_PX` 不改變 Three.js 的立體柱間距（柱寬 0.67、中心距 0.84 場景單位）。
