/*
 * PosiNews v2 Embedded Inference Library (C99, zero malloc, static buffers)
 *
 * Provides two execution paths:
 *   1. 8-head embedding classifier (int8 weights x int16 activations, int32 acc)
 *      for hosts, WASM browsers, Cortex-M4F, and RISC-V targets with a 384-d encoder.
 *   2. Transformer-free hashed n-gram student (FNV-1a, B=8192 buckets, int8 weights)
 *      for bare-metal MCUs (ESP32-C3) and zero-download browser extensions.
 */
#ifndef POSINEWS_H
#define POSINEWS_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define PN_EMB_DIM 384

/* Embedding heads API */
int pn_init(void);
float *pn_input(void);
float *pn_output(void);
void pn_run(void);
void pn_run_fixed(void);
int pn_output_size(void);

/* Transformer-free student API (raw UTF-8 / ASCII text -> logits) */
int pn_student_init(void);
float *pn_student_output(void);
void pn_student_run(const uint8_t *text, size_t len);
int pn_student_output_size(void);
int pn_student_buckets(void);

#ifdef __cplusplus
}
#endif

#endif /* POSINEWS_H */
