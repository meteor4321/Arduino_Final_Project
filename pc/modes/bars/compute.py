"""柱狀頻譜模式（bars）的計算：FFT → 16 頻帶 → 平滑、峰值漸白、殘影。

Spectrum、DisplaySmoother、frequency_label 是原本 test_spectrum_bars.py 的計算核心，
數學內容沒有更動；BarsMode 把它們接上共用的模式介面（見 docs/DEVELOPMENT.md）。
"""

from . import spec
from .config import *  # noqa: F401,F403  計算核心直接使用模式參數名稱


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
        hop = len(block)  # 依實際區塊長度移動，電腦端用 --hop 改 HOP_SIZE 時也正確
        self.samples[:-hop] = self.samples[hop:]
        self.samples[-hop:] = block
        return self.levels(self.samples)


def frequency_label(hz):
    return f"{hz / 1000:.1f}k" if hz >= 1000 else f"{hz:.0f}"


class BarsMode:
    """模式介面：update() 每幀呼叫一次，payload() 回傳要送給 ESP32 的資料。"""

    def __init__(self, np, rate, channels):
        self.np = np
        self.spectrum = Spectrum(np, rate, channels)
        self.levels = self.spectrum.silence
        self.smoother = DisplaySmoother(np, self.levels)
        self.smoother.update(self.levels, 0.0)

    def update(self, window, event, dt):
        """event：'new' 有新音訊、'hold' 暫時沒有新音訊、'silent' 已逾時視為靜音。"""
        if event == "new":
            self.levels = self.spectrum.levels(window.samples)
        elif event == "silent":
            self.levels = self.spectrum.silence
        self.smoother.update(self.levels, dt)

    def payload(self):
        return spec.encode_payload(self.smoother)

    def status(self):
        peak = self.smoother.peak
        if peak is None:
            return "目前無明顯訊號"
        low, high = self.spectrum.edges[peak:peak + 2]
        return f"最強頻帶 #{peak + 1}  {low:.0f}–{high:.0f} Hz"
