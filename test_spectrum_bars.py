"""用 16 根柱子預覽 CABLE Output 的即時頻譜。"""

import argparse
import colorsys
from collections import deque
from contextlib import nullcontext
import sys
import time
import tkinter as tk

from test_vb_cable import cable_inputs, input_format


# 頻譜分析：Hz 是頻率，數值越低代表越低沉的聲音。
FFT_SIZE = 4096  # 每次取樣數；越大越能分辨相近頻率，但延遲高。
HOP_SIZE = 512  # 每批新音訊的取樣數；越小更新越密。需介於 1 和 FFT_SIZE 之間。
BAND_COUNT = 16  # 柱子數量；需同步修改 spectrum_gpu.py。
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

# 柱子外觀與光暈。
BAR_GAP_PX = 2  # 相鄰柱子間隙（像素，>= 0）
BAR_GLOW_STRENGTH = 0.85  # 一般柱子的光暈強度（0～1）
BAR_GLOW_RADIUS_PX = 14  # 光暈延伸半徑（像素，>= 0）
BAR_BOTTOM_BRIGHTNESS = 0.78  # 主柱底部亮度（0～1）；1 關閉垂直明暗，越小底部越暗。
BAR_SIDE_SHADE = 0.08  # 主柱兩側壓暗幅度（0～1）；0 關閉，越大厚度感越強。
BAR_TOP_HIGHLIGHT_PX = 2.0  # 頂緣高光向下延伸的像素數（>= 0）；0 關閉。
BAR_TOP_HIGHLIGHT_STRENGTH = 0.22  # 頂緣混入白色的比例（0～1）；越大越亮。

# 柱子下降後留下的彩色殘影。
TRAIL_HOLD_SECONDS = 0.3  # 殘影的原高度停留時間（秒，>= 0）
TRAIL_RELEASE_SECONDS = 1  # 停留結束後的下降時間常數（秒，> 0）；越大殘影下降越慢。
TRAIL_OPACITY = 0.65  # 殘影最大不透明度（0～1）；0 看不見，1 最濃。
TRAIL_FADE_POWER = 0.7  # 殘影垂直漸層的次方（> 0）；越大上半部越透明，越小整段越明顯。

# 顏色使用 (紅, 綠, 藍)，每個通道介於 0～255；0x10 等寫法是十六進位。
BACKGROUND_RGB = (0x10, 0x18, 0x20)  # 圖表背景色；三個通道一起調大會更亮。
PEAK_RGB = (255, 255, 255)  # 峰值目標色；主柱變白時仍保留底部及兩側的明暗。
# 各柱由低頻紅色 → 橙、黃、綠、青、藍 → 高頻紫色。
# 下方 HSV 的 0.78 是終點色相（0～1），0.8 是飽和度（越小越灰），0.95 是亮度（越小越暗）。
BAR_COLORS = tuple(
    tuple(round(channel * 255) for channel in colorsys.hsv_to_rgb(
        (index / max(1, BAND_COUNT - 1)) * 0.78, 0.8, 0.95
    ))
    for index in range(BAND_COUNT)
)


