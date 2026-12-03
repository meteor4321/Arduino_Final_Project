"""從 Windows 的 VB-CABLE 錄音裝置讀取 PCM，檢查播放與暫停的電平。"""

import argparse
import math
import sys


SIGNAL_THRESHOLD_DBFS = -60.0


def cable_inputs(sd):
    host_apis = sd.query_hostapis()
    devices = []
    for index, device in enumerate(sd.query_devices()):
        if device["max_input_channels"] and "cable output" in device["name"].casefold():
            host_api = host_apis[device["hostapi"]]["name"]
            devices.append((index, device, host_api))
    return sorted(devices, key=lambda entry: "wasapi" not in entry[2].casefold())


def input_format(sd, index, device):
    max_channels = min(2, device["max_input_channels"])
    rates = dict.fromkeys((48000, device["default_samplerate"], 44100))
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


def dbfs(amplitude):
    return 20 * math.log10(amplitude) if amplitude > 0 else -math.inf


def measure(sd, np, index, rate, channels, seconds):
    frames_per_read = round(rate / 2)
    windows = active_windows = overflows = 0
    loudest_rms = -math.inf
    print("請先在 Windows 播放音樂，看到有訊號後暫停，觀察電平是否回落。按 Ctrl+C 可提前結束。")

    try:
        with sd.InputStream(
            device=index, samplerate=rate, channels=channels, dtype="float32"
        ) as stream:
            for _ in range(seconds * 2):
                samples, overflowed = stream.read(frames_per_read)
                rms = dbfs(float(np.sqrt(np.mean(np.square(samples), axis=0)).max()))
                peak = dbfs(float(np.abs(samples).max()))
                has_signal = rms >= SIGNAL_THRESHOLD_DBFS
                windows += 1
                active_windows += has_signal
                overflows += overflowed
                loudest_rms = max(loudest_rms, rms)
                status = "有訊號" if has_signal else "低於門檻"
                warning = "  擷取緩衝溢位" if overflowed else ""
                print(
                    f"{windows * frames_per_read / rate:5.1f} s  "
                    f"RMS {rms:6.1f} dBFS  峰值 {peak:6.1f} dBFS  {status}{warning}",
                    flush=True,
                )
    except KeyboardInterrupt:
        print("\n已結束測試。")

    if not windows:
        print("尚未讀到 PCM 樣本。")
        return 2

    print(f"\n共讀取 {windows * frames_per_read:,} 個音訊幀，緩衝溢位 {overflows} 次。")
    print(f"最高 RMS {loudest_rms:.1f} dBFS，{active_windows}/{windows} 段達到訊號門檻。")
    if active_windows:
        print("已讀到音訊訊號。請比對音樂暫停時，電平是否也跟著回落。")
        return 0

    print("已讀到 PCM，但電平低於訊號門檻。請確認 Windows 播放裝置與播放器輸出設為 CABLE Input。")
    return 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--list", action="store_true", help="列出 CABLE Output 的輸入索引")
    selection.add_argument("--device", type=int, help="指定 --list 顯示的輸入索引")
    parser.add_argument("--seconds", type=int, default=15, help="擷取秒數，預設 15 秒")
    args = parser.parse_args()
    if args.seconds < 1:
        parser.error("--seconds 至少要 1 秒")

    try:
        import sounddevice as sd
        import numpy as np
    except (ImportError, OSError) as error:
        print(f"無法載入音訊套件（{error}）。請執行 python -m pip install sounddevice numpy", file=sys.stderr)
        return 2

    try:
        devices = cable_inputs(sd)
        if not devices:
            raise RuntimeError("找不到 CABLE Output。請確認 Windows 已安裝 VB-CABLE 並啟用該錄音裝置。")
        if args.list:
            for index, device, host_api in devices:
                print(f"{index:3d}  {device['name']}  [{host_api}]")
            return 0
        if args.device is not None:
            devices = [entry for entry in devices if entry[0] == args.device]
            if not devices:
                raise RuntimeError("指定索引對應不到 CABLE Output，請用 --list 查看。")

        index, device, host_api = devices[0]
        rate, channels = input_format(sd, index, device)
        print(f"輸入 #{index}  {device['name']} [{host_api}]  {rate:g} Hz／{channels} 聲道／float32")
        print(f"訊號門檻為 {SIGNAL_THRESHOLD_DBFS:g} dBFS，RMS 取電平較高的聲道。")
        return measure(sd, np, index, rate, channels, args.seconds)
    except (RuntimeError, sd.PortAudioError) as error:
        print(f"測試無法進行（{error}）", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

