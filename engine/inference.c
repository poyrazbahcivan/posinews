// Dense int8 x int16 dot products, per-row scales and float biases.
// Each accumulator is bounded by 384 * 127 * 32767 < INT32_MAX.
#include "weights.h"
static float input[384], output[OUTPUTS];
float *pn_input(void) {return input;}
float *pn_output(void) {return output;}
static void layer(const float *x, float *y, const signed char *w,
                  const float *scale, const float *bias, int n, int m, int relu) {
    short q[384];
    float peak = 1e-12f;
    for (int i=0;i<n;i++) {
        float a=x[i]<0?-x[i]:x[i];
        if(a>peak) peak=a;
    }
    float step=peak/32767.f;
    for(int i=0;i<n;i++) q[i]=(short)(x[i]/step+(x[i]<0?-.5f:.5f));
    for(int j=0;j<m;j++) {
        int acc=0;
        for(int i=0;i<n;i++) acc+=q[i]*w[j*n+i];
        float z=acc*step*scale[j]+bias[j];
        y[j]=relu && z<0?0:z;
    }
}
// Output is uncalibrated logits, in manifest order. Each instance is single-threaded.
void pn_run(void) {
    float hidden[384];
    #include "layers.h"
}
