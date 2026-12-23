/*
 * test_kernels.c — Native C11 unit test suite for libspacelab kernels.
 */
#include "spacelab_kernels.h"

#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

static void test_nbody_energy_conservation(void) {
    /* Circular two-body orbit with G=1, M=100, m=1e-4, r=10, v=sqrt(100/10) */
    double m[2] = {100.0, 1e-4};
    double x[2] = {0.0, 10.0};
    double y[2] = {0.0, 0.0};
    double vx[2] = {0.0, 0.0};
    double vy[2] = {0.0, sqrt(10.0)};

    const double e0 = 0.5 * m[1] * (vx[1] * vx[1] + vy[1] * vy[1]) - (1.0 * m[0] * m[1] / 10.0);
    sl_nbody_verlet_steps(2, m, x, y, vx, vy, 0.01, 2000, 1.0, 0.0);

    const double dx = x[1] - x[0];
    const double dy = y[1] - y[0];
    const double r = sqrt(dx * dx + dy * dy);
    const double v2 = (vx[1] - vx[0]) * (vx[1] - vx[0]) + (vy[1] - vy[0]) * (vy[1] - vy[0]);
    const double e1 = 0.5 * m[1] * v2 - (1.0 * m[0] * m[1] / r);
    const double rel_err = fabs((e1 - e0) / e0);

    assert(rel_err < 1e-4);
    printf("  [PASS] nbody_energy_conservation (rel_err=%.3e)\n", rel_err);
}

static void test_pid_convergence(void) {
    double pos = 0.0, vel = 0.0, target = 10.0;
    double integral = 0.0, prev_err = 0.0;
    int init = 0;
    const double dt = 0.02;

    for (int i = 0; i < 600; ++i) {
        double u = sl_pid_step(1.8, 0.15, 1.4, target - pos, dt, -10.0, 10.0, 5.0, &integral, &prev_err, &init);
        vel += u * dt;
        pos += vel * dt;
    }
    assert(fabs(target - pos) < 0.05);
    assert(fabs(vel) < 0.05);
    printf("  [PASS] pid_convergence (final pos=%.4f, vel=%.4f)\n", pos, vel);
}

static void test_kalman_filter(void) {
    sl_kalman1d_t kf;
    sl_kalman1d_init(&kf, 0.0, 0.0, 1e-4, 1e-3, 0.25);
    double true_x = 0.0;
    const double true_v = 2.0;
    const double dt = 0.05;
    for (int i = 0; i < 200; ++i) {
        true_x += true_v * dt;
        double noise = ((i % 2 == 0) ? 0.35 : -0.35);
        sl_kalman1d_step(&kf, dt, 0.0, true_x + noise);
    }
    assert(fabs(kf.x - true_x) < 0.25);
    assert(fabs(kf.v - true_v) < 0.25);
    printf("  [PASS] kalman_filter (est_x=%.3f true_x=%.3f est_v=%.3f)\n", kf.x, true_x, kf.v);
}

static void test_ccsds_framing_and_crc(void) {
    /* Standard CRC-16/CCITT-FALSE check vector: "123456789" -> 0x29B1 */
    const uint8_t vec[] = "123456789";
    const uint16_t c = sl_crc16_ccitt(vec, 9);
    assert(c == 0x29B1U);

    const uint8_t payload[] = "SGL-YOGA-83QR-TELEM";
    uint8_t buf[128];
    size_t n = sl_ccsds_pack(0x123U, 42U, payload, (uint16_t)strlen((const char *)payload), buf, sizeof(buf));
    assert(n == SL_CCSDS_HEADER_LEN + strlen((const char *)payload) + SL_CCSDS_TRAILER_LEN);

    uint16_t apid = 0, seq = 0, plen = 0;
    const uint8_t *pout = NULL;
    int rc = sl_ccsds_unpack(buf, n, &apid, &seq, &pout, &plen);
    assert(rc == 1);
    assert(apid == 0x123U && seq == 42U && (size_t)plen == strlen((const char *)payload));
    assert(memcmp(pout, payload, plen) == 0);

    /* Flip a single bit in payload -> CRC must detect corruption! */
    buf[SL_CCSDS_HEADER_LEN + 3] ^= 0x04U;
    int bad_rc = sl_ccsds_unpack(buf, n, &apid, &seq, &pout, &plen);
    assert(bad_rc == 0);
    printf("  [PASS] ccsds_framing_and_crc (check=0x%04X, bit-flip caught)\n", c);
}

int main(void) {
    printf("Running C11 flight kernel unit tests...\n");
    test_nbody_energy_conservation();
    test_pid_convergence();
    test_kalman_filter();
    test_ccsds_framing_and_crc();
    printf("All C11 kernel tests passed!\n");
    return 0;
}
