// 兩種模式共用的色彩工具，與 pc/gfx.py 對應。
#pragma once
#include <stdint.h>

static inline uint16_t blend565(uint16_t c1, uint16_t c2, uint8_t a) {
  uint32_t r1 = (c1 >> 11) & 0x1F, g1 = (c1 >> 5) & 0x3F, b1 = c1 & 0x1F;
  uint32_t r2 = (c2 >> 11) & 0x1F, g2 = (c2 >> 5) & 0x3F, b2 = c2 & 0x1F;
  uint32_t inv = 255 - a;
  uint32_t r = (r1 * inv + r2 * a + 127) / 255;
  uint32_t g = (g1 * inv + g2 * a + 127) / 255;
  uint32_t b = (b1 * inv + b2 * a + 127) / 255;
  return (uint16_t)((r << 11) | (g << 5) | b);
}
