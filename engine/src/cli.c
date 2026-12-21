#define _POSIX_C_SOURCE 199309L
#include <stdio.h>
#include <string.h>
#include <time.h>
#include "posinews.h"

static double now_us(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec * 1e6 + (double)ts.tv_nsec * 1e-3;
}

int main(int argc, char **argv) {
    int iters = (argc > 1) ? 2000 : 1000;
    pn_init();
    float *in = pn_input();
    for (int i = 0; i < PN_EMB_DIM; i++) {
        in[i] = (float)((i % 17) - 8) * 0.01f;
    }
    /* Warmup */
    for (int i = 0; i < 50; i++) pn_run();

    double t0 = now_us();
    for (int i = 0; i < iters; i++) pn_run();
    double t1 = now_us();

    double t2 = now_us();
    for (int i = 0; i < iters; i++) pn_run_fixed();
    double t3 = now_us();

    pn_student_init();
    const char *sample = "BREAKING: Scientists deploy solar desalination plant bringing clean water to 50,000 residents";
    size_t slen = strlen(sample);
    for (int i = 0; i < 50; i++) pn_student_run((const uint8_t *)sample, slen);
    double t4 = now_us();
    for (int i = 0; i < iters; i++) pn_student_run((const uint8_t *)sample, slen);
    double t5 = now_us();

    printf("heads_f32_us=%.2f heads_q_us=%.2f student_us=%.2f outputs=%d student_outputs=%d\n",
           (t1 - t0) / iters, (t3 - t2) / iters, (t5 - t4) / iters,
           pn_output_size(), pn_student_output_size());
    return 0;
}
