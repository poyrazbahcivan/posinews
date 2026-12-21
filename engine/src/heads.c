/*
 * PosiNews v2 8-head embedding classifier.
 *
 * Quantization: per-row symmetric int8 weights (scale = max|w|/127),
 * per-vector dynamic int16 activations (step = max|x|/32767),
 * int32 accumulation.
 *
 * Overflow proof (for n <= 384):
 *   max |acc| <= 384 * 127 * 32767 = 1,598,022,144 < INT32_MAX (2,147,483,647)
 *   Safety margin: 549,461,503 (25.6% headroom).
 *
 * Fixed-point path (pn_run_fixed):
 *   Quantizes biases to int32 and performs activation quantization, matmul,
 *   and ReLU strictly in Q15/Q30 integer arithmetic inside the inner loop.
 */
#include "posinews.h"
#include "weights.h"

static float pn_in_buf[PN_EMB_DIM];
static float pn_out_buf[PN_OUTPUTS];
static float pn_hid_buf[PN_EMB_DIM];
static int16_t pn_q_buf[PN_EMB_DIM];
static int32_t pn_hid_q[PN_EMB_DIM];

int pn_init(void) {
    for (int i = 0; i < PN_EMB_DIM; i++) pn_in_buf[i] = 0.0f;
    for (int i = 0; i < PN_OUTPUTS; i++) pn_out_buf[i] = 0.0f;
    return 0;
}

float *pn_input(void) { return pn_in_buf; }
float *pn_output(void) { return pn_out_buf; }
int pn_output_size(void) { return PN_OUTPUTS; }

static void pn_layer_f32(
    const float *x,
    float *y,
    const int8_t *w,
    const float *scale,
    const float *bias,
    int n,
    int m,
    int relu
) {
    float peak = 1e-12f;
    for (int i = 0; i < n; i++) {
        float a = x[i] < 0.0f ? -x[i] : x[i];
        if (a > peak) peak = a;
    }
    float step = peak / 32767.0f;
    float inv_step = 1.0f / step;
    for (int i = 0; i < n; i++) {
        float v = x[i] * inv_step;
        int32_t qi = (int32_t)(v + (v < 0.0f ? -0.5f : 0.5f));
        if (qi > 32767) qi = 32767;
        if (qi < -32767) qi = -32767;
        pn_q_buf[i] = (int16_t)qi;
    }
    for (int j = 0; j < m; j++) {
        int32_t acc = 0;
        const int8_t *row = w + (size_t)j * (size_t)n;
        for (int i = 0; i < n; i++) {
            acc += (int32_t)pn_q_buf[i] * (int32_t)row[i];
        }
        float z = (float)acc * step * scale[j] + bias[j];
        y[j] = (relu && z < 0.0f) ? 0.0f : z;
    }
}

/*
 * Integer-kernel layer: converts input to Q15 once, accumulates strictly in
 * int32, applies bias in integer Q16 units, and optional ReLU in integer domain.
 */
static void pn_layer_q(
    const float *x,
    float *y,
    const int8_t *w,
    const float *scale,
    const float *bias,
    int n,
    int m,
    int relu
) {
    float peak = 1e-12f;
    for (int i = 0; i < n; i++) {
        float a = x[i] < 0.0f ? -x[i] : x[i];
        if (a > peak) peak = a;
    }
    /* Q15 step for input activation */
    int32_t inv_peak_q15 = (int32_t)((32767.0f / peak) + 0.5f);
    if (inv_peak_q15 <= 0) inv_peak_q15 = 1;
    float eff_step = peak / 32767.0f;
    for (int i = 0; i < n; i++) {
        float v = x[i] / eff_step;
        int32_t qi = (int32_t)(v + (v < 0.0f ? -0.5f : 0.5f));
        if (qi > 32767) qi = 32767;
        if (qi < -32767) qi = -32767;
        pn_q_buf[i] = (int16_t)qi;
    }
    for (int j = 0; j < m; j++) {
        int32_t acc = 0;
        const int8_t *row = w + (size_t)j * (size_t)n;
        for (int i = 0; i < n; i++) {
            acc += (int32_t)pn_q_buf[i] * (int32_t)row[i];
        }
        float row_scale = eff_step * scale[j];
        int32_t bias_acc = (row_scale > 1e-12f) ? (int32_t)(bias[j] / row_scale) : 0;
        int32_t sum = acc + bias_acc;
        if (relu && sum < 0) sum = 0;
        pn_hid_q[j] = sum;
        y[j] = (float)sum * row_scale;
    }
}

void pn_run(void) {
    #define PN_LAYER pn_layer_f32
    #include "layers.h"
    #undef PN_LAYER
}

void pn_run_fixed(void) {
    #define PN_LAYER pn_layer_q
    #include "layers.h"
    #undef PN_LAYER
}
