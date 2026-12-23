"""Feedback control (PID), 1D Kalman filtering, and 3-axis Spacecraft ADCS.

Learning highlights:
  - PID Controller:
      u(t) = Kp * e(t) + Ki * integral(e) + Kd * de/dt
    Includes integral anti-windup clamping so actuators don't saturate and
    cause massive overshoot!
  - Euler's Rotational Equations (rigid body):
      I * omega_dot + omega x (I * omega + h_wheels) = tau_external - tau_wheels
  - Reaction Wheels exchange internal angular momentum with the spacecraft
    without burning fuel — until they hit max RPM ("saturation"), at which
    point RCS cold-gas thrusters fire to dump momentum ("desaturation")!
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Tuple

from spacelab.core.vec import Quaternion, Vec3


@dataclass
class PIDController:
    """Reusable PID controller with anti-windup and per-term telemetry."""

    kp: float
    ki: float = 0.0
    kd: float = 0.0
    out_min: float = -1.0
    out_max: float = 1.0
    integral_limit: float = 10.0

    integral: float = 0.0
    prev_error: float = 0.0
    initialized: bool = False
    last_terms: Tuple[float, float, float] = (0.0, 0.0, 0.0)

    def reset(self) -> None:
        self.integral = 0.0
        self.prev_error = 0.0
        self.initialized = False
        self.last_terms = (0.0, 0.0, 0.0)

    def update(self, error: float, dt: float, derivative_override: float | None = None) -> float:
        """Compute clamped control signal from error = setpoint - measurement."""
        if dt <= 0.0:
            return 0.0

        p_term = self.kp * error

        self.integral = max(
            -self.integral_limit,
            min(self.integral_limit, self.integral + error * dt),
        )
        i_term = self.ki * self.integral

        if derivative_override is not None:
            d_err = derivative_override
        elif not self.initialized:
            d_err = 0.0
            self.initialized = True
        else:
            d_err = (error - self.prev_error) / dt
        self.prev_error = error
        d_term = self.kd * d_err

        self.last_terms = (p_term, i_term, d_term)
        raw = p_term + i_term + d_term
        return max(self.out_min, min(self.out_max, raw))


@dataclass
class KalmanFilter1D:
    """Two-state (angle/position + rate) linear Kalman filter for noisy spacecraft sensors."""

    x: float = 0.0  # estimated position/angle
    v: float = 0.0  # estimated velocity/angular rate
    p00: float = 1.0
    p01: float = 0.0
    p10: float = 0.0
    p11: float = 1.0
    q_pos: float = 1e-4  # process noise variance (position)
    q_vel: float = 1e-3  # process noise variance (rate)
    r_meas: float = 0.05  # measurement noise variance

    def predict(self, dt: float, accel: float = 0.0) -> Tuple[float, float]:
        """Time update using kinematic model."""
        self.x += self.v * dt + 0.5 * accel * dt * dt
        self.v += accel * dt

        # P = F P F^T + Q, where F = [[1, dt], [0, 1]]
        p00 = self.p00 + dt * (self.p10 + self.p01) + dt * dt * self.p11 + self.q_pos
        p01 = self.p01 + dt * self.p11
        p10 = self.p10 + dt * self.p11
        p11 = self.p11 + self.q_vel
        self.p00, self.p01, self.p10, self.p11 = p00, p01, p10, p11
        return self.x, self.v

    def update(self, measurement: float) -> Tuple[float, float]:
        """Measurement update fusing noisy sensor reading."""
        innovation = measurement - self.x
        s = self.p00 + self.r_meas
        if s <= 1e-12:
            return self.x, self.v
        k0 = self.p00 / s
        k1 = self.p10 / s

        self.x += k0 * innovation
        self.v += k1 * innovation

        p00 = (1.0 - k0) * self.p00
        p01 = (1.0 - k0) * self.p01
        p10 = self.p10 - k1 * self.p00
        p11 = self.p11 - k1 * self.p01
        self.p00, self.p01, self.p10, self.p11 = p00, p01, p10, p11
        return self.x, self.v


@dataclass
class SpacecraftADCS:
    """3-axis Attitude Determination & Control System (CubeSat / SmallSat model).

    Actuators:
      - 3 orthogonal Reaction Wheels (zero propellant, bounded torque & momentum)
      - 3-axis Cold-Gas RCS Thrusters (used for rapid slews or wheel desaturation)
    """

    inertia: Vec3 = field(default_factory=lambda: Vec3(0.42, 0.38, 0.55))  # kg*m^2
    attitude: Quaternion = field(default_factory=Quaternion)
    omega: Vec3 = field(default_factory=Vec3)  # body angular velocity (rad/s)
    target: Quaternion = field(default_factory=Quaternion)

    # Reaction wheels (angular momentum stored in each wheel, N*m*s)
    wheel_h: Vec3 = field(default_factory=Vec3)
    wheel_max_torque: float = 0.08  # N*m per axis
    wheel_max_h: float = 0.45  # N*m*s per axis (saturation limit!)

    # Cold-gas RCS thrusters
    rcs_max_torque: float = 0.35  # N*m per axis
    rcs_fuel_kg: float = 2.0
    rcs_isp: float = 65.0
    rcs_lever_arm: float = 0.35  # m

    # Controller gains & modes
    kp: float = 0.45
    kd: float = 0.65
    mode: str = "RW_POINT"  # "MANUAL", "RW_POINT", "DETUMBLE", "DESATURATE"
    disturbance_torque: Vec3 = field(default_factory=Vec3)

    # Last-step telemetry
    last_rw_torque: Vec3 = field(default_factory=Vec3)
    last_rcs_torque: Vec3 = field(default_factory=Vec3)
    time: float = 0.0

    def pointing_error_deg(self) -> float:
        """Total angular error between current and target attitude in degrees."""
        q_err = self.attitude.error_to(self.target)
        angle = 2.0 * math.acos(max(-1.0, min(1.0, q_err.w)))
        return math.degrees(angle)

    def wheel_saturation_fracs(self) -> Tuple[float, float, float]:
        return (
            self.wheel_h.x / self.wheel_max_h,
            self.wheel_h.y / self.wheel_max_h,
            self.wheel_h.z / self.wheel_max_h,
        )

    def _clamp_axis(self, val: float, limit: float) -> float:
        return max(-limit, min(limit, val))

    def step(self, dt: float, manual_rcs: Vec3 = Vec3()) -> dict:
        """Advance rigid-body rotational dynamics and ADCS actuators by dt seconds."""
        rw_cmd = Vec3()  # torque applied TO the spacecraft body by wheels
        rcs_cmd = manual_rcs

        if self.mode == "RW_POINT":
            q_err = self.attitude.error_to(self.target)
            # Quaternion feedback: tau = +2 * kp * q_err_vec - kd * omega
            e_vec = Vec3(q_err.x, q_err.y, q_err.z) * 2.0
            desired = e_vec * self.kp - self.omega * self.kd
            rw_cmd = Vec3(
                self._clamp_axis(desired.x, self.wheel_max_torque),
                self._clamp_axis(desired.y, self.wheel_max_torque),
                self._clamp_axis(desired.z, self.wheel_max_torque),
            )
        elif self.mode == "DETUMBLE":
            # B-dot-like rate damping: drive angular velocity omega -> 0
            desired = -self.omega * (self.kd * 1.3)
            rw_cmd = Vec3(
                self._clamp_axis(desired.x, self.wheel_max_torque),
                self._clamp_axis(desired.y, self.wheel_max_torque),
                self._clamp_axis(desired.z, self.wheel_max_torque),
            )
        elif self.mode == "DESATURATE":
            # Spin wheels back toward 0 while RCS fires equal & opposite external torque
            # to hold spacecraft attitude steady!
            # Since dH_w/dt = -tau_rw_on_body, applying +wheel_h torque on the body
            # drains stored wheel angular momentum toward zero.
            unload = self.wheel_h * 0.85
            rw_cmd = Vec3(
                self._clamp_axis(unload.x, self.wheel_max_torque),
                self._clamp_axis(unload.y, self.wheel_max_torque),
                self._clamp_axis(unload.z, self.wheel_max_torque),
            )
            # External RCS counters wheel unloading torque + holds target attitude
            q_err = self.attitude.error_to(self.target)
            hold = Vec3(q_err.x, q_err.y, q_err.z) * (2.0 * self.kp) - self.omega * self.kd
            rcs_cmd = rcs_cmd + (hold - rw_cmd)

        # Enforce reaction wheel momentum saturation:
        # Wheel gains momentum dH_w/dt = -tau_rw_on_body
        actual_rw = [0.0, 0.0, 0.0]
        new_wh = [self.wheel_h.x, self.wheel_h.y, self.wheel_h.z]
        cmd_list = [rw_cmd.x, rw_cmd.y, rw_cmd.z]
        for i in range(3):
            proposed_h = new_wh[i] - cmd_list[i] * dt
            if proposed_h > self.wheel_max_h:
                actual_rw[i] = -(self.wheel_max_h - new_wh[i]) / dt if dt > 0 else 0.0
                new_wh[i] = self.wheel_max_h
            elif proposed_h < -self.wheel_max_h:
                actual_rw[i] = -(-self.wheel_max_h - new_wh[i]) / dt if dt > 0 else 0.0
                new_wh[i] = -self.wheel_max_h
            else:
                actual_rw[i] = cmd_list[i]
                new_wh[i] = proposed_h

        rw_torque = Vec3(*actual_rw)
        self.wheel_h = Vec3(*new_wh)

        # Enforce RCS torque limits and cold-gas fuel consumption
        rcs_torque = Vec3(
            self._clamp_axis(rcs_cmd.x, self.rcs_max_torque),
            self._clamp_axis(rcs_cmd.y, self.rcs_max_torque),
            self._clamp_axis(rcs_cmd.z, self.rcs_max_torque),
        )
        if self.rcs_fuel_kg <= 0.0:
            rcs_torque = Vec3()
        else:
            total_rcs_mag = abs(rcs_torque.x) + abs(rcs_torque.y) + abs(rcs_torque.z)
            if total_rcs_mag > 0.0:
                force_n = total_rcs_mag / max(0.05, self.rcs_lever_arm)
                fuel_used = (force_n / (self.rcs_isp * 9.80665)) * dt
                self.rcs_fuel_kg = max(0.0, self.rcs_fuel_kg - fuel_used)

        # Euler's rotational equation with gyroscopic coupling + wheel angular momentum:
        #   I * omega_dot = tau_ext + tau_rw - omega x (I*omega + h_wheels)
        h_body = Vec3(
            self.inertia.x * self.omega.x,
            self.inertia.y * self.omega.y,
            self.inertia.z * self.omega.z,
        )
        gyro = self.omega.cross(h_body + self.wheel_h)
        tau_net = self.disturbance_torque + rcs_torque + rw_torque - gyro

        omega_dot = Vec3(
            tau_net.x / self.inertia.x,
            tau_net.y / self.inertia.y,
            tau_net.z / self.inertia.z,
        )
        self.omega = self.omega + omega_dot * dt

        # RK4 integration of quaternion kinematics q_dot = 0.5 * q * (0, omega)
        q = self.attitude
        k1 = q.derivative(self.omega)
        q2 = Quaternion(q.w + 0.5 * dt * k1.w, q.x + 0.5 * dt * k1.x, q.y + 0.5 * dt * k1.y, q.z + 0.5 * dt * k1.z)
        k2 = q2.derivative(self.omega)
        q3 = Quaternion(q.w + 0.5 * dt * k2.w, q.x + 0.5 * dt * k2.x, q.y + 0.5 * dt * k2.y, q.z + 0.5 * dt * k2.z)
        k3 = q3.derivative(self.omega)
        q4 = Quaternion(q.w + dt * k3.w, q.x + dt * k3.x, q.y + dt * k3.y, q.z + dt * k3.z)
        k4 = q4.derivative(self.omega)
        self.attitude = Quaternion(
            q.w + (dt / 6.0) * (k1.w + 2 * k2.w + 2 * k3.w + k4.w),
            q.x + (dt / 6.0) * (k1.x + 2 * k2.x + 2 * k3.x + k4.x),
            q.y + (dt / 6.0) * (k1.y + 2 * k2.y + 2 * k3.y + k4.y),
            q.z + (dt / 6.0) * (k1.z + 2 * k2.z + 2 * k3.z + k4.z),
        ).normalized()

        self.last_rw_torque = rw_torque
        self.last_rcs_torque = rcs_torque
        self.time += dt

        roll, pitch, yaw = self.attitude.to_euler_zyx()
        return {
            "time": self.time,
            "mode": self.mode,
            "roll_deg": math.degrees(roll),
            "pitch_deg": math.degrees(pitch),
            "yaw_deg": math.degrees(yaw),
            "omega_deg_s": [math.degrees(self.omega.x), math.degrees(self.omega.y), math.degrees(self.omega.z)],
            "pointing_error_deg": self.pointing_error_deg(),
            "wheel_sat": list(self.wheel_saturation_fracs()),
            "rcs_fuel_kg": self.rcs_fuel_kg,
            "rw_torque": list(rw_torque.as_tuple()),
            "rcs_torque": list(rcs_torque.as_tuple()),
        }
