/*
 * pid_adcs.c — Deterministic zero-allocation PID & 1D Kalman filter for flight loops.
 */
#include "spacelab_kernels.h"

static double clamp_val(double v, double lo, double hi) {
    if (v < lo) return lo;
    if (v > hi) return hi;
    return v;
}

double sl_pid_step(
    double kp,
    double ki,
    double kd,
    double error,
    double dt,
    double out_min,
    double out_max,
    double i_limit,
    double *integral,
    double *prev_error,
    int *initialized
) {
    if (dt <= 0.0 || !integral || !prev_error || !initialized) {
        return 0.0;
    }

    const double p_term = kp * error;
    *integral = clamp_val(*integral + error * dt, -i_limit, i_limit);
    const double i_term = ki * (*integral);

    double d_err = 0.0;
    if (!(*initialized)) {
        *initialized = 1;
    } else {
        d_err = (error - *prev_error) / dt;
    }
    *prev_error = error;

    const double d_term = kd * d_err;
    return clamp_val(p_term + i_term + d_term, out_min, out_max);
}

void sl_kalman1d_init(
    sl_kalman1d_t *kf,
    double x0,
    double v0,
    double q_pos,
    double q_vel,
    double r_meas
) {
    if (!kf) return;
    kf->x = x0;
    kf->v = v0;
    kf->p00 = 1.0;
    kf->p01 = 0.0;
    kf->p10 = 0.0;
    kf->p11 = 1.0;
    kf->q_pos = q_pos;
    kf->q_vel = q_vel;
    kf->r_meas = r_meas;
}

void sl_kalman1d_step(sl_kalman1d_t *kf, double dt, double accel, double measurement) {
    if (!kf || dt <= 0.0) return;

    /* Predict */
    kf->x += kf->v * dt + 0.5 * accel * dt * dt;
    kf->v += accel * dt;

    const double p00 = kf->p00 + dt * (kf->p10 + kf->p01) + dt * dt * kf->p11 + kf->q_pos;
    const double p01 = kf->p01 + dt * kf->p11;
    const double p10 = kf->p10 + dt * kf->p11;
    const double p11 = kf->p11 + kf->q_vel;

    /* Update */
    const double innov = measurement - kf->x;
    const double s = p00 + kf->r_meas;
    if (s <= 1e-12) {
        kf->p00 = p00;
        kf->p01 = p01;
        kf->p10 = p10;
        kf->p11 = p11;
        return;
    }
    const double k0 = p00 / s;
    const double k1 = p10 / s;

    kf->x += k0 * innov;
    kf->v += k1 * innov;

    kf->p00 = (1.0 - k0) * p00;
    kf->p01 = (1.0 - k0) * p01;
    kf->p10 = p10 - k1 * p00;
    kf->p11 = p11 - k1 * p01;
}
