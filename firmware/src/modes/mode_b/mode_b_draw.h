
#pragma once

#include <stdint.h>
#include "gfx_util.h"
#include "generated/mode_b_spec.h"

// 反鋸齒（docs/PERF_PLAN.md 方案 8）：1＝座標用 1/8 像素，線段邊緣依覆蓋率和背景混色，預設 0。
// 對應 Python 的 pc/modes/mode_b/draw.py 的 AA（python -m pc --aa）。
#ifndef PERF_MODEB_AA
#define PERF_MODEB_AA 0
#endif

namespace mode_b {

struct View {

    int16_t prev[LAYERS][SEGMENTS];

    bool valid;

    void reset() {

        // 反鋸齒時記錄 1/8 像素座標，否則記錄整數像素座標
#if PERF_MODEB_AA
        int16_t center = CENTER_Y << AA_BITS;
#else
        int16_t center = CENTER_Y;
#endif

        for (int k = 0; k < LAYERS; k++) {
            for (int i = 0; i < SEGMENTS; i++) {
                prev[k][i] = center;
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


// 第 k 層音浪在第 i 個像素離中心線的位移，單位 1/2^fracBits 像素（公式見 pc/modes/mode_b/spec.py）
static inline int32_t waveOffset(
    uint32_t phase,
    int32_t amp,
    int k,
    int i,
    int fracBits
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

    // 位移：Q14 × 振幅（1/256 像素）
    int32_t offset = roundShift(w * amp, 22 - fracBits);

    int32_t limit = (int32_t)AMPLITUDE << fracBits;

    if (offset > limit) offset = limit;
    if (offset < -limit) offset = -limit;

    return offset;
}


// 第 k 層音浪在第 i 個像素的 Y 座標（整數像素）
static inline int16_t waveY(
    uint32_t phase,
    int32_t amp,
    int k,
    int i
) {

    return CENTER_Y - waveOffset(phase, amp, k, i, 0);
}


// 反鋸齒用：Y 座標，單位 1/8 像素
static inline int16_t waveY8(
    uint32_t phase,
    int32_t amp,
    int k,
    int i
) {

    return (CENTER_Y << AA_BITS) - waveOffset(phase, amp, k, i, AA_BITS);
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


// 反鋸齒：畫一段 [top8, bottom8)（1/8 像素）的線段，邊緣像素依覆蓋率混色
template <class GFX>
void drawSpanAA(GFX &gfx, int x, int top8, int bottom8, int k) {

    int top = top8 >> AA_BITS;
    int topFrac = top8 & (AA_LEVELS - 1);

    int bottom = bottom8 >> AA_BITS;
    int bottomFrac = bottom8 & (AA_LEVELS - 1);

    int fullTop = top;

    // 上緣：覆蓋率 AA_LEVELS - topFrac
    if (topFrac > 0) {

        gfx.drawPixel(
            x,
            top,
            AA_565[k][AA_LEVELS - topFrac]
        );

        fullTop = top + 1;
    }

    // 完整覆蓋的中段
    if (bottom > fullTop) {

        gfx.fillRect(
            x,
            fullTop,
            SUB_STEP,
            bottom - fullTop,
            WAVE_565[k]
        );
    }

    // 下緣：覆蓋率 bottomFrac
    if (bottomFrac > 0) {

        gfx.drawPixel(
            x,
            bottom,
            AA_565[k][bottomFrac]
        );
    }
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

#if PERF_MODEB_AA
            current[k][i] = waveY8(
                phase, amps[k], k, i
            );
#else
            current[k][i] = waveY(
                phase, amps[k], k, i
            );
#endif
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

#if PERF_MODEB_AA
                // 涵蓋線段碰到的每一個像素（包含邊緣的混色像素）
                int first = top >> AA_BITS;
                int last = (bottom + (LINE_WIDTH << AA_BITS) - 1) >> AA_BITS;

                gfx.fillRect(
                    x,
                    first,
                    SUB_STEP,
                    last - first + 1,
                    BG_565
                );
#else
                gfx.fillRect(
                    x,
                    top,
                    SUB_STEP,
                    bottom - top + LINE_WIDTH,
                    BG_565
                );
#endif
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

#if PERF_MODEB_AA
            drawSpanAA(
                gfx,
                x,
                top,
                bottom + (LINE_WIDTH << AA_BITS),
                k
            );
#else
            gfx.fillRect(
                x,
                top,
                SUB_STEP,
                bottom - top + LINE_WIDTH,
                WAVE_565[k]
            );
#endif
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
