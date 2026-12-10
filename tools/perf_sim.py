"""估算 bars 模式每幀送進 TFT 的像素量（電腦上執行，不需要硬體）。

用合成音樂（大鼓、低音、和弦、腳踏鈸）以每秒 62.5 幀驅動 bars 的計算與繪圖，統計：
  - 現行繪圖每幀 fillRect 寫入的像素數與呼叫次數
  - 每根柱子「第一個變色列到最後一個變色列」的範圍合計（dirty span 繪圖的寫入量）
  - 真正變色的像素數（理論下限）
  - 實作後的 dirty span 繪圖（pc/modes/bars/draw.py 的 DIRTY_SPAN=True）實際寫入量，並確認畫面和舊路徑逐像素相同
另外模擬 mode_b（組員的多層音浪），統計每幀寫入像素、繪圖呼叫次數與真正變色的像素。
並換算成 SPI 傳輸時間。換算假設 SPI 沒有空檔、每次 fillRect 額外 10 µs，只能當相對比較；
實機數字以韌體的除錯覆蓋層（見 docs/PERF_PLAN.md）為準。

    python tools/perf_sim.py
"""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402

from pc import config  # noqa: E402
from pc.audio import AudioWindow  # noqa: E402
from pc.gfx import Rgb565Canvas  # noqa: E402
from pc.modes.bars import draw as bars_draw  # noqa: E402
from pc.modes.bars import spec  # noqa: E402
from pc.modes.bars.compute import BarsMode  # noqa: E402
from pc.modes.mode_b import draw as mode_b_draw  # noqa: E402
from pc.modes.mode_b.compute import ModeB  # noqa: E402

RATE = 48000
FPS = 62.5
SECONDS = 20
CALL_OVERHEAD_S = 10e-6


