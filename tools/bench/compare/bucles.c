#include <stdio.h>
#include <stdint.h>
int main(void) { int64_t s = 0; for (int64_t i = 0; i < 400000000; i++) s = s + i % 7 * 3 - i % 5; printf("%lld\n", (long long)s); return 0; }
