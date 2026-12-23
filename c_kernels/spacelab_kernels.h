#ifndef SPACELAB_KERNELS_H
#define SPACELAB_KERNELS_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* High-speed 2D N-Body Velocity Verlet integrator (matches spacelab.core.integrators). */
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
);

/* Deterministic zero-allocation PID controller step with integral anti-windup. */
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
);

/* Two-state (angle/position + rate) 1D Kalman filter state. */
typedef struct {
    double x;
    double v;
    double p00, p01, p10, p11;
    double q_pos;
    double q_vel;
    double r_meas;
} sl_kalman1d_t;

void sl_kalman1d_init(sl_kalman1d_t *kf, double x0, double v0, double q_pos, double q_vel, double r_meas);
void sl_kalman1d_step(sl_kalman1d_t *kf, double dt, double accel, double measurement);

/* CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF) for telemetry integrity. */
uint16_t sl_crc16_ccitt(const uint8_t *data, size_t len);

/* CCSDS-inspired binary telemetry framing (zero heap allocation). */
#define SL_CCSDS_SYNC        0x1ACFFC1DU
#define SL_CCSDS_HEADER_LEN  10U
#define SL_CCSDS_TRAILER_LEN 2U

/* Returns total frame bytes written, or 0 on buffer overflow / invalid args. */
size_t sl_ccsds_pack(
    uint16_t apid,
    uint16_t seq,
    const uint8_t *payload,
    uint16_t payload_len,
    uint8_t *out_buf,
    size_t out_cap
);

/* Unpacks frame; returns 1 if valid & CRC matches, 0 if CRC mismatch, -1 if malformed. */
int sl_ccsds_unpack(
    const uint8_t *frame,
    size_t frame_len,
    uint16_t *apid_out,
    uint16_t *seq_out,
    const uint8_t **payload_out,
    uint16_t *payload_len_out
);

#ifdef __cplusplus
}
#endif

#endif /* SPACELAB_KERNELS_H */
