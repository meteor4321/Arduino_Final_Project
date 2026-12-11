
#pragma once

#include <stdint.h>
#include "gfx_util.h"
#include "generated/mode_b_spec.h"

namespace mode_b {

struct View {

    int16_t prev[LAYERS][SEGMENTS];

    bool valid;

    void reset() {

        for (int k = 0; k < LAYERS; k++) {
            for (int i = 0; i < SEGMENTS; i++) {
                prev[k][i] = CENTER_Y;
            }
        }

        valid = false;
    }
};


// 四捨五入的右移；負數先取絕對值，和 Python 的 spec.round_shift 一致
static inline int32_t roundShift(int32_t value, int bits) {

    int32_t half = (int32_t)1 << (bits - 1);

    if (value >= 0) {
        return (value + half) >> bits;
    }

    return -((-value + half) >> bits);
}


// angle：0～65535（一圈），回傳 Q14 正弦值
static inline int32_t sinQ14(uint32_t angle) {

    return SIN_TABLE[((angle + 32) >> 6) & (SIN_SIZE - 1)];
}


// 第 k 層音浪在第 i 個像素的 Y 座標（公式見 pc/modes/mode_b/spec.py）
static inline int16_t waveY(
    uint32_t phase,
    int32_t amp,
    int k,
    int i
) {

    uint32_t a1 = (
        ((uint32_t)(3 + k) * i * 32768 + (SEGMENTS - 1) / 2) / (SEGMENTS - 1)
        + 2 * phase
        + PHASE1[k]
    ) & 0xFFFF;

    uint32_t a2 = (
        ((uint32_t)i * 131072 + (SEGMENTS - 1) / 2) / (SEGMENTS - 1)
        - phase
        + PHASE2[k]
    ) & 0xFFFF;

    // 4 × 波形，Q14
    int32_t s = 3 * sinQ14(a1) + sinQ14(a2);

    // 波形 × 包絡，Q14
    int32_t w = roundShift(s * (int32_t)ENV_TABLE[i], 16);

    // 位移（像素）：Q14 × 振幅（1/256 像素）
    int32_t offset = roundShift(w * amp, 22);

    if (offset > AMPLITUDE) offset = AMPLITUDE;
    if (offset < -AMPLITUDE) offset = -AMPLITUDE;

    return CENTER_Y - offset;
}


static inline int minY(int a, int b) {

    return a < b ? a : b;
}


static inline int maxY(int a, int b) {

    return a > b ? a : b;
}


// 初始化 Mode B 畫面
template <class GFX>
void begin(GFX &gfx, View &view) {

    gfx.fillScreen(BG_565);

    gfx.drawFastHLine(
        WAVE_X,
        CENTER_Y,
        SEGMENTS * SUB_STEP,
        GRID_565
    );

    view.reset();
}


// 繪製三層流動音浪
template <class GFX>
void draw(
    GFX &gfx,
    View &view,
    const uint8_t *payload
) {

    uint32_t phase = payload[0] | ((uint32_t)payload[1] << 8);

    int32_t amps[LAYERS];

    for (int k = 0; k < LAYERS; k++) {
        amps[k] = payload[2 + 2 * k] | ((int32_t)payload[3 + 2 * k] << 8);
    }

    int16_t current[LAYERS][SEGMENTS];

    // 依相位與振幅逐像素計算三層音浪的座標
    for (int k = 0; k < LAYERS; k++) {

        for (int i = 0; i < SEGMENTS; i++) {

            current[k][i] = waveY(
                phase, amps[k], k, i
            );
        }
    }

    // 逐區域更新畫面
    for (int i = 0; i < SEGMENTS; i++) {

        int j = (i > 0) ? i - 1 : 0;

        int x = WAVE_X + i * SUB_STEP;

        bool changed = !view.valid;

        for (int k = 0; k < LAYERS; k++) {

            if (
                current[k][i] != view.prev[k][i]
                || current[k][j] != view.prev[k][j]
            ) {
                changed = true;
            }
        }

        if (!changed) {
            continue;
        }

        // 清除上一幀的音浪
        if (view.valid) {

            for (int k = 0; k < LAYERS; k++) {

                int top = minY(
                    view.prev[k][j],
                    view.prev[k][i]
                );

                int bottom = maxY(
                    view.prev[k][j],
                    view.prev[k][i]
                );

                gfx.fillRect(
                    x,
                    top,
                    SUB_STEP,
                    bottom - top + LINE_WIDTH,
                    BG_565
                );
            }
        }

        // 恢復中心線
        gfx.drawFastHLine(
            x,
            CENTER_Y,
            SUB_STEP,
            GRID_565
        );

        // 繪製新的三層音浪
        for (int k = LAYERS - 1; k >= 0; k--) {

            int top = minY(
                current[k][j],
                current[k][i]
            );

            int bottom = maxY(
                current[k][j],
                current[k][i]
            );

            gfx.fillRect(
                x,
                top,
                SUB_STEP,
                bottom - top + LINE_WIDTH,
                WAVE_565[k]
            );
        }
    }

    // 儲存目前畫面
    for (int k = 0; k < LAYERS; k++) {

        for (int i = 0; i < SEGMENTS; i++) {

            view.prev[k][i] = current[k][i];
        }
    }

    view.valid = true;
}

}  // namespace mode_b
