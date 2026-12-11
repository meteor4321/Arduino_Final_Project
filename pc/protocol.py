"""電腦 ↔ ESP32 序列埠封包（兩種模式共用的外框）。

電腦 → ESP32（每幀一個）：
    A5 5A | mode | seq | len | payload[len] | crc8(mode, seq, len, payload)
ESP32 → 電腦（開機、按下按鈕、以及每秒一次）：
    A5 5B | mode | crc8(mode)
電腦 → ESP32（加 --debug 時每秒一個）：除錯控制
    A5 5C | flags | crc8(flags)        flags bit0＝顯示除錯覆蓋層

payload 的內容由各模式自行定義（pc/modes/<模式>/spec.py 的 PAYLOAD_SIZE 與編碼）。
韌體對應實作在 firmware/src/protocol.h，兩邊的常數由 python -m pc.gen_headers 同步。
"""

SYNC0 = 0xA5
SYNC_FRAME = 0x5A
SYNC_REPORT = 0x5B
SYNC_DEBUG = 0x5C
HEADER_SIZE = 5  # 同步碼 2 + mode + seq + len
MAX_PAYLOAD = 200
REPORT_SIZE = 4
DEBUG_SIZE = 4  # 同步碼 2 + flags + crc
DEBUG_OVERLAY = 0x01  # 除錯控制 flags：顯示除錯覆蓋層


def crc8(data):
    """CRC-8（多項式 0x07，初值 0），韌體使用相同演算法。"""
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


def encode_frame(mode, seq, payload):
    payload = bytes(payload)
    if len(payload) > MAX_PAYLOAD:
        raise ValueError(f"payload 最多 {MAX_PAYLOAD} 位元組，收到 {len(payload)}")
    body = bytes([mode & 0xFF, seq & 0xFF, len(payload)]) + payload
    return bytes([SYNC0, SYNC_FRAME]) + body + bytes([crc8(body)])


def encode_report(mode):
    return bytes([SYNC0, SYNC_REPORT, mode & 0xFF, crc8([mode & 0xFF])])


def encode_debug(flags):
    return bytes([SYNC0, SYNC_DEBUG, flags & 0xFF, crc8([flags & 0xFF])])


class FrameReader:
    """逐位元組解析電腦送出的幀，與韌體 FrameReader 相同的狀態機。

    feed() 收到 CRC 正確的完整幀時回傳 (mode, seq, payload)，否則回傳 None。
    同一個位元組流裡的除錯控制封包（A5 5C）也在這裡解析：CRC 正確時更新 debug_flags、
    debug_count 加 1，不會影響畫面幀的解析。
    """

    def __init__(self):
        self.buf = bytearray()
        self.crc_errors = 0  # 長度完整但 CRC 不符而丟棄的封包數（對應韌體的 crcErrors）
        self.debug_flags = 0  # 最近一個除錯控制封包的 flags（對應韌體的 debugFlags）
        self.debug_count = 0  # 收到的除錯控制封包數（對應韌體的 debugCount）

    def feed(self, byte):
        buf = self.buf
        if not buf:
            if byte == SYNC0:
                buf.append(byte)
            return None
        if len(buf) == 1:
            if byte == SYNC_FRAME or byte == SYNC_DEBUG:
                buf.append(byte)
            elif byte != SYNC0:
                buf.clear()
            return None
        if buf[1] == SYNC_DEBUG:  # 除錯控制封包：flags、crc 兩個位元組
            buf.append(byte)
            if len(buf) < DEBUG_SIZE:
                return None
            flags, check = buf[2], buf[3]
            buf.clear()
            if crc8([flags]) == check:
                self.debug_flags = flags
                self.debug_count += 1
            else:
                self.crc_errors += 1
            return None
        if len(buf) == 4 and byte > MAX_PAYLOAD:  # len 欄位不合理：丟棄並重新同步
            buf.clear()
            return None
        buf.append(byte)
        if len(buf) < HEADER_SIZE or len(buf) < HEADER_SIZE + buf[4] + 1:
            return None
        body = bytes(buf[2:-1])
        ok = crc8(body) == buf[-1]
        buf.clear()
        if not ok:
            self.crc_errors += 1
            return None
        return body[0], body[1], body[3:]


class ReportReader:
    """解析 ESP32 回報的目前模式；收到有效回報時回傳模式編號。"""

    def __init__(self):
        self.buf = bytearray()

    def feed(self, byte):
        buf = self.buf
        if not buf:
            if byte == SYNC0:
                buf.append(byte)
            return None
        if len(buf) == 1:
            if byte == SYNC_REPORT:
                buf.append(byte)
            elif byte != SYNC0:
                buf.clear()
            return None
        buf.append(byte)
        if len(buf) < REPORT_SIZE:
            return None
        mode, check = buf[2], buf[3]
        buf.clear()
        return mode if crc8([mode]) == check else None