def render_spectrum(np, width, height, levels, trails, highlights):
    """以 RGB 緩衝區進行真正的 alpha 混色，再交給 Tk 顯示。"""
    # 色彩通道分開存放，讓混色運算處理連續的像素記憶體。
    frame = np.empty((3, height, width), dtype=np.float32)
    frame[:] = np.asarray(BACKGROUND_RGB, dtype=np.float32)[:, None, None]
    left = 18
    bottom = height - 28
    chart_height = max(0, bottom - 12)
    slot = max(0, (width - left * 2) / BAND_COUNT)
    if slot <= 0 or chart_height <= 0:
        return frame.transpose(1, 2, 0).astype(np.uint8, order="C")
    fractions = np.clip((levels - MIN_DB) / (MAX_DB - MIN_DB), 0, 1)
    inset = min(BAR_GAP_PX / 2, slot / 4)

    def composite(region, color, alpha):
        region += (np.asarray(color, dtype=np.float32)[:, None, None] - region) * alpha[None, ...]

    # 先畫所有光暈，再疊殘影；使用距離衰減讓角落自然圓滑。
    for index, fraction in enumerate(fractions):
        if fraction <= 0:
            continue
        x1 = left + slot * index + inset
        x2 = left + slot * (index + 1) - inset
        top = bottom - fraction * MAX_HEIGHT_RATIO * chart_height
        radius = BAR_GLOW_RADIUS_PX
        if radius <= 0:
            continue
        xa, xb = max(0, int(x1 - radius)), min(width, int(x2 + radius) + 1)
        ya, yb = max(0, int(top - radius)), min(height, bottom)
        # 一維座標廣播，避免每柱建立完整的雙精度座標網格。
        yy = np.arange(ya, yb, dtype=np.float32)[:, None] + 0.5
        xx = np.arange(xa, xb, dtype=np.float32)[None, :] + 0.5
        dx = np.maximum(np.maximum(x1 - xx, xx - x2), 0)
        dy = np.maximum(top - yy, 0)
        distance = np.hypot(dx, dy)
        glow = highlights[index]
        color = np.array(BAR_COLORS[index]) * (1 - glow) + np.array(PEAK_RGB) * glow
        strength = BAR_GLOW_STRENGTH + (1 - BAR_GLOW_STRENGTH) * glow
        # 在外緣連續降至零，避免可見的矩形裁切邊界。
        alpha = 0.65 * strength * np.exp(-3 * (distance / radius) ** 2)
        alpha *= np.clip(1 - distance / radius, 0, 1)
        # 主柱內部最後會被完全覆蓋，光暈只需混合頂端與左右邊緣。
        cut = max(ya, min(yb, round(top)))
        lx = max(xa, min(xb, round(x1)))
        rx = max(xa, min(xb, round(x2)))
        composite(frame[:, ya:cut, xa:xb], color, alpha[:cut - ya])
        composite(frame[:, cut:yb, xa:lx], color, alpha[cut - ya:, :lx - xa])
        composite(frame[:, cut:yb, rx:xb], color, alpha[cut - ya:, rx - xa:])

    for index, trail in enumerate(trails):
        trail_height = trail * MAX_HEIGHT_RATIO * chart_height
        if trail_height < 1:
            continue
        top = bottom - trail_height
        x1 = left + slot * index + inset
        x2 = left + slot * (index + 1) - inset
        xa, xb = max(0, int(x1)), min(width, int(x2) + 1)
        bar_top = round(bottom - fractions[index] * MAX_HEIGHT_RATIO * chart_height)
        # 主柱完全不透明，不必計算它最後會蓋住的殘影像素。
        ya, yb = max(0, int(top)), min(height, bottom, max(0, bar_top))
        if ya >= yb:
            continue
        yy = np.arange(ya, yb, dtype=np.float32)[:, None] + 0.5
        xx = np.arange(xa, xb, dtype=np.float32)[None, :] + 0.5
        progress = np.clip((yy - top) / trail_height, 0, 1)
        edge = np.clip(np.minimum(xx - x1, x2 - xx) / 2, 0, 1)
        alpha = TRAIL_OPACITY * progress ** TRAIL_FADE_POWER * edge
        composite(frame[:, ya:yb, xa:xb], BAR_COLORS[index], alpha)

    for index, fraction in enumerate(fractions):
        if fraction <= 0:
            continue
        xa = max(0, round(left + slot * index + inset))
        xb = min(width, round(left + slot * (index + 1) - inset))
        ya = max(0, round(bottom - fraction * MAX_HEIGHT_RATIO * chart_height))
        if ya >= bottom or xa >= xb:
            continue
        glow = highlights[index]
        base = np.asarray(BAR_COLORS[index], dtype=np.float32) * (1 - glow)
        base += np.asarray(PEAK_RGB, dtype=np.float32) * glow
        # 一維橫／縱座標廣播；不用逐像素 Python 迴圈或完整座標網格。
        depth = (np.arange(bottom - ya, dtype=np.float32)[:, None] + 0.5)
        vertical = np.clip(depth / (bottom - ya), 0, 1)
        across = (np.arange(xb - xa, dtype=np.float32)[None, :] + 0.5) / (xb - xa)
        side = 2 * across - 1
        brightness = (1 - (1 - BAR_BOTTOM_BRIGHTNESS) * vertical) * (
            1 - BAR_SIDE_SHADE * side * side
        )
        region = frame[:, ya:bottom, xa:xb]
        np.multiply(base[:, None, None], brightness[None, ...], out=region)
        if BAR_TOP_HIGHLIGHT_PX > 0:
            rim = BAR_TOP_HIGHLIGHT_STRENGTH * np.clip(
                1 - depth / BAR_TOP_HIGHLIGHT_PX, 0, 1
            )
            region += (255 - region) * rim[None, ...]
    np.rint(frame, out=frame)
    np.clip(frame, 0, 255, out=frame)
    return frame.transpose(1, 2, 0).astype(np.uint8, order="C")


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


