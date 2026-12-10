// 由 python -m pc.gen_headers 自動產生，請勿手動修改。
#pragma once
#include <stdint.h>

namespace mode_b {

constexpr int LAYERS = 3;
constexpr int POINT_COUNT = 48;
constexpr int PAYLOAD_SIZE = 144;

constexpr int WAVE_X = 16;
constexpr int CENTER_Y = 120;
constexpr int AMPLITUDE = 100;
constexpr int X_STEP = 6;
constexpr int LINE_WIDTH = 1;

constexpr int SUB_STEP = 1;
constexpr int SUB_COUNT = 6;
constexpr int SEGMENTS = 283;

constexpr uint16_t BG_565 = 0x0022;
constexpr uint16_t GRID_565 = 0x10E5;

constexpr uint16_t WAVE_565[LAYERS] = {
    0x269D, 0x63DF, 0xD35E
};

}  // namespace mode_b
