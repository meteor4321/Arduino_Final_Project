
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

        # 1. 分析最新音訊
        if event == "new":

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

                # 2. 計算低、中、高頻能量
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

                        # 非線性增益
                        self.target[k] = np.clip(
                            1.0 - np.exp(
                                -energy * cfg.GAIN * 3.0
                            ),
                            0.0,
                            1.0
                        )

                    else:
                        self.target[k] = 0.0

            else:
                self.target.fill(0.0)

        elif event == "silent":

            self.target.fill(0.0)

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

    def payload(self):

        return spec.encode_payload(
            self.waves
        )

    def status(self):

        bass, mid, treble = self.levels

        return (
            f"BASS {bass:.2f} | "
            f"MID {mid:.2f} | "
            f"HIGH {treble:.2f}"
        )
