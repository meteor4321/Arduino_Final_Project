"""16 頻帶頻譜：擷取 CABLE Output、計算頻譜，並以 TFT 忠實預覽顯示。"""

import argparse
import colorsys
from collections import deque
from contextlib import nullcontext
import sys
import tkinter as tk

from test_vb_cable import cable_inputs, input_format


# 頻譜分析：Hz 是頻率，數值越低代表越低沉的聲音。
FFT_SIZE = 4096  # 每次取樣數；越大越能分辨相近頻率，但延遲高。
HOP_SIZE = 512  # 每批新音訊的取樣數；越小更新越密。需介於 1 和 FFT_SIZE 之間。
BAND_COUNT = 16  # 柱子數量；修改後執行 python tft_spec.py 更新韌體標頭檔。
BASS_EDGES_HZ = (25, 60, 100, 160, 320)  # 低頻各柱的分界（Hz），必須遞增；5 個分界產生 4 根柱。
MIN_HZ = BASS_EDGES_HZ[0]  # 最低顯示頻率，也是測試音下限；由低頻第一個分界決定。
MAX_HZ = 16000  # 最高分析頻率（Hz）；其餘柱子從最後一個低頻分界到此值按對數分配，實際不超過取樣率的一半。

# 柱高與更新速度。
MIN_DB = -55  # 柱高為零的音量門檻（dB）；調得更負可顯示更小的聲音。
MAX_DB = -30  # 柱高滿格的音量（dB）；調得更負會更容易滿格，須大於 MIN_DB。
MAX_HEIGHT_RATIO = 0.95  # 滿格柱高占圖表高度的比例（0～1）；越大柱子越高。
REFRESH_MS = 16  # 畫面更新間隔（毫秒）；16 約為 60 fps，越小負擔越高，需大於 0。
ATTACK_SECONDS = 0.02  # 柱子升高的平滑時間常數（秒）；越小上升越快，需大於 0。
RELEASE_SECONDS = 0.16  # 柱子降低的平滑時間常數（秒）；越大下降越慢，需大於 0。

# 峰值亮色：時間常數約經過 3 倍時間後完成 95% 的漸變；需大於 0。
PEAK_ATTACK_SECONDS = 0.06  # 新峰值漸白時間（秒）；
PEAK_FADE_SECONDS = 0.3  # 舊峰值恢復原色的時間（秒）；越大顏色保留越久。

# 柱子外觀。
BAR_GAP_PX = 2  # 相鄰柱子間隙（像素，>= 0）

# 柱子下降後留下的彩色殘影。
TRAIL_HOLD_SECONDS = 0.3  # 殘影的原高度停留時間（秒，>= 0）
TRAIL_RELEASE_SECONDS = 1  # 停留結束後的下降時間常數（秒，> 0）；越大殘影下降越慢。
TRAIL_OPACITY = 0.65  # 殘影最大不透明度（0～1）；0 看不見，1 最濃。
TRAIL_FADE_POWER = 0.7  # 殘影垂直漸層的次方（> 0）；越大上半部越透明，越小整段越明顯。

# 顏色使用 (紅, 綠, 藍)，每個通道介於 0～255；0x10 等寫法是十六進位。
BACKGROUND_RGB = (0x03, 0x06, 0x09)  # 暗色圖表背景；三個通道一起調大會更亮。
PEAK_RGB = (255, 255, 255)  # 峰值目標色；最強頻帶的柱子會從原色漸變到這個顏色。
# 各柱由低頻紅色 → 橙、黃、綠、青、藍 → 高頻紫色。
# 下方 HSV 的 0.78 是終點色相（0～1），0.8 是飽和度（越小越灰），0.95 是亮度（越小越暗）。
BAR_COLORS = tuple(
    tuple(round(channel * 255) for channel in colorsys.hsv_to_rgb(
        (index / max(1, BAND_COUNT - 1)) * 0.78, 0.8, 0.95
    ))
    for index in range(BAND_COUNT)
)


class DisplaySmoother:
    """平滑柱高；最強頻帶快速漸白，舊峰值的亮色逐漸褪去。"""

    def __init__(self, np, initial_levels):
        self.np = np
        self.levels = np.maximum(initial_levels, MIN_DB).astype(float)
        self.trails = np.clip((self.levels - MIN_DB) / (MAX_DB - MIN_DB), 0, 1)
        self.trail_hold = np.where(self.trails > 0, TRAIL_HOLD_SECONDS, 0.0)
        self.peak = None
        self.highlights = np.zeros_like(self.levels)

    def update(self, target, elapsed):
        np = self.np
        target = np.maximum(target, MIN_DB)
        tau = np.where(target > self.levels, ATTACK_SECONDS, RELEASE_SECONDS)
        # 使用實際經過時間，避免更新率不同時改變平滑速度。
        self.levels += (target - self.levels) * (-np.expm1(-elapsed / tau))
        # 殘影先短暫保留高度，再緩慢回落，讓主柱下降時露出更長的軌跡。
        fractions = np.clip((self.levels - MIN_DB) / (MAX_DB - MIN_DB), 0, 1)
        decay_elapsed = np.maximum(0, elapsed - self.trail_hold)
        self.trail_hold = np.maximum(0, self.trail_hold - elapsed)
        self.trails = np.maximum(
            fractions, self.trails * np.exp(-decay_elapsed / TRAIL_RELEASE_SECONDS)
        )
        refreshed = (fractions >= self.trails) & (fractions > 0)
        self.trail_hold[refreshed] = TRAIL_HOLD_SECONDS
        # 峰值直接跟隨最新頻譜，不受柱高平滑的延遲影響。
        strongest = int(target.argmax())
        self.peak = strongest if target[strongest] > MIN_DB else None
        highlight_targets = np.zeros_like(self.highlights)
        if self.peak is not None:
            highlight_targets[self.peak] = 1.0
        highlight_tau = np.where(
            highlight_targets > self.highlights, PEAK_ATTACK_SECONDS, PEAK_FADE_SECONDS
        )
        self.highlights += (highlight_targets - self.highlights) * (
            -np.expm1(-elapsed / highlight_tau)
        )


