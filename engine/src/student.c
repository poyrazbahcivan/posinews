/*
 * PosiNews v2 Transformer-Free Hashed N-Gram Student (C99, zero malloc).
 *
 * Replicates training/student.py byte-for-byte:
 *   - ASCII lowercase up to PN_STUDENT_MAX_BYTES bytes
 *   - Alphanumeric word tokens (length >= 2)
 *   - Signed feature hashing via 32-bit FNV-1a (bucket = h & (B-1), sign = bit 31)
 *   - Word unigrams (w=1.0), word bigrams (w=1.2), char 3- and 4-grams (w=0.4)
 *   - L2 normalization across active buckets
 *   - Per-row symmetric int8 weight dot product
 *
 * Runs cleanly on ESP32-C3 (RISC-V), Cortex-M4, and browser-extension WASM.
 */
#include "posinews.h"
#include "student_weights.h"

#define FNV_OFFSET 2166136261u
#define FNV_PRIME  16777619u

static float pn_stu_out[PN_STUDENT_OUTPUTS];
static float pn_feat_val[PN_STUDENT_BUCKETS];
static uint16_t pn_active_idx[1024];
static uint8_t pn_seen_mark[PN_STUDENT_BUCKETS];
static int pn_active_n = 0;

/* Word span storage for zero-allocation tokenization */
#define MAX_WORDS 96
typedef struct {
    uint16_t start;
    uint16_t len;
} pn_word_t;

static uint8_t pn_buf[PN_STUDENT_MAX_BYTES];
static pn_word_t pn_words[MAX_WORDS];

static uint32_t fnv1a_update(uint32_t h, uint8_t b) {
    h ^= (uint32_t)b;
    return h * FNV_PRIME;
}

static uint32_t fnv1a_bytes(uint32_t h, const uint8_t *p, size_t n) {
    for (size_t i = 0; i < n; i++) {
        h ^= (uint32_t)p[i];
        h *= FNV_PRIME;
    }
    return h;
}

static void add_feature(uint32_t h, float weight) {
    uint32_t idx = h & (PN_STUDENT_BUCKETS - 1u);
    float signed_w = ((h >> 31) & 1u) ? -weight : weight;
    if (!pn_seen_mark[idx]) {
        if (pn_active_n < 1024) {
            pn_seen_mark[idx] = 1;
            pn_active_idx[pn_active_n++] = (uint16_t)idx;
            pn_feat_val[idx] = signed_w;
        }
    } else {
        pn_feat_val[idx] += signed_w;
    }
}

static float pn_sqrtf(float x) {
    if (x <= 0.0f) return 0.0f;
    float r = x;
    for (int i = 0; i < 8; i++) {
        r = 0.5f * (r + x / r);
    }
    return r;
}

int pn_student_init(void) {
    for (int i = 0; i < PN_STUDENT_OUTPUTS; i++) pn_stu_out[i] = 0.0f;
    return 0;
}

float *pn_student_output(void) { return pn_stu_out; }
int pn_student_output_size(void) { return PN_STUDENT_OUTPUTS; }
int pn_student_buckets(void) { return PN_STUDENT_BUCKETS; }

