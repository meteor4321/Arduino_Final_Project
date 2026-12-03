"""音訊來源（兩種模式共用）：CABLE Output 擷取、測試音，以及最新 FFT_SIZE 個樣本的視窗。

模式不直接碰音訊裝置；主迴圈每幀把 AudioWindow 交給目前模式的 update()。
"""

from collections import deque

from . import config


def cable_inputs(sd):
    """列出名稱含 CABLE Output 的錄音裝置，WASAPI 排在前面。"""
    host_apis = sd.query_hostapis()
    devices = []
    for index, device in enumerate(sd.query_devices()):
        if device["max_input_channels"] and "cable output" in device["name"].casefold():
            host_api = host_apis[device["hostapi"]]["name"]
            devices.append((index, device, host_api))
    return sorted(devices, key=lambda entry: "wasapi" not in entry[2].casefold())


def input_format(sd, index, device):
    """優先 48 kHz 雙聲道，找出裝置可接受的取樣率與聲道數。"""
    max_channels = min(2, device["max_input_channels"])
    rates = dict.fromkeys((48000, device["default_samplerate"], 44100))
    last_error = None
    for channels in range(max_channels, 0, -1):
        for rate in rates:
            try:
                sd.check_input_settings(
                    device=index, channels=channels, dtype="float32", samplerate=rate
                )
            except sd.PortAudioError as error:
                last_error = error
                continue
            return rate, channels
    raise RuntimeError(f"找不到可用的取樣率與聲道設定。{last_error}")


class AudioWindow:
    """保存最新 FFT_SIZE 個樣本（形狀為 FFT_SIZE × 聲道數，float32）。"""

    def __init__(self, np, rate, channels):
        self.np = np
        self.rate = rate
        self.channels = channels
        self.samples = np.zeros((config.FFT_SIZE, channels), dtype=np.float32)

    def push(self, block):
        hop = len(block)
        self.samples[:-hop] = self.samples[hop:]
        self.samples[-hop:] = block

    def clear(self):
        self.samples.fill(0)


class CableSource:
    """從 CABLE Output 擷取；回呼把每批 HOP_SIZE 樣本放進佇列，由主迴圈取出。"""

    def __init__(self, sd, device_index=None):
        devices = cable_inputs(sd)
        if device_index is not None:
            devices = [entry for entry in devices if entry[0] == device_index]
        if not devices:
            raise RuntimeError("找不到符合的 CABLE Output。可執行 python tools/test_vb_cable.py --list 查看索引。")
        index, device, host_api = devices[0]
        self.rate, self.channels = input_format(sd, index, device)
        self.description = f"{device['name']}　｜　{host_api}　｜　{self.rate:g} Hz"
        self.blocks = deque(maxlen=8)
        self.stream = sd.InputStream(
            device=index, samplerate=self.rate, channels=self.channels, dtype="float32",
            blocksize=config.HOP_SIZE, callback=self._capture,
        )

    def _capture(self, indata, _frames, _time_info, _status):
        self.blocks.append(indata.copy())

    def __enter__(self):
        self.stream.__enter__()
        return self

    def __exit__(self, *exc):
        return self.stream.__exit__(*exc)

    def take_blocks(self, _now):
        blocks = []
        while self.blocks:
            blocks.append(self.blocks.popleft())
        return blocks


class ToneSource:
    """程式產生的正弦測試音，依實際經過時間產生對應數量的樣本批次。"""

    def __init__(self, np, hz, rate=48000):
        self.np = np
        self.hz = hz
        self.rate = rate
        self.channels = 1
        self.description = f"內建測試音　｜　{hz:g} Hz"
        self.phase = 0
        self.next_time = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def take_blocks(self, now):
        np = self.np
        hop_seconds = config.HOP_SIZE / self.rate
        if self.next_time is None:
            self.next_time = now
        blocks = []
        while self.next_time <= now and len(blocks) < 8:
            n = np.arange(config.HOP_SIZE) + self.phase
            block = config.TONE_AMPLITUDE * np.sin(2 * np.pi * self.hz * n / self.rate)
            blocks.append(block.astype(np.float32)[:, None])
            self.phase += config.HOP_SIZE
            self.next_time += hop_seconds
        if self.next_time <= now:  # 落後太多時直接追上，不累積延遲
            self.next_time = now + hop_seconds
        return blocks
