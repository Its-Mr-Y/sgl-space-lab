"""2D/3D vectors, unit quaternions, and spacecraft reference frames.

Learning notes:
  - A vector has magnitude and direction; thrust, velocity, gravity, and
    angular momentum are all vectors.
  - Dot product (a . b) measures alignment: thrust along velocity adds
    kinetic energy most efficiently (the Oberth effect!).
  - Cross product (a x b) produces torque (r x F) and specific angular
    momentum (h = r x v), which stays constant in a central gravity field.
  - Unit quaternions represent 3D spacecraft attitude without gimbal lock
    (unlike Euler angles when pitch reaches +/- 90 degrees).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Tuple


@dataclass(frozen=True, slots=True)
class Vec2:
    """Immutable 2D Euclidean vector."""

    x: float = 0.0
    y: float = 0.0

    def __add__(self, other: Vec2) -> Vec2:
        return Vec2(self.x + other.x, self.y + other.y)

    def __sub__(self, other: Vec2) -> Vec2:
        return Vec2(self.x - other.x, self.y - other.y)

    def __neg__(self) -> Vec2:
        return Vec2(-self.x, -self.y)

    def __mul__(self, scalar: float) -> Vec2:
        return Vec2(self.x * scalar, self.y * scalar)

    def __rmul__(self, scalar: float) -> Vec2:
        return Vec2(self.x * scalar, self.y * scalar)

    def __truediv__(self, scalar: float) -> Vec2:
        return Vec2(self.x / scalar, self.y / scalar)

    def dot(self, other: Vec2) -> float:
        return self.x * other.x + self.y * other.y

    def cross(self, other: Vec2) -> float:
        """2D scalar cross product (z-component of 3D cross product)."""
        return self.x * other.y - self.y * other.x

    def mag_sq(self) -> float:
        return self.x * self.x + self.y * self.y

    def mag(self) -> float:
        return math.hypot(self.x, self.y)

    def normalized(self) -> Vec2:
        m = self.mag()
        if m == 0.0:
            return Vec2(0.0, 0.0)
        return Vec2(self.x / m, self.y / m)

    def perp(self) -> Vec2:
        """90-degree counter-clockwise perpendicular vector."""
        return Vec2(-self.y, self.x)

    def rotate(self, radians: float) -> Vec2:
        c = math.cos(radians)
        s = math.sin(radians)
        return Vec2(self.x * c - self.y * s, self.x * s + self.y * c)

    def angle(self) -> float:
        return math.atan2(self.y, self.x)

    def angle_to(self, other: Vec2) -> float:
        """Signed angle from self to other in [-pi, pi]."""
        return math.atan2(self.cross(other), self.dot(other))

    def distance_to(self, other: Vec2) -> float:
        return math.hypot(self.x - other.x, self.y - other.y)

    def project_onto(self, other: Vec2) -> Vec2:
        denom = other.mag_sq()
        if denom == 0.0:
            return Vec2(0.0, 0.0)
        return other * (self.dot(other) / denom)

    def clamp_mag(self, max_mag: float) -> Vec2:
        m = self.mag()
        if m > max_mag and m > 0.0:
            return self * (max_mag / m)
        return self

    def as_tuple(self) -> Tuple[float, float]:
        return (self.x, self.y)

    @staticmethod
    def from_polar(magnitude: float, angle_rad: float) -> Vec2:
        return Vec2(magnitude * math.cos(angle_rad), magnitude * math.sin(angle_rad))


@dataclass(frozen=True, slots=True)
class Vec3:
    """Immutable 3D Euclidean vector."""

    x: float = 0.0
    y: float = 0.0
    z: float = 0.0

    def __add__(self, other: Vec3) -> Vec3:
        return Vec3(self.x + other.x, self.y + other.y, self.z + other.z)

    def __sub__(self, other: Vec3) -> Vec3:
        return Vec3(self.x - other.x, self.y - other.y, self.z - other.z)

    def __neg__(self) -> Vec3:
        return Vec3(-self.x, -self.y, -self.z)

    def __mul__(self, scalar: float) -> Vec3:
        return Vec3(self.x * scalar, self.y * scalar, self.z * scalar)

    def __rmul__(self, scalar: float) -> Vec3:
        return Vec3(self.x * scalar, self.y * scalar, self.z * scalar)

    def __truediv__(self, scalar: float) -> Vec3:
        return Vec3(self.x / scalar, self.y / scalar, self.z / scalar)

    def dot(self, other: Vec3) -> float:
        return self.x * other.x + self.y * other.y + self.z * other.z

    def cross(self, other: Vec3) -> Vec3:
        return Vec3(
            self.y * other.z - self.z * other.y,
            self.z * other.x - self.x * other.z,
            self.x * other.y - self.y * other.x,
        )

    def mag_sq(self) -> float:
        return self.x * self.x + self.y * self.y + self.z * self.z

    def mag(self) -> float:
        return math.sqrt(self.mag_sq())

    def normalized(self) -> Vec3:
        m = self.mag()
        if m == 0.0:
            return Vec3(0.0, 0.0, 0.0)
        return Vec3(self.x / m, self.y / m, self.z / m)

    def distance_to(self, other: Vec3) -> float:
        return (self - other).mag()

    def clamp_mag(self, max_mag: float) -> Vec3:
        m = self.mag()
        if m > max_mag and m > 0.0:
            return self * (max_mag / m)
        return self

    def as_tuple(self) -> Tuple[float, float, float]:
        return (self.x, self.y, self.z)


@dataclass(frozen=True, slots=True)
class Quaternion:
    """Unit quaternion (w, x, y, z) representing 3D body-to-inertial rotation.

    Convention: Hamilton product, scalar-first (w + xi + yj + zk).
    Rotating a body-frame vector v_body into the inertial frame:
        v_inertial = q * (0, v_body) * q_conj
    """

    w: float = 1.0
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0

    def norm(self) -> float:
        return math.sqrt(self.w * self.w + self.x * self.x + self.y * self.y + self.z * self.z)

    def normalized(self) -> Quaternion:
        n = self.norm()
        if n == 0.0:
            return Quaternion(1.0, 0.0, 0.0, 0.0)
        inv = 1.0 / n
        return Quaternion(self.w * inv, self.x * inv, self.y * inv, self.z * inv)

    def conjugate(self) -> Quaternion:
        return Quaternion(self.w, -self.x, -self.y, -self.z)

    def __mul__(self, other: Quaternion) -> Quaternion:
        """Hamilton quaternion product."""
        return Quaternion(
            self.w * other.w - self.x * other.x - self.y * other.y - self.z * other.z,
            self.w * other.x + self.x * other.w + self.y * other.z - self.z * other.y,
            self.w * other.y - self.x * other.z + self.y * other.w + self.z * other.x,
            self.w * other.z + self.x * other.y - self.y * other.x + self.z * other.w,
        )

    def rotate_vec3(self, v: Vec3) -> Vec3:
        """Rotate 3D vector v by this unit quaternion (fast Rodrigues form)."""
        q_vec = Vec3(self.x, self.y, self.z)
        t = q_vec.cross(v) * 2.0
        return v + t * self.w + q_vec.cross(t)

    def inverse_rotate_vec3(self, v: Vec3) -> Vec3:
        """Rotate an inertial vector into the spacecraft body frame."""
        return self.conjugate().rotate_vec3(v)

    def derivative(self, omega_body: Vec3) -> Quaternion:
        """Quaternion kinematic differential equation: q_dot = 0.5 * q * (0, omega_body)."""
        omega_q = Quaternion(0.0, omega_body.x, omega_body.y, omega_body.z)
        prod = self * omega_q
        return Quaternion(0.5 * prod.w, 0.5 * prod.x, 0.5 * prod.y, 0.5 * prod.z)

    def to_euler_zyx(self) -> Tuple[float, float, float]:
        """Convert to (roll_x, pitch_y, yaw_z) in radians."""
        w, x, y, z = self.normalized().as_tuple()
        sinr_cosp = 2.0 * (w * x + y * z)
        cosr_cosp = 1.0 - 2.0 * (x * x + y * y)
        roll = math.atan2(sinr_cosp, cosr_cosp)

        sinp = max(-1.0, min(1.0, 2.0 * (w * y - z * x)))
        pitch = math.asin(sinp)

        siny_cosp = 2.0 * (w * z + x * y)
        cosy_cosp = 1.0 - 2.0 * (y * y + z * z)
        yaw = math.atan2(siny_cosp, cosy_cosp)
        return (roll, pitch, yaw)

    def as_tuple(self) -> Tuple[float, float, float, float]:
        return (self.w, self.x, self.y, self.z)

    @staticmethod
    def from_axis_angle(axis: Vec3, angle_rad: float) -> Quaternion:
        u = axis.normalized()
        half = 0.5 * angle_rad
        s = math.sin(half)
        return Quaternion(math.cos(half), u.x * s, u.y * s, u.z * s).normalized()

    @staticmethod
    def from_euler_zyx(roll: float, pitch: float, yaw: float) -> Quaternion:
        """Build quaternion from roll (X), pitch (Y), yaw (Z) radians."""
        cr, sr = math.cos(0.5 * roll), math.sin(0.5 * roll)
        cp, sp = math.cos(0.5 * pitch), math.sin(0.5 * pitch)
        cy, sy = math.cos(0.5 * yaw), math.sin(0.5 * yaw)
        return Quaternion(
            cr * cp * cy + sr * sp * sy,
            sr * cp * cy - cr * sp * sy,
            cr * sp * cy + sr * cp * sy,
            cr * cp * sy - sr * sp * cy,
        ).normalized()

    def error_to(self, target: Quaternion) -> Quaternion:
        """Shortest-path error quaternion q_err = q_current^-1 * q_target (w >= 0)."""
        q_err = self.conjugate() * target
        if q_err.w < 0.0:
            q_err = Quaternion(-q_err.w, -q_err.x, -q_err.y, -q_err.z)
        return q_err.normalized()


def eci_to_lvlh_basis(r: Vec2, v: Vec2) -> Tuple[Vec2, Vec2]:
    """Return 2D local-vertical / local-horizontal basis: (radial_out, prograde_tangent).

    - radial_out: unit vector pointing directly away from the central body
    - prograde:   unit vector pointing along the velocity vector (burning here
                  raises the opposite side of your orbit!)
    """
    radial = r.normalized()
    prograde = v.normalized() if v.mag_sq() > 0.0 else radial.perp()
    return radial, prograde
