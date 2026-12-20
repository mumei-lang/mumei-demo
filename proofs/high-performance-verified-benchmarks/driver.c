#define _POSIX_C_SOURCE 200809L
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

extern int64_t sum_odds(int64_t);
extern int64_t interval_count(int64_t, int64_t, int64_t);

enum { CASES = 6, REPEATS = 1024, SAMPLES = 7 };
typedef struct { int64_t n, start, end; } Input;
typedef int64_t (*Kernel)(Input);

static int64_t native_odds(Input x) {
    return sum_odds(x.n);
}

static int64_t native_count(Input x) {
    return interval_count(x.n, x.start, x.end);
}

static int64_t loop_odds(Input x) {
    int64_t sum = 0;
    for (int64_t i = 0; i < x.n; ++i)
        sum += 2 * i + 1;
    return sum;
}

static int64_t loop_count(Input x) {
    int64_t count = 0;
    for (int64_t i = 0; i < x.n; ++i)
        count += x.start <= i && i < x.end;
    return count;
}

static uint64_t now_ns(void) {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0)
        exit(EXIT_FAILURE);
    return (uint64_t)ts.tv_sec * UINT64_C(1000000000) + (uint64_t)ts.tv_nsec;
}

static uint64_t sample(Kernel kernel, const Input inputs[CASES], uint64_t expected) {
    uint64_t sum = 0;
    uint64_t begin = now_ns();
    for (int round = 0; round < REPEATS; ++round)
        for (int i = 0; i < CASES; ++i)
            sum += (uint64_t)kernel(inputs[i]);
    uint64_t end = now_ns();
    if (sum != expected || end <= begin)
        exit(EXIT_FAILURE);
    return end - begin;
}

int main(int argc, char **argv) {
    Kernel arms[2];
    if (argc == 2 && strcmp(argv[1], "sum_odds") == 0) {
        arms[0] = native_odds;
        arms[1] = loop_odds;
    } else if (argc == 2 && strcmp(argv[1], "interval_count") == 0) {
        arms[0] = native_count;
        arms[1] = loop_count;
    } else {
        return EXIT_FAILURE;
    }

    Input inputs[CASES];
    for (int i = 0; i < CASES; ++i) {
        Input *x = &inputs[i];
        if (scanf("%" SCNd64 " %" SCNd64 " %" SCNd64, &x->n, &x->start, &x->end) != 3 ||
            x->n < 0 || x->n > 4096 || x->start < 0 || x->start > x->end || x->end > 4096)
            return EXIT_FAILURE;
    }

    uint64_t totals[2] = {0, 0};
    for (int arm = 0; arm < 2; ++arm) {
        for (int i = 0; i < CASES; ++i) {
            int64_t output = arms[arm](inputs[i]);
            totals[arm] += (uint64_t)output * REPEATS;
            printf("%" PRId64 "\n", output);
        }
        sample(arms[arm], inputs, totals[arm]);
    }
    for (int i = 0; i < SAMPLES; ++i) {
        uint64_t times[2];
        times[i % 2] = sample(arms[i % 2], inputs, totals[i % 2]);
        times[1 - i % 2] = sample(arms[1 - i % 2], inputs, totals[1 - i % 2]);
        printf("%" PRIu64 " %" PRIu64 "\n", times[0], times[1]);
    }
}
