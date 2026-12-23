/*
 * nbody_kernel.c — Symplectic Velocity Verlet N-Body kernel (C11, ARM64 + x86_64)
 *
 * Uses stack arrays for N <= 256 so typical orbital & Solar System simulations
 * execute with ZERO heap allocations and stay hot inside the Snapdragon L1 cache.
 */
#include "spacelab_kernels.h"

#include <math.h>
#include <stdlib.h>

#define SL_STACK_MAX_BODIES 256

static void compute_accels(
    int n,
    const double *m,
    const double *x,
    const double *y,
    double *ax,
    double *ay,
    double g_const,
    double soft_sq
) {
    for (int i = 0; i < n; ++i) {
        ax[i] = 0.0;
        ay[i] = 0.0;
    }
    for (int i = 0; i < n; ++i) {
        const double xi = x[i];
        const double yi = y[i];
        const double mi = m[i];
        for (int j = i + 1; j < n; ++j) {
            const double dx = x[j] - xi;
            const double dy = y[j] - yi;
            const double dist_sq = dx * dx + dy * dy + soft_sq;
            if (dist_sq == 0.0) {
                continue;
            }
            const double inv_d = 1.0 / sqrt(dist_sq);
            const double inv_d3 = inv_d * inv_d * inv_d;
            const double fi = g_const * m[j] * inv_d3;
            const double fj = g_const * mi * inv_d3;
            ax[i] += dx * fi;
            ay[i] += dy * fi;
            ax[j] -= dx * fj;
            ay[j] -= dy * fj;
        }
    }
}

void sl_nbody_verlet_steps(
    int n,
    const double *m,
    double *x,
    double *y,
    double *vx,
    double *vy,
    double dt,
    int steps,
    double g_const,
    double softening
) {
    if (n <= 0 || steps <= 0) {
        return;
    }

    double stack_ax0[SL_STACK_MAX_BODIES];
    double stack_ay0[SL_STACK_MAX_BODIES];
    double stack_ax1[SL_STACK_MAX_BODIES];
    double stack_ay1[SL_STACK_MAX_BODIES];

    double *ax0 = stack_ax0;
    double *ay0 = stack_ay0;
    double *ax1 = stack_ax1;
    double *ay1 = stack_ay1;
    double *heap_buf = NULL;

    if (n > SL_STACK_MAX_BODIES) {
        heap_buf = (double *)malloc((size_t)n * 4U * sizeof(double));
        if (!heap_buf) {
            return;
        }
        ax0 = heap_buf;
        ay0 = heap_buf + n;
        ax1 = heap_buf + 2 * n;
        ay1 = heap_buf + 3 * n;
    }

    const double soft_sq = softening * softening;
    const double half_dt = 0.5 * dt;
    const double half_dt2 = 0.5 * dt * dt;

    compute_accels(n, m, x, y, ax0, ay0, g_const, soft_sq);

    for (int s = 0; s < steps; ++s) {
        for (int i = 0; i < n; ++i) {
            x[i] += vx[i] * dt + ax0[i] * half_dt2;
            y[i] += vy[i] * dt + ay0[i] * half_dt2;
        }
        compute_accels(n, m, x, y, ax1, ay1, g_const, soft_sq);
        for (int i = 0; i < n; ++i) {
            vx[i] += (ax0[i] + ax1[i]) * half_dt;
            vy[i] += (ay0[i] + ay1[i]) * half_dt;
            ax0[i] = ax1[i];
            ay0[i] = ay1[i];
        }
    }

    free(heap_buf);
}
