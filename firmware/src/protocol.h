// 電腦 ↔ ESP32 封包，與 pc/protocol.py 對應。格式說明見 docs/PROTOCOL.md。
#pragma once
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include "generated/common_spec.h"

static inline uint8_t crc8(const uint8_t *data, size_t len) {
  uint8_t crc = 0;
  for (size_t n = 0; n < len; n++) {
    crc ^= data[n];
    for (int bit = 0; bit < 8; bit++) crc = (crc & 0x80) ? (uint8_t)((crc << 1) ^ 0x07) : (uint8_t)(crc << 1);
  }
  return crc;
}

// 逐位元組解析電腦送來的幀；收到 CRC 正確的完整幀時回傳 true。
// payload 指向內部緩衝區，下一次 feed() 前有效。
struct FrameReader {
  uint8_t buf[HEADER_SIZE + MAX_PAYLOAD + 1];
  size_t len = 0;
  uint8_t mode = 0, seq = 0, payloadLen = 0;
  const uint8_t *payload = nullptr;
  uint32_t crcErrors = 0;  // 長度完整但 CRC 不符而丟棄的幀數（除錯覆蓋層使用）

  bool feed(uint8_t byte) {
    if (len == 0) {
      if (byte == SYNC0) buf[len++] = byte;
      return false;
    }
    if (len == 1) {
      if (byte == SYNC_FRAME) buf[len++] = byte;
      else if (byte != SYNC0) len = 0;
      return false;
    }
    if (len == 4 && byte > MAX_PAYLOAD) {  // len 欄位不合理：丟棄並重新同步
      len = 0;
      return false;
    }
    buf[len++] = byte;
    if (len < (size_t)HEADER_SIZE || len < (size_t)HEADER_SIZE + buf[4] + 1) return false;
    size_t total = len;
    len = 0;
    if (crc8(buf + 2, total - 3) != buf[total - 1]) {
      crcErrors++;
      return false;
    }
    mode = buf[2];
    seq = buf[3];
    payloadLen = buf[4];
    payload = buf + HEADER_SIZE;
    return true;
  }
};

// ESP32 → 電腦：回報目前模式。
static inline void encodeModeReport(uint8_t mode, uint8_t out[4]) {
  out[0] = SYNC0;
  out[1] = SYNC_REPORT;
  out[2] = mode;
  out[3] = crc8(&mode, 1);
}
