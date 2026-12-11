
#pragma once

#include <stdint.h>
#include "gfx_util.h"
#include "generated/common_spec.h"
#include "generated/mode_b_spec.h"

// 反鋸齒（docs/PERF_PLAN.md 方案 8）：1＝座標用 1/8 像素，線段邊緣依覆蓋率和背景混色，預設 0。
// 對應 Python 的 pc/modes/mode_b/draw.py 的 AA（python -m pc --aa）。
#ifndef PERF_MODEB_AA
#define PERF_MODEB_AA 0
#endif

// 逐欄合成（方案 9）：1＝每欄在記憶體合成舊幀與新幀，只把有變色的列用 writeColumn 一次寫入。
// 2026-12-11 實測有效，預設 1；0 是舊的逐段繪圖路徑。
// 對應 Python 的 draw.py 的 COLUMN（python -m pc --column）。writeColumn 是自由函式，
// 依 gfx 的型別在 batch_gfx.h、main.cpp、host_test/parity.cpp 各有實作。
#ifndef PERF_MODEB_COLUMN
#define PERF_MODEB_COLUMN 1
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


// 方案 9：線段在這一欄碰到的像素列 [first, last]；top、bottom 是兩端座標的最小、最大值
static inline void columnRows(int top, int bottom, int &first, int &last) {

#if PERF_MODEB_AA
    first = top >> AA_BITS;
    last = (bottom + (LINE_WIDTH << AA_BITS) - 1) >> AA_BITS;
#else
    first = top;
    last = bottom + LINE_WIDTH - 1;
#endif
}


// 方案 9：把 buf 的第 first～last 列（buf[0] 是第 start 列）填成 color，超出範圍的列略過
static inline void fillRows(uint16_t *buf, int n, int start, int first, int last, uint16_t color) {

    int a = maxY(first - start, 0);
    int b = minY(last - start, n - 1);

    for (int r = a; r <= b; r++) {
        buf[r] = color;
    }
}


// 方案 9：第 row 列以覆蓋率 coverage/8 和目前的下層顏色混色
static inline void blendRow(uint16_t *buf, int n, int start, int row, int k, int coverage) {

    int r = row - start;

    if (r >= 0 && r < n) {
        buf[r] = blend565(buf[r], WAVE_565[k], AA_ALPHA[coverage]);
    }
}


// 方案 9：把一幀（座標 ys）的第 i 欄畫進 buf：背景、中心線，再由下往上疊三層
static inline void paintColumn(
    uint16_t *buf,
    int n,
    int start,
    int16_t ys[LAYERS][SEGMENTS],
    int i,
    int j
) {

    if (start <= CENTER_Y && CENTER_Y < start + n) {
        buf[CENTER_Y - start] = GRID_565;
    }

    for (int k = LAYERS - 1; k >= 0; k--) {

        int top = minY(ys[k][j], ys[k][i]);
        int bottom = maxY(ys[k][j], ys[k][i]);

#if PERF_MODEB_AA

        int bottom8 = bottom + (LINE_WIDTH << AA_BITS);

        int first = top >> AA_BITS;
        int topFrac = top & (AA_LEVELS - 1);

        int last = bottom8 >> AA_BITS;
        int bottomFrac = bottom8 & (AA_LEVELS - 1);

        int fullTop = first;

        if (topFrac > 0) {
            blendRow(buf, n, start, first, k, AA_LEVELS - topFrac);
            fullTop = first + 1;
        }

        fillRows(buf, n, start, fullTop, last - 1, WAVE_565[k]);

        if (bottomFrac > 0) {
            blendRow(buf, n, start, last, k, bottomFrac);
        }

#else

        fillRows(
            buf,
            n,
            start,
            top,
            bottom + LINE_WIDTH - 1,
            WAVE_565[k]
        );

#endif
    }
}


// 方案 9：重畫第 i 欄，只寫舊幀與新幀顏色不同的列
template <class GFX>
void drawColumn(
    GFX &gfx,
    View &view,
    int16_t current[LAYERS][SEGMENTS],
    int i,
    int j,
    int x
) {

    // 1. 舊、新線段在這一欄碰到的列區間（依開頭排序）
    int spanFirst[2 * LAYERS];
    int spanLast[2 * LAYERS];
    int spanCount = 0;

    for (int k = 0; k < LAYERS; k++) {

        if (view.valid) {
            columnRows(
                minY(view.prev[k][j], view.prev[k][i]),
                maxY(view.prev[k][j], view.prev[k][i]),
                spanFirst[spanCount],
                spanLast[spanCount]
            );
            spanCount++;
        }

        columnRows(
            minY(current[k][j], current[k][i]),
            maxY(current[k][j], current[k][i]),
            spanFirst[spanCount],
            spanLast[spanCount]
        );
        spanCount++;
    }

    for (int a = 1; a < spanCount; a++) {

        int f = spanFirst[a];
        int l = spanLast[a];
        int b = a - 1;

        while (b >= 0 && (spanFirst[b] > f || (spanFirst[b] == f && spanLast[b] > l))) {
            spanFirst[b + 1] = spanFirst[b];
            spanLast[b + 1] = spanLast[b];
            b--;
        }

        spanFirst[b + 1] = f;
        spanLast[b + 1] = l;
    }

    // 2. 間隔不超過 COLUMN_GAP 的區間合併成一組
    int groupFirst[2 * LAYERS];
    int groupLast[2 * LAYERS];
    int groupCount = 0;

    for (int s = 0; s < spanCount; s++) {

        if (groupCount > 0 && spanFirst[s] <= groupLast[groupCount - 1] + 1 + COLUMN_GAP) {
            groupLast[groupCount - 1] = maxY(groupLast[groupCount - 1], spanLast[s]);
        } else {
            groupFirst[groupCount] = spanFirst[s];
            groupLast[groupCount] = spanLast[s];
            groupCount++;
        }
    }

    // 3. 每組分別合成舊、新顏色，有變色的列（間隔不超過 COLUMN_GAP 的合併）一次寫入
    static uint16_t newBuf[SCREEN_H];
    static uint16_t oldBuf[SCREEN_H];

    for (int g = 0; g < groupCount; g++) {

        int start = groupFirst[g];
        int n = groupLast[g] - start + 1;

        for (int r = 0; r < n; r++) {
            newBuf[r] = BG_565;
        }
        paintColumn(newBuf, n, start, current, i, j);

        // 剛 begin() 時畫面只有背景與中心線，舊幀不疊任何音浪
        for (int r = 0; r < n; r++) {
            oldBuf[r] = BG_565;
        }

        if (view.valid) {
            paintColumn(oldBuf, n, start, view.prev, i, j);
        } else if (start <= CENTER_Y && CENTER_Y < start + n) {
            oldBuf[CENTER_Y - start] = GRID_565;
        }

        int runStart = -1;
        int runEnd = -1;

        for (int r = 0; r < n; r++) {

            if (oldBuf[r] == newBuf[r]) {
                continue;
            }

            if (runStart >= 0 && r - runEnd - 1 <= COLUMN_GAP) {
                runEnd = r;
                continue;
            }

            if (runStart >= 0) {
                writeColumn(
                    gfx,
                    x,
                    start + runStart,
                    runEnd - runStart + 1,
                    newBuf + runStart
                );
            }

            runStart = r;
            runEnd = r;
        }

        if (runStart >= 0) {
            writeColumn(
                gfx,
                x,
                start + runStart,
                runEnd - runStart + 1,
                newBuf + runStart
            );
        }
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

#if PERF_MODEB_COLUMN
        drawColumn(gfx, view, current, i, j, x);
        continue;
#endif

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
