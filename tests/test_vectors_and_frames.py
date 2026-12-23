"""Tests for 2D/3D vectors, quaternions, and spacecraft reference frames."""
import math
import unittest

from spacelab.core.vec import Quaternion, Vec2, Vec3, eci_to_lvlh_basis


class TestVectorsAndQuaternions(unittest.TestCase):
    def test_vec2_operations(self) -> None:
        a = Vec2(3.0, 4.0)
        b = Vec2(-4.0, 3.0)
        self.assertAlmostEqual(a.mag(), 5.0)
        self.assertAlmostEqual(a.dot(b), 0.0)
        self.assertAlmostEqual(a.cross(b), 25.0)
        rot = Vec2(1.0, 0.0).rotate(math.pi / 2.0)
        self.assertAlmostEqual(rot.x, 0.0, places=9)
        self.assertAlmostEqual(rot.y, 1.0, places=9)

    def test_vec3_cross_and_norm(self) -> None:
        x = Vec3(1.0, 0.0, 0.0)
        y = Vec3(0.0, 1.0, 0.0)
        z = x.cross(y)
        self.assertAlmostEqual(z.z, 1.0)
        self.assertAlmostEqual(Vec3(2.0, -3.0, 6.0).mag(), 7.0)

    def test_quaternion_rotation_and_euler_roundtrip(self) -> None:
        q = Quaternion.from_axis_angle(Vec3(0.0, 0.0, 1.0), math.pi / 2.0)
        v_rot = q.rotate_vec3(Vec3(1.0, 0.0, 0.0))
        self.assertAlmostEqual(v_rot.x, 0.0, places=7)
        self.assertAlmostEqual(v_rot.y, 1.0, places=7)
        self.assertAlmostEqual(v_rot.z, 0.0, places=7)

        q2 = Quaternion.from_euler_zyx(0.3, -0.4, 0.7)
        r, p, y = q2.to_euler_zyx()
        self.assertAlmostEqual(r, 0.3, places=6)
        self.assertAlmostEqual(p, -0.4, places=6)
        self.assertAlmostEqual(y, 0.7, places=6)

        err = q2.error_to(q2)
        self.assertAlmostEqual(err.w, 1.0, places=7)

    def test_lvlh_basis(self) -> None:
        r = Vec2(7_000_000.0, 0.0)
        v = Vec2(0.0, 7_500.0)
        radial, prograde = eci_to_lvlh_basis(r, v)
        self.assertAlmostEqual(radial.dot(prograde), 0.0, places=9)
        self.assertAlmostEqual(radial.x, 1.0, places=9)
        self.assertAlmostEqual(prograde.y, 1.0, places=9)


if __name__ == "__main__":
    unittest.main()