def show_chart(root, spectrum, source, blocks, tone_levels):
    root.title("16 柱頻譜測試")
    root.geometry("860x400")
    root.minsize(680, 290)
    root.configure(bg="#101820")
    tk.Label(
        root, text=source, anchor="w", bg="#101820", fg="#e3edf5", padx=16, pady=10
    ).pack(fill="x")
    canvas = tk.Canvas(root, bg="#101820", highlightthickness=0)
    canvas.pack(fill="both", expand=True)
    footer = tk.Label(root, anchor="w", bg="#101820", fg="#a8bbca", padx=16, pady=8)
    footer.pack(fill="x")

    levels = spectrum.silence if tone_levels is None else tone_levels
    smoother = DisplaySmoother(spectrum.np, levels)
    smoother.update(levels, 0.0)
    last_block = time.monotonic()
    last_update = last_block
    image_item = canvas.create_image(0, 0, anchor="nw")
    chart_image = None
    labels = [
        canvas.create_text(0, 0, text=frequency_label((low * high) ** 0.5), fill="#a8bbca")
        for low, high in zip(spectrum.edges[:-1], spectrum.edges[1:])
    ]
    baseline = canvas.create_line(0, 0, 0, 0, fill="#334858")

    def draw():
        nonlocal chart_image
        width, canvas_height = max(1, canvas.winfo_width()), max(1, canvas.winfo_height())
        pixels = render_spectrum(
            spectrum.np, width, canvas_height,
            smoother.levels, smoother.trails, smoother.highlights,
        )
        # PPM 可由 Tk 直接載入；保留參照，避免影像被垃圾回收。
        ppm = f"P6\n{width} {canvas_height}\n255\n".encode("ascii") + pixels.tobytes()
        if chart_image is None:
            chart_image = tk.PhotoImage(master=canvas, data=ppm, format="PPM")
            canvas.itemconfigure(image_item, image=chart_image)
        else:
            chart_image.configure(data=ppm, format="PPM")
        left = 18
        bottom = canvas_height - 28
        slot = (width - left * 2) / BAND_COUNT
        strongest = smoother.peak
        has_signal = strongest is not None
        canvas.coords(baseline, left, bottom, left + slot * BAND_COUNT, bottom)
        for index, label in enumerate(labels):
            canvas.coords(label, left + slot * (index + 0.5), bottom + 13)

        status = "目前無明顯訊號"
        if has_signal:
            low, high = spectrum.edges[strongest:strongest + 2]
            status = f"最強頻帶 #{strongest + 1}　{low:.0f}–{high:.0f} Hz"
        footer.configure(text=f"{status}　｜　橫軸為頻帶中心（Hz）")

    def update():
        nonlocal levels, last_block, last_update
        pending = len(blocks)
        now = time.monotonic()
        if pending:
            for _ in range(pending):
                levels = spectrum.push(blocks.popleft())
            last_block = now
        elif tone_levels is None and levels is not spectrum.silence and now - last_block > 0.25:
            spectrum.samples.fill(0)
            levels = spectrum.silence
        smoother.update(levels, max(0.0, now - last_update))
        last_update = now
        draw()
        draw_ms = round((time.monotonic() - now) * 1000)
        root.after(max(1, REFRESH_MS - draw_ms), update)

    canvas.bind("<Configure>", lambda event: draw())
    root.after(REFRESH_MS, update)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--tone", type=float, nargs="?", const=1000,
        help="用程式產生的測試音畫頻譜，預設 1000 Hz",
    )
    mode.add_argument("--device", type=int, help="指定 CABLE Output 的輸入索引")
    parser.add_argument("--renderer", choices=("gpu", "cpu"), default="gpu",
                        help="預覽繪圖方式，預設 gpu；cpu 使用 Tkinter")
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
            if args.renderer == "gpu":
                try:
                    from spectrum_gpu import show_gpu_chart
                    show_gpu_chart(spectrum, source, blocks, tone_levels, sys.modules[__name__])
                except (ImportError, OSError, RuntimeError) as error:
                    raise RuntimeError(
                        f"GPU 預覽失敗：{error}。請安裝 requirements-preview.txt 中的套件；"
                        "亦可加 --renderer cpu 使用 CPU 預覽。"
                    ) from error
            else:
                root = tk.Tk()
                show_chart(root, spectrum, source, blocks, tone_levels)
                root.mainloop()
    except preview_errors as error:
        print(f"無法啟動頻譜預覽（{error}）", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