def synthetic_music(seconds=SECONDS, rate=RATE, seed=1):
    rng = np.random.default_rng(seed)
    t = np.arange(seconds * rate) / rate
    kick = np.zeros_like(t)
    for start in np.arange(0, seconds, 0.5):
        m = (t >= start) & (t < start + 0.25)
        tt = t[m] - start
        kick[m] += np.sin(2 * np.pi * (50 + 80 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 12)
    bass_hz = np.resize(np.repeat([55, 73, 65, 49], rate * 2), len(t))
    bass = 0.4 * np.sin(2 * np.pi * np.cumsum(bass_hz) / rate)
    chord = sum(0.12 * np.sin(2 * np.pi * f * t) for f in (262, 330, 392, 523)) * (0.6 + 0.4 * np.sin(np.pi * t))
    hat = np.zeros_like(t)
    for start in np.arange(0.125, seconds, 0.25):
        m = (t >= start) & (t < start + 0.05)
        hat[m] += rng.standard_normal(m.sum()) * np.exp(-(t[m] - start) * 80) * 0.3
    return (0.3 * (kick + bass + chord + hat)).astype(np.float32)


class CountingCanvas(Rgb565Canvas):
    def __init__(self, np_):
        super().__init__(np_)
        self.px = self.calls = 0

    def fillRect(self, x, y, w, h, color):
        self.px += w * h
        self.calls += 1
        super().fillRect(x, y, w, h, color)


def mode_b_report(samples):
    """模擬 mode_b：寬 1 像素的呼叫很多，時間主要花在每次呼叫的固定開銷。"""
    canvas = CountingCanvas(np)
    view = mode_b_draw.View()
    mode_b_draw.begin(canvas, view)
    mode = ModeB(np, RATE, 1)
    window = AudioWindow(np, RATE, 1)
    hop = config.HOP_SIZE
    pos, now, dt = 0, 0.0, 1 / FPS
    prev = canvas.pixels.copy()
    rows = []
    while pos + hop < len(samples):
        now += dt
        while pos + hop <= now * RATE and pos + hop < len(samples):
            window.push(samples[pos:pos + hop, None])
            pos += hop
        mode.update(window, "new", dt)
        canvas.px = canvas.calls = 0
        mode_b_draw.draw(canvas, view, mode.payload())
        diff = canvas.pixels != prev
        prev = canvas.pixels.copy()
        rows.append((canvas.px, canvas.calls, int(diff.sum())))
    data = np.array(rows[60:])
    px, calls, changed = data[:, 0], data[:, 1], data[:, 2]
    print(f"mode_b：平均寫入 {px.mean():.0f} 像素、呼叫 {calls.mean():.0f} 次（p95 {np.percentile(calls, 95):.0f}），"
          f"真正變色 {changed.mean():.0f} 像素")
    for overhead_us in (5, 10):
        for mhz in (20, 40):
            ms = (px * 16 / (mhz * 1e6) + calls * overhead_us * 1e-6) * 1000
            print(f"    每次呼叫 {overhead_us} µs、{mhz} MHz：平均 {np.mean(ms):.1f} ms，p95 {np.percentile(ms, 95):.1f} ms")


def main():
    samples = synthetic_music()
    canvas = CountingCanvas(np)
    view = bars_draw.View()
    bars_draw.begin(canvas, view)
    span_canvas = CountingCanvas(np)  # 用實作後的 dirty span 路徑畫同一串 payload
    span_view = bars_draw.View()
    bars_draw.begin(span_canvas, span_view)
    mismatched = 0
    mode = BarsMode(np, RATE, 1)
    window = AudioWindow(np, RATE, 1)
    hop = config.HOP_SIZE
    pos, now, dt = 0, 0.0, 1 / FPS
    prev = canvas.pixels.copy()
    rows = []
    while pos + hop < len(samples):
        now += dt
        while pos + hop <= now * RATE and pos + hop < len(samples):
            window.push(samples[pos:pos + hop, None])
            pos += hop
        mode.update(window, "new", dt)
        canvas.px = canvas.calls = 0
        span_canvas.px = span_canvas.calls = 0
        payload = mode.payload()
        bars_draw.DIRTY_SPAN = False
        bars_draw.draw(canvas, view, payload)
        bars_draw.DIRTY_SPAN = True
        bars_draw.draw(span_canvas, span_view, payload)
        if not np.array_equal(canvas.pixels, span_canvas.pixels):
            mismatched += 1
        diff = canvas.pixels != prev
        prev = canvas.pixels.copy()
        span = 0
        for i in range(spec.BAND_COUNT):
            x = spec.bar_x(i)
            changed = np.where(diff[:, x:x + spec.BAR_W].any(axis=1))[0]
            if len(changed):
                span += (changed[-1] - changed[0] + 1) * spec.BAR_W
        rows.append((canvas.px, canvas.calls, span, int(diff.sum()), span_canvas.px, span_canvas.calls))
    data = np.array(rows[60:])  # 略過開頭一秒
    names = ("現行 fillRect 寫入", "dirty span 寫入", "真正變色（下限）")
    for name, col in zip(names, (0, 2, 3)):
        px = data[:, col]
        print(f"{name}：平均 {px.mean():.0f} 像素，p95 {np.percentile(px, 95):.0f}")
        for mhz in (4, 20, 40):
            calls = data[:, 1] if col == 0 else spec.BAND_COUNT
            ms = (px * 16 / (mhz * 1e6) + calls * CALL_OVERHEAD_S) * 1000
            print(f"    {mhz} MHz：平均 {np.mean(ms):.1f} ms，p95 {np.percentile(ms, 95):.1f} ms")
    px, calls = data[:, 4], data[:, 5]
    print(f"dirty span 實作寫入：平均 {px.mean():.0f} 像素，p95 {np.percentile(px, 95):.0f}，"
          f"呼叫 {calls.mean():.0f} 次；畫面和舊路徑不同的幀數：{mismatched}")
    for mhz in (4, 20, 40):
        ms = (px * 16 / (mhz * 1e6) + calls * CALL_OVERHEAD_S) * 1000
        print(f"    {mhz} MHz：平均 {np.mean(ms):.1f} ms，p95 {np.percentile(ms, 95):.1f} ms")
    mode_b_report(samples)


if __name__ == "__main__":
    main()
