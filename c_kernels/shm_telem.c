/*
 * shm_telem.c — Lock-free Single-Producer / Single-Consumer (SPSC) Ring Buffer
 * over Linux mmap shared memory (C11 <stdatomic.h>).
 *
 * Teaches real flight-software zero-copy IPC between two Linux processes
 * (`fork()` producer sensor task -> consumer guidance task) without mutexes
 * or dynamic allocations!
 */
#define _DEFAULT_SOURCE
#define _POSIX_C_SOURCE 200809L

#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define RING_CAPACITY 64U /* power of 2 */
#define TOTAL_FRAMES  2000U

typedef struct {
    uint32_t seq;
    double altitude_m;
    double velocity_mps;
    uint64_t timestamp_ns;
} imu_sample_t;

typedef struct {
    atomic_uint head; /* written by producer */
    atomic_uint tail; /* written by consumer */
    imu_sample_t slots[RING_CAPACITY];
} spsc_ring_t;

static uint64_t monotonic_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}

int main(void) {
    spsc_ring_t *ring = (spsc_ring_t *)mmap(
        NULL,
        sizeof(spsc_ring_t),
        PROT_READ | PROT_WRITE,
        MAP_SHARED | MAP_ANONYMOUS,
        -1,
        0
    );
    if (ring == MAP_FAILED) {
        perror("mmap");
        return 1;
    }

    atomic_init(&ring->head, 0U);
    atomic_init(&ring->tail, 0U);

    const uint64_t t_start = monotonic_ns();
    pid_t pid = fork();
    if (pid < 0) {
        perror("fork");
        munmap(ring, sizeof(spsc_ring_t));
        return 1;
    }

    if (pid == 0) {
        /* Child process: simulated 1 kHz spacecraft IMU sensor producer */
        for (uint32_t i = 0; i < TOTAL_FRAMES; ++i) {
            unsigned int h = atomic_load_explicit(&ring->head, memory_order_relaxed);
            while (h - atomic_load_explicit(&ring->tail, memory_order_acquire) >= RING_CAPACITY) {
                /* Ring full — brief spin/yield */
                struct timespec ts = {0, 5000};
                nanosleep(&ts, NULL);
            }
            imu_sample_t *slot = &ring->slots[h & (RING_CAPACITY - 1U)];
            slot->seq = i;
            slot->altitude_m = 400000.0 - (double)i * 0.5;
            slot->velocity_mps = 7660.0 + (double)i * 0.01;
            slot->timestamp_ns = monotonic_ns();
            atomic_store_explicit(&ring->head, h + 1U, memory_order_release);
        }
        _exit(0);
    }

    /* Parent process: guidance consumer verifying in-order zero-loss delivery */
    uint32_t received = 0;
    uint64_t latency_sum_ns = 0;
    uint64_t max_latency_ns = 0;

    while (received < TOTAL_FRAMES) {
        unsigned int t = atomic_load_explicit(&ring->tail, memory_order_relaxed);
        unsigned int h = atomic_load_explicit(&ring->head, memory_order_acquire);
        if (t == h) {
            struct timespec ts = {0, 5000};
            nanosleep(&ts, NULL);
            continue;
        }
        imu_sample_t sample = ring->slots[t & (RING_CAPACITY - 1U)];
        atomic_store_explicit(&ring->tail, t + 1U, memory_order_release);

        if (sample.seq != received) {
            fprintf(stderr, "ERROR: sequence mismatch expected %u got %u\n", received, sample.seq);
            return 2;
        }
        const uint64_t now = monotonic_ns();
        const uint64_t lat = (now >= sample.timestamp_ns) ? (now - sample.timestamp_ns) : 0;
        latency_sum_ns += lat;
        if (lat > max_latency_ns) max_latency_ns = lat;
        received++;
    }

    int status = 0;
    waitpid(pid, &status, 0);
    const double elapsed_ms = (double)(monotonic_ns() - t_start) / 1e6;
    const double avg_lat_us = (double)latency_sum_ns / (double)TOTAL_FRAMES / 1000.0;
    const double max_lat_us = (double)max_latency_ns / 1000.0;

    printf("SPSC Shared-Memory Ring Buffer IPC Demo (C11 atomics + mmap)\n");
    printf("  Frames transferred : %u / %u (zero drops, zero mutexes)\n", received, TOTAL_FRAMES);
    printf("  Total time         : %.2f ms\n", elapsed_ms);
    printf("  Avg IPC latency    : %.2f us (max %.2f us)\n", avg_lat_us, max_lat_us);

    munmap(ring, sizeof(spsc_ring_t));
    return (WIFEXITED(status) && WEXITSTATUS(status) == 0) ? 0 : 3;
}
