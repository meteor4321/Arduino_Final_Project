"""模式 B 的計算（範本）：整體 RMS 音量，平滑後量化成 1 個位元組。"""

import math

from . import config as cfg
from . import spec


class ModeB:
    def __init__(self, np, rate, channels):
        self.np = np
        self.rms_db = cfg.LEVEL_MIN_DB
        self.level = cfg.LEVEL_MIN_DB

    def update(self, window, event, dt):
        """event：'new' 有新音訊、'hold' 暫時沒有新音訊、'silent' 已逾時視為靜音。"""
        np = self.np
        if event == "new":
            rms = float(np.sqrt(np.mean(np.square(window.samples))))
            self.rms_db = 20 * math.log10(rms) if rms > 0 else cfg.LEVEL_MIN_DB
        elif event == "silent":
            self.rms_db = cfg.LEVEL_MIN_DB
        target = max(self.rms_db, cfg.LEVEL_MIN_DB)
        tau = cfg.ATTACK_SECONDS if target > self.level else cfg.RELEASE_SECONDS
        self.level += (target - self.level) * (-math.expm1(-dt / tau))

    def payload(self):
        return spec.encode_payload(self.level)

    def status(self):
        return f"RMS {self.rms_db:.1f} dBFS"
