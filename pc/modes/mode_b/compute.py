
"""Mode B：多層流動音浪計算。"""

import math

from . import config as cfg
from . import spec


class ModeB:

    def __init__(self, np, rate, channels):

        self.np = np
        self.rate = rate
        self.channels = channels

        # 三個頻段的即時能量
        self.target = np.zeros(cfg.LAYERS)

        # 平滑後的頻段能量
        self.levels = np.zeros(cfg.LAYERS)

        # 自動增益：各頻段最近的最大、最小音量（dB）
        self.db_high = None
        self.db_low = None

        # 節拍偵測：低頻近期平均（dB）、距離上次節拍的時間、節拍效果強度
        self.bass_average = None
        self.since_beat = 0.0
        self.beat = 0.0

        # 距離上一次分析音訊經過的時間
        self.since_analysis = 0.0

        # 動畫相位
        self.phase = 0.0

        # 三層音浪的取樣位置
        self.x = np.linspace(
            0.0,
            1.0,
            cfg.POINT_COUNT
        )

        # 左右兩端逐漸收束
        self.envelope = np.sin(
            np.pi * self.x
        ) ** 0.8

        # 波形資料
        self.waves = np.zeros(
            (cfg.LAYERS, cfg.POINT_COUNT)
        )

    def update(self, window, event, dt):

        np = self.np
        dt = max(0.0, min(float(dt), 0.1))

        self.since_analysis += dt
        self.since_beat += dt

        # 1. 分析最新音訊
        if event == "new":

            analysis_dt = min(self.since_analysis, 0.1)
            self.since_analysis = 0.0

            samples = np.asarray(
                window.samples,
                dtype=np.float32
            )

            if samples.ndim > 1:
                samples = np.mean(samples, axis=1)

            n = len(samples)

            if n > 1:

                # 移除直流分量
                samples = samples - np.mean(samples)

                # Hann Window
                hann = np.hanning(n)

                # FFT 頻譜
                spectrum = np.fft.rfft(
                    samples * hann
                )

                power = np.abs(spectrum) ** 2

                freqs = np.fft.rfftfreq(
                    n,
                    d=1.0 / self.rate
                )

                # 頻譜能量正規化
                norm = n * np.sum(hann ** 2)

                # 2. 計算低、中、高頻能量（dB）
                db = np.full(cfg.LAYERS, -120.0)

                for k, (low, high) in enumerate(
                    cfg.BANDS_HZ
                ):

                    mask = (
                        (freqs >= low)
                        & (freqs < high)
                    )

                    if np.any(mask) and norm > 0:

                        energy = float(
                            np.sqrt(
                                2.0
                                * np.sum(power[mask])
                                / norm
                            )
                        )

                        db[k] = 20.0 * math.log10(
                            max(energy, 1e-6)
                        )

                self.auto_gain(db, analysis_dt)
                self.detect_beat(db[0], analysis_dt)

            else:
                self.target.fill(0.0)

        elif event == "silent":

            self.target.fill(0.0)

        # 節拍效果逐漸回落
        self.beat *= math.exp(
            -dt / cfg.BEAT_DECAY_SECONDS
        )

        # 3. Attack / Release 平滑
        for k in range(cfg.LAYERS):

            tau = (
                cfg.ATTACK_SECONDS
                if self.target[k] > self.levels[k]
                else cfg.RELEASE_SECONDS
            )

            alpha = 1.0 - math.exp(-dt / tau)

            self.levels[k] += alpha * (
                self.target[k] - self.levels[k]
            )

        bass, mid, treble = self.levels

        # 4. 音樂控制動畫速度
        speed = (
            cfg.BASE_SPEED
            + cfg.SPEED_GAIN * (
                0.5 * bass
                + 0.3 * mid
                + 0.2 * treble
            )
            + cfg.BEAT_SPEED_GAIN * self.beat
        )

        self.phase = (
            self.phase + speed * dt
        ) % (4.0 * np.pi)

        # 5. 產生三層流動音浪
        for k in range(cfg.LAYERS):

            level = self.levels[k]

            amplitude = (
                cfg.BASE_AMPLITUDE
                + cfg.MAX_AMPLITUDE * level
            ) * (
                1.0
                + cfg.BEAT_AMPLITUDE_GAIN * self.beat
            )

            frequency = (
                1.5 + 0.5 * k
            )

            p = (
                self.phase
                + k * 1.4
            )

            wave = (
                0.75 * np.sin(
                    2.0 * np.pi
                    * frequency * self.x + p
                )
                + 0.25 * np.sin(
                    4.0 * np.pi * self.x
                    - p * 0.5 + k
                )
            )

            # 兩端收束，中心起伏
            wave *= self.envelope

            # 正規化為 -1 到 1
            self.waves[k] = np.clip(
                wave * amplitude
                / cfg.AMPLITUDE,
                -1.0,
                1.0
            )

    def auto_gain(self, db, dt):

        np = self.np

        if self.db_high is None:
            self.db_high = db.copy()
            self.db_low = db.copy()

        step = cfg.AGC_ADAPT_DB_PER_S * dt

        for k in range(cfg.LAYERS):

            # 無聲時不更新範圍，避免把雜訊放大成滿格
            if db[k] < cfg.SILENCE_DB:
                self.target[k] = 0.0
                continue

            # 最大音量立即跟上，之後慢慢下降；最小音量反之
            self.db_high[k] = max(
                db[k],
                self.db_high[k] - step
            )

            self.db_low[k] = min(
                db[k],
                self.db_low[k] + step
            )

            span = max(
                self.db_high[k] - self.db_low[k],
                cfg.AGC_MIN_SPAN_DB
            )

            self.target[k] = np.clip(
                (db[k] - (self.db_high[k] - span))
                / span,
                0.0,
                1.0
            )

    def detect_beat(self, bass_db, dt):

        if bass_db < cfg.SILENCE_DB:
            return

        if self.bass_average is None:
            self.bass_average = bass_db
            return

        if (
            bass_db - self.bass_average
            > cfg.BEAT_RISE_DB
            and self.since_beat
            > cfg.BEAT_COOLDOWN_SECONDS
        ):
            self.beat = 1.0
            self.since_beat = 0.0

        alpha = 1.0 - math.exp(
            -dt / cfg.BEAT_AVERAGE_SECONDS
        )

        self.bass_average += alpha * (
            bass_db - self.bass_average
        )

    def payload(self):

        return spec.encode_payload(
            self.waves
        )

    def status(self):

        bass, mid, treble = self.levels

        return (
            f"BASS {bass:.2f} | "
            f"MID {mid:.2f} | "
            f"HIGH {treble:.2f} | "
            f"BEAT {'●' if self.beat > 0.5 else '○'}"
        )