void pn_student_run(const uint8_t *text, size_t len) {
    if (len > PN_STUDENT_MAX_BYTES) len = PN_STUDENT_MAX_BYTES;
    for (size_t i = 0; i < len; i++) {
        uint8_t c = text[i];
        if (c >= 'A' && c <= 'Z') c = (uint8_t)(c + 32);
        pn_buf[i] = c;
    }

    /* Reset only previously touched buckets */
    for (int i = 0; i < pn_active_n; i++) {
        uint16_t idx = pn_active_idx[i];
        pn_seen_mark[idx] = 0;
        pn_feat_val[idx] = 0.0f;
    }
    pn_active_n = 0;

    /* Extract ASCII alphanumeric words (len >= 2) */
    int nw = 0;
    size_t i = 0;
    while (i < len && nw < MAX_WORDS) {
        while (i < len) {
            uint8_t c = pn_buf[i];
            if ((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9')) break;
            i++;
        }
        size_t s = i;
        while (i < len) {
            uint8_t c = pn_buf[i];
            if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9'))) break;
            i++;
        }
        if (i - s >= 2) {
            pn_words[nw].start = (uint16_t)s;
            pn_words[nw].len = (uint16_t)(i - s);
            nw++;
        }
    }

    /* Hash unigrams, bigrams, and word-bounded char 3- and 4-grams */
    for (int wi = 0; wi < nw; wi++) {
        const uint8_t *wp = pn_buf + pn_words[wi].start;
        size_t wl = pn_words[wi].len;

        /* u:<word> */
        uint32_t hu = fnv1a_bytes(FNV_OFFSET, (const uint8_t *)"u:", 2);
        hu = fnv1a_bytes(hu, wp, wl);
        add_feature(hu, 1.0f);

        /* b:<w1>_<w2> */
        if (wi + 1 < nw) {
            const uint8_t *np = pn_buf + pn_words[wi + 1].start;
            size_t nl = pn_words[wi + 1].len;
            uint32_t hb = fnv1a_bytes(FNV_OFFSET, (const uint8_t *)"b:", 2);
            hb = fnv1a_bytes(hb, wp, wl);
            hb = fnv1a_update(hb, '_');
            hb = fnv1a_bytes(hb, np, nl);
            add_feature(hb, 1.2f);
        }

        /* Char 3-grams and 4-grams over "<" + w[:12] + ">" */
        size_t cl = wl > 12 ? 12 : wl;
        if (cl >= 3) {
            uint8_t padded[14];
            padded[0] = '<';
            for (size_t k = 0; k < cl; k++) padded[k + 1] = wp[k];
            padded[cl + 1] = '>';
            size_t pl = cl + 2;

            for (size_t j = 0; j + 3 <= pl; j++) {
                uint32_t hc = fnv1a_bytes(FNV_OFFSET, (const uint8_t *)"c:", 2);
                hc = fnv1a_bytes(hc, padded + j, 3);
                add_feature(hc, 0.4f);
            }
            for (size_t j = 0; j + 4 <= pl; j++) {
                uint32_t hd = fnv1a_bytes(FNV_OFFSET, (const uint8_t *)"d:", 2);
                hd = fnv1a_bytes(hd, padded + j, 4);
                add_feature(hd, 0.4f);
            }
        }
    }

    /* Sparse L2 normalize */
    float norm_sq = 0.0f;
    for (int k = 0; k < pn_active_n; k++) {
        float v = pn_feat_val[pn_active_idx[k]];
        norm_sq += v * v;
    }
    if (norm_sq > 1e-18f) {
        float inv = 1.0f / pn_sqrtf(norm_sq);
        for (int k = 0; k < pn_active_n; k++) {
            pn_feat_val[pn_active_idx[k]] *= inv;
        }
    }

    /* Sparse dot product against per-row quantized int8 weights */
    for (int r = 0; r < PN_STUDENT_OUTPUTS; r++) {
        float acc = 0.0f;
        const int8_t *row = PN_STUDENT_W + (size_t)r * (size_t)PN_STUDENT_BUCKETS;
        for (int k = 0; k < pn_active_n; k++) {
            uint16_t idx = pn_active_idx[k];
            acc += pn_feat_val[idx] * (float)row[idx];
        }
        pn_stu_out[r] = acc * PN_STUDENT_SCALE[r] + PN_STUDENT_BIAS[r];
    }
}

/* WASM helper buffer so JS can pass UTF-8 bytes without malloc */
static uint8_t pn_wasm_text[PN_STUDENT_MAX_BYTES];
uint8_t *pn_student_text_buf(void) { return pn_wasm_text; }
void pn_student_run_buf(size_t len) { pn_student_run(pn_wasm_text, len); }
