// 由 python -m pc.gen_headers 自動產生，請勿手動修改。
#pragma once
#include <stdint.h>

namespace mode_b {

constexpr int PAYLOAD_SIZE = 1;
constexpr int BAR_X = 20;
constexpr int BAR_Y = 100;
constexpr int BAR_W = 280;
constexpr int BAR_H = 40;
constexpr uint16_t BG_565 = 0x0021;
constexpr uint16_t TRACK_565 = 0x10E5;
constexpr uint16_t LEVEL_565 = 0x369E;

}  // namespace mode_b