class Spectrum:
    def __init__(self, np, rate, channels):
        self.np = np
        self.samples = np.zeros((FFT_SIZE, channels), dtype=np.float32)
        self.window = np.hanning(FFT_SIZE).astype(np.float32)
        self.power_scale = 2 / (FFT_SIZE * np.sum(self.window ** 2))
        upper_band_count = BAND_COUNT - (len(BASS_EDGES_HZ) - 1)
        upper_edges = np.geomspace(
            BASS_EDGES_HZ[-1], min(MAX_HZ, rate / 2), upper_band_count + 1
        )
        self.edges = np.concatenate((BASS_EDGES_HZ[:-1], upper_edges))
        frequencies = np.fft.rfftfreq(FFT_SIZE, d=1 / rate)
        bins = np.searchsorted(frequencies, self.edges)
        self.bands = [slice(start, stop) for start, stop in zip(bins[:-1], bins[1:])]
        self.silence = np.full(BAND_COUNT, MIN_DB)

    def levels(self, samples):
        np = self.np
        fft = np.fft.rfft(samples * self.window[:, None], axis=0)
        power = np.mean(np.abs(fft) ** 2, axis=1) * self.power_scale
        band_power = np.array([power[band].sum() for band in self.bands])
        return 10 * np.log10(np.maximum(band_power, 1e-12))

    def push(self, block):
        self.samples[:-HOP_SIZE] = self.samples[HOP_SIZE:]
        self.samples[-HOP_SIZE:] = block
        return self.levels(self.samples)


def frequency_label(hz):
    return f"{hz / 1000:.1f}k" if hz >= 1000 else f"{hz:.0f}"



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--tone", type=float, nargs="?", const=1000,
        help="用程式產生的測試音畫頻譜，預設 1000 Hz",
    )
    mode.add_argument("--device", type=int, help="指定 CABLE Output 的輸入索引")
    parser.add_argument("--scale", type=int, default=3, choices=range(1, 7), metavar="1-6",
                        help="TFT 畫面整數放大倍率，預設 3（320×240 → 960×720）")
    parser.add_argument("--serial", metavar="COM埠",
                        help="同時把封包送到 ESP32，例如 COM5；需要 pyserial")
    args = parser.parse_args()
    if args.tone is not None and not MIN_HZ <= args.tone < MAX_HZ:
        parser.error(f"測試頻率需介於 {MIN_HZ} Hz（含）和 {MAX_HZ} Hz（不含）")

    sd = None
    preview_errors = (RuntimeError, tk.TclError)
    try:
        import numpy as np
        if args.tone is None:
            import sounddevice as sd
            preview_errors += (sd.PortAudioError,)
    except (ImportError, OSError) as error:
        print(f"無法載入音訊套件（{error}）。請安裝 numpy 和 sounddevice。", file=sys.stderr)
        return 2

    blocks = deque(maxlen=8)
    stream = nullcontext()
    try:
        if sd is not None:
            devices = cable_inputs(sd)
            if args.device is not None:
                devices = [entry for entry in devices if entry[0] == args.device]
            if not devices:
                raise RuntimeError("找不到符合的 CABLE Output。可執行 test_vb_cable.py --list 查看索引。")
            index, device, host_api = devices[0]
            rate, channels = input_format(sd, index, device)
            source = f"{device['name']}　｜　{host_api}　｜　{rate:g} Hz"

            def capture(indata, _frames, _time_info, _status):
                blocks.append(indata.copy())

            stream = sd.InputStream(
                device=index, samplerate=rate, channels=channels, dtype="float32",
                blocksize=HOP_SIZE, callback=capture,
            )
        else:
            rate, channels = 48000, 1
            source = f"內建測試音　｜　{args.tone:g} Hz"

        spectrum = Spectrum(np, rate, channels)
        tone_levels = None
        if args.tone is not None:
            phase = np.arange(FFT_SIZE) * (2 * np.pi * args.tone / rate)
            samples = (0.1 * np.sin(phase))[:, None]
            tone_levels = spectrum.levels(samples)

        with stream:
            from tft_preview import show_tft_preview
            show_tft_preview(spectrum, source, blocks, tone_levels, sys.modules[__name__],
                             scale=args.scale, serial_port=args.serial)
    except preview_errors as error:
        print(f"無法啟動頻譜預覽（{error}）", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
