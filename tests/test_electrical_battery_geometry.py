import tempfile
import unittest
from pathlib import Path

import cadquery as cq
from src.truckcad.electrical.battery_geometry import build_prismatic_cell, build_prismatic_module

class PrismaticBatteryGeometryTests(unittest.TestCase):
    def test_generic_cell_envelope_has_case_and_terminals(self):
        assembly = build_prismatic_cell(width_mm=174, depth_mm=54, height_mm=207)
        self.assertGreaterEqual(len(assembly.objects), 3)

    def test_four_cell_module_exports_valid_step(self):
        assembly = build_prismatic_module(count=4, width_mm=174, depth_mm=54, height_mm=207, gap_mm=3)
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "prismatic_module.step"
            assembly.save(str(target), exportType="STEP")
            self.assertTrue(target.is_file())
            imported = cq.importers.importStep(str(target))
            self.assertEqual(len(imported.solids().vals()), 13)
            bb = imported.val().BoundingBox()
            self.assertAlmostEqual(bb.xlen, 795.0, places=2)
            self.assertAlmostEqual(bb.ylen, 60.0, places=2)

    def test_invalid_module_count_rejected(self):
        with self.assertRaises(ValueError):
            build_prismatic_module(count=0)

if __name__ == "__main__":
    unittest.main()
