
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


// 將封包數值轉換為螢幕 Y 座標
static inline int16_t valueY(uint8_t value) {

    return CENTER_Y + AMPLITUDE
        - ((int32_t)value * AMPLITUDE * 2
        + 127) / 255;
}


// 線性插值，增加音浪繪圖點數
static inline int16_t segmentY(
    const uint8_t *payload,
    int layer,
    int i
) {

    int offset = layer * POINT_COUNT;

    int j = i / SUB_COUNT;

    int remainder = i % SUB_COUNT;

    int j1 = (j + 1 < POINT_COUNT)
        ? j + 1 : POINT_COUNT - 1;

    int y0 = valueY(payload[offset + j]);

    int y1 = valueY(payload[offset + j1]);

    return (
        y0 * (SUB_COUNT - remainder)
        + y1 * remainder
        + SUB_COUNT / 2
    ) / SUB_COUNT;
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

    int16_t current[LAYERS][SEGMENTS];

    // 計算目前音浪的座標
    for (int k = 0; k < LAYERS; k++) {

        for (int i = 0; i < SEGMENTS; i++) {

            current[k][i] = segmentY(
                payload, k, i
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
