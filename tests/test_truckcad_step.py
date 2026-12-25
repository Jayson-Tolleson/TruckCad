import importlib.util
import tempfile
import unittest
from pathlib import Path

if importlib.util.find_spec("cadquery") and importlib.util.find_spec("OCP"):
    import cadquery as cq
    from src.truckcad.engine.step_optimizer import optimize_shape
    from src.truckcad.inspector import inspect_step
else:  # pragma: no cover
    cq = None


@unittest.skipUnless(cq is not None, "CadQuery/OCP are required for B-rep tests")
class TruckCADStepTests(unittest.TestCase):
    def test_optimizer_preserves_clean_box_brep(self):
        source = cq.Workplane("XY").box(10, 20, 30).val()
        optimized, report = optimize_shape(source)
        self.assertTrue(report["optimized"])
        self.assertEqual(report["before"]["solids"], report["after"]["solids"])
        self.assertEqual(report["before"]["faces"], report["after"]["faces"])
        self.assertAlmostEqual(source.Volume(), optimized.Volume(), places=6)

    def test_step_inspection_reports_valid_brep(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "inspection_box.step"
            cq.exporters.export(cq.Workplane("XY").box(10, 20, 30), str(path), exportType="STEP")
            report = inspect_step(path)
            self.assertTrue(report["valid_brep"])
            self.assertEqual(report["solid_count"], 1)
            self.assertEqual(report["face_count"], 6)
            self.assertEqual(report["bounding_box_mm"]["size"], [10.0, 20.0, 30.0])


if __name__ == "__main__":
    unittest.main()
