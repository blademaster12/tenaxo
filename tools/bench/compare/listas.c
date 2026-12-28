#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
static int cmp(const void *a, const void *b) { int64_t x = *(const int64_t *)a, y = *(const int64_t *)b; return (x > y) - (x < y); }
int main(void) {
    int64_t n = 8000000, *xs = malloc(n * 8), *ys = malloc(n * 8), *zs = malloc(n * 8), nz = 0, t = 0;
    for (int64_t i = 0; i < n; i++) xs[i] = i * 3 % 1000;
    for (int64_t i = 0; i < n; i++) ys[i] = xs[i] * 2;
    for (int64_t i = 0; i < n; i++) if (ys[i] % 3 == 0) zs[nz++] = ys[i];
    for (int64_t i = 0; i < nz; i++) t += zs[i];
    printf("%lld %lld\n", (long long)nz, (long long)t);
    qsort(xs, n, 8, cmp); printf("%lld\n", (long long)n); return 0;
}
