import math
import unittest
from types import SimpleNamespace

from src.core.assembly_joints import (
    _mat_vec,
    _rotation_xyz,
    align_part_to_joint_datums,
    drive_part_at_joint_datum,
)


class AssemblyJointHelperTests(unittest.TestCase):
    def assertVecAlmostEqual(self, actual, expected, places=6):
        self.assertEqual(len(actual), len(expected))
        for a, e in zip(actual, expected):
            self.assertAlmostEqual(float(a), float(e), places=places)

    def test_commit_aligns_selected_datum_point_and_opposes_normals(self):
        part = SimpleNamespace(position_mm=[100.0, 0.0, 0.0], rotation_deg=[0.0, 0.0, 0.0])
        datum_a = {"origin": [10.0, 0.0, 0.0], "normal": [0.0, 0.0, 1.0]}
        datum_b = {"origin": [110.0, 0.0, 0.0], "normal": [0.0, 1.0, 0.0]}

        result = align_part_to_joint_datums(part, datum_a, datum_b)

        local_from_part_origin = [10.0, 0.0, 0.0]
        world_offset = _mat_vec(_rotation_xyz(part.rotation_deg), local_from_part_origin)
        mapped_b_origin = [part.position_mm[i] + world_offset[i] for i in range(3)]
        mapped_b_normal = _mat_vec(_rotation_xyz(part.rotation_deg), datum_b["normal"])
        self.assertVecAlmostEqual(mapped_b_origin, datum_a["origin"])
        self.assertVecAlmostEqual(mapped_b_normal, [0.0, 0.0, -1.0])
        self.assertVecAlmostEqual(result["anchor_mm"], datum_a["origin"])

    def test_commit_applies_offset_along_selected_a_datum_normal(self):
        part = SimpleNamespace(position_mm=[0.0, 0.0, 0.0], rotation_deg=[0.0, 0.0, 0.0])
        a = {"origin": [5.0, 6.0, 7.0], "normal": [0.0, 1.0, 0.0]}
        b = {"origin": [0.0, 0.0, 0.0], "normal": [0.0, 1.0, 0.0]}
        normal_result = align_part_to_joint_datums(part, a, b, offset_mm=12.5)
        self.assertVecAlmostEqual(normal_result["anchor_mm"], [5.0, 18.5, 7.0])

    def test_flip_makes_datum_normals_parallel(self):
        part = SimpleNamespace(position_mm=[0.0, 0.0, 0.0], rotation_deg=[0.0, 0.0, 0.0])
        a = {"origin": [0.0, 0.0, 0.0], "normal": [0.0, 0.0, 1.0]}
        b = {"origin": [10.0, 0.0, 0.0], "normal": [0.0, 1.0, 0.0]}
        align_part_to_joint_datums(part, a, b, flip=True)
        mapped = _mat_vec(_rotation_xyz(part.rotation_deg), b["normal"])
        self.assertVecAlmostEqual(mapped, [0.0, 0.0, 1.0])

    def test_invalid_zero_datum_normal_is_rejected(self):
        part = SimpleNamespace(position_mm=[0.0, 0.0, 0.0], rotation_deg=[0.0, 0.0, 0.0])
        with self.assertRaisesRegex(ValueError, "non-zero"):
            align_part_to_joint_datums(
                part,
                {"origin": [0, 0, 0], "normal": [0, 0, 0]},
                {"origin": [0, 0, 0], "normal": [0, 0, 1]},
            )

    def test_slider_drive_is_absolute_from_committed_base_pose(self):
        part = SimpleNamespace(position_mm=[0.0, 0.0, 0.0], rotation_deg=[0.0, 0.0, 0.0])
        joint = {
            "joint_type": "slider",
            "base_position_mm": [20.0, 30.0, 40.0],
            "base_rotation_deg": [1.0, 2.0, 3.0],
            "axis": [0.0, 0.0, 1.0],
            "anchor_mm": [20.0, 30.0, 40.0],
        }
        drive_part_at_joint_datum(part, joint, 15.0)
        self.assertVecAlmostEqual(part.position_mm, [20.0, 30.0, 55.0])
        drive_part_at_joint_datum(part, joint, 35.0)
        self.assertVecAlmostEqual(part.position_mm, [20.0, 30.0, 75.0])
        self.assertVecAlmostEqual(part.rotation_deg, [1.0, 2.0, 3.0])

    def test_revolute_drive_rotates_part_about_world_joint_anchor(self):
        part = SimpleNamespace(position_mm=[10.0, 0.0, 0.0], rotation_deg=[0.0, 0.0, 0.0])
        joint = {
            "joint_type": "revolute",
            "base_position_mm": [10.0, 0.0, 0.0],
            "base_rotation_deg": [0.0, 0.0, 0.0],
            "axis": [0.0, 0.0, 1.0],
            "anchor_mm": [0.0, 0.0, 0.0],
        }
        result = drive_part_at_joint_datum(part, joint, 90.0)
        self.assertTrue(result["driven"])
        self.assertVecAlmostEqual(part.position_mm, [0.0, 10.0, 0.0])

    def test_cylindrical_joint_drives_about_its_axis(self):
        part = SimpleNamespace(position_mm=[10.0, 0.0, 0.0], rotation_deg=[0.0, 0.0, 0.0])
        joint = {
            "joint_type": "cylindrical",
            "base_position_mm": [10.0, 0.0, 0.0],
            "base_rotation_deg": [0.0, 0.0, 0.0],
            "axis": [0.0, 0.0, 1.0],
            "anchor_mm": [0.0, 0.0, 0.0],
        }
        result = drive_part_at_joint_datum(part, joint, 90.0)
        self.assertTrue(result["driven"])
        self.assertVecAlmostEqual(part.position_mm, [0.0, 10.0, 0.0])

    def test_pin_slot_joint_drives_along_its_axis(self):
        part = SimpleNamespace(position_mm=[0.0, 0.0, 0.0], rotation_deg=[0.0, 0.0, 0.0])
        joint = {
            "joint_type": "pin_slot",
            "base_position_mm": [1.0, 2.0, 3.0],
            "base_rotation_deg": [0.0, 0.0, 0.0],
            "axis": [1.0, 0.0, 0.0],
            "anchor_mm": [1.0, 2.0, 3.0],
        }
        result = drive_part_at_joint_datum(part, joint, 25.4)
        self.assertTrue(result["driven"])
        self.assertVecAlmostEqual(part.position_mm, [26.4, 2.0, 3.0])

    def test_rigid_joint_has_no_scalar_drive(self):
        part = SimpleNamespace(position_mm=[1.0, 2.0, 3.0], rotation_deg=[4.0, 5.0, 6.0])
        joint = {"joint_type": "rigid", "base_position_mm": [0, 0, 0], "base_rotation_deg": [0, 0, 0], "axis": [0, 0, 1]}
        result = drive_part_at_joint_datum(part, joint, 90.0)
        self.assertFalse(result["driven"])
        self.assertVecAlmostEqual(part.position_mm, [1, 2, 3])

    def test_joint_drive_rejects_non_finite_value(self):
        part = SimpleNamespace(position_mm=[0.0, 0.0, 0.0], rotation_deg=[0.0, 0.0, 0.0])
        joint = {"joint_type": "slider", "base_position_mm": [0, 0, 0], "base_rotation_deg": [0, 0, 0], "axis": [1, 0, 0]}
        with self.assertRaisesRegex(ValueError, "finite"):
            drive_part_at_joint_datum(part, joint, math.inf)


if __name__ == "__main__":
    unittest.main()
