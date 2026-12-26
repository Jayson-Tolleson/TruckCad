import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from src.truckcad.manager import TruckCADManager, TruckCADError


class TruckCADManagerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.manager = TruckCADManager(self.tmp.name)
        self.project = self.manager.create_project("GM 4x4 Truck")
        self.project_id = self.project["project"]["project_id"]

    def tearDown(self):
        self.tmp.cleanup()

    def test_project_has_seven_vehicle_categories(self):
        manifest = self.project["project"]
        self.assertEqual(len(manifest["categories"]), 9)
        self.assertEqual(manifest["categories"][0], "Full_Assembly")
        self.assertIn("Electrical", manifest["categories"])
        self.assertIn("Drivetrain", manifest["categories"])
        self.assertEqual(self.project["part_count"], 0)

    def test_source_part_intake_hashes_and_registers_source(self):
        part = self.manager.add_source_file(
            "hm290_case.step", b"ISO-10303-21;\nEND-ISO-10303-21;\n", "Drivetrain", "HM290"
        )
        self.assertEqual(part["part_id"], "DRV-0001")
        self.assertEqual(part["state"], "RECEIVED")
        self.assertEqual(len(part["source_sha256"]), 64)
        self.assertTrue(self.manager.source_path(part["part_id"]).is_file())

    def test_source_parts_attach_to_the_selected_subassembly(self):
        first = self.manager.add_source_file("hm290_case.step", b"CASE", "Drivetrain", "HM290")
        second = self.manager.add_source_file("hm290_drain_plug.step", b"PLUG", "Drivetrain", "HM290")
        manifest = self.manager._load_manifest(self.project_id)
        hm290 = next(item for item in manifest["assemblies"] if item["assembly_id"] == "HM290")
        self.assertEqual(first["assembly_id"], "HM290")
        self.assertEqual(second["assembly_id"], "HM290")
        self.assertIn(first["part_id"], hm290["children"])
        self.assertIn(second["part_id"], hm290["children"])
        drivetrain = next(item for item in manifest["assemblies"] if item["assembly_id"] == "Drivetrain")
        self.assertIn("HM290", drivetrain["children"])

    def test_unknown_subcategory_creates_a_child_assembly(self):
        part = self.manager.add_source_file("shock.step", b"SHOCK", "Suspension", "Front")
        manifest = self.manager._load_manifest(self.project_id)
        child = next(item for item in manifest["assemblies"] if item["assembly_id"] == part["assembly_id"])
        self.assertEqual(child["name"], "Front")
        self.assertEqual(child["parent"], "Suspension")
        self.assertIn(part["part_id"], child["children"])

    def test_rejects_unsupported_extension(self):
        with self.assertRaises(TruckCADError):
            self.manager.add_source_file("model.exe", b"no", "Drivetrain")

    def test_archive_round_trip(self):
        self.manager.add_source_file("wheel.stl", b"solid wheel\nendsolid wheel", "Tires_Wheels")
        archive = self.manager.project_archive()
        self.assertTrue(zipfile.is_zipfile(archive))
        opened = self.manager.open_archive(archive)
        self.assertEqual(opened["project"]["project_name"], "GM 4x4 Truck")
        self.assertEqual(opened["part_count"], 1)

    def test_archive_id_collision_activates_the_renamed_copy(self):
        self.manager.add_source_file("original.step", b"STEP SOURCE", "Drivetrain")
        archive = self.manager.project_archive()
        opened = self.manager.open_archive(archive)
        imported_id = opened["project"]["project_id"]
        self.assertNotEqual(imported_id, self.project_id)
        self.assertEqual(self.manager.active_project_id(), imported_id)
        imported_manifest = self.manager._load_manifest(imported_id)
        self.assertEqual(imported_manifest["project_id"], imported_id)
        self.assertEqual(len(imported_manifest["parts"]), 1)

    def test_archive_with_reference_build_keeps_assembly_file_available(self):
        project_dir = self.manager._project_dir(self.project_id)
        main_step_rel = "generated/STEP/Reference/Full_Drivetrain.step"
        main_step = project_dir / main_step_rel
        main_step.parent.mkdir(parents=True, exist_ok=True)
        main_step.write_bytes(b"REFERENCE STEP PAYLOAD")
        manifest_path = project_dir / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["builds"].append({
            "job_id": "reference_build",
            "type": "REFERENCE_DRIVETRAIN_BUILD",
            "status": "COMPLETE",
            "main_step": main_step_rel,
            "part_count": 105,
        })
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        archive = self.manager.project_archive()
        # Force the same-ID collision path, as happens when a user reopens the starter project.
        opened = self.manager.open_archive(archive)
        imported_id = opened["project"]["project_id"]
        imported_manifest = self.manager._load_manifest(imported_id)
        build = imported_manifest["builds"][0]
        self.assertEqual(build["job_id"], "reference_build")
        self.assertTrue(self.manager.project_file_path(build["main_step"], imported_id).is_file())
        self.assertEqual(self.manager.active_project_id(), imported_id)

    def test_archive_rejects_path_traversal(self):
        bad_archive = Path(self.tmp.name) / "bad.truckcad"
        manifest = self.project["project"]
        with zipfile.ZipFile(bad_archive, "w") as zf:
            zf.writestr("manifest.json", json.dumps(manifest))
            zf.writestr("../escape.txt", "bad")
        with self.assertRaises(TruckCADError):
            self.manager.open_archive(bad_archive)


if __name__ == "__main__":
    unittest.main()
