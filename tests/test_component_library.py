import tempfile
import unittest
from pathlib import Path

from src.component_library.repository import ComponentRepository


class ComponentLibraryRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = ComponentRepository(Path(self.tmp.name) / "components.sqlite3")

    def tearDown(self):
        self.tmp.cleanup()

    def test_create_and_exact_mpn_search(self):
        record = self.repo.create_component({
            "name": "SiC MOSFET candidate",
            "manufacturer": "Infineon Technologies",
            "manufacturer_part_number": "IMT65R026M2H",
            "category": "semiconductors",
            "provenance": {"source_type": "user_defined"},
        })
        results = self.repo.search("IMT65R026M2H")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["component_id"], record["component_id"])
        self.assertEqual(results[0]["manufacturer_part_number"], "IMT65R026M2H")

    def test_reacquiring_same_manufacturer_mpn_deduplicates_component(self):
        first = self.repo.create_component({
            "name": "MOSFET", "manufacturer": "Example Corp", "manufacturer_part_number": "ABC-123",
            "category": "semiconductors", "supplier_offers": [{"supplier": "Mouser"}],
        })
        second = self.repo.create_component({
            "name": "MOSFET listing", "manufacturer": "Example Corp", "manufacturer_part_number": "ABC123",
            "category": "semiconductors", "supplier_offers": [{"supplier": "DigiKey"}],
        })
        self.assertEqual(first["component_id"], second["component_id"])
        self.assertEqual(len(self.repo.search("ABC123")), 1)
        self.assertEqual(len(self.repo.get_component(first["component_id"])["supplier_offers"]), 2)

    def test_asset_provenance_is_attached_to_component(self):
        record = self.repo.create_component({"name": "Connector", "category": "connectors"})
        asset = self.repo.add_asset(record["component_id"], {
            "asset_type": "photograph", "source_provider": "manufacturer",
            "source_url": "https://example.com/part.jpg", "license_status": "authorized",
            "verification_status": "manufacturer_verified",
        })
        detail = self.repo.get_component(record["component_id"])
        self.assertEqual(detail["assets"][0]["asset_id"], asset["asset_id"])
        self.assertEqual(detail["assets"][0]["source_provider"], "manufacturer")

    def test_get_asset_returns_provenance_and_component_identity(self):
        record = self.repo.create_component({
            "name": "Threaded test fitting", "manufacturer": "Example",
            "manufacturer_part_number": "FIT-123", "category": "fasteners",
        })
        asset = self.repo.add_asset(record["component_id"], {
            "asset_type": "step", "source_provider": "manufacturer",
            "source_part_number": "FIT-123", "license_status": "authorized",
            "verification_status": "manufacturer_verified",
            "local_path": "/srv/gp3d-assets/FIT-123.step",
        })
        loaded = self.repo.get_asset(asset["asset_id"])
        self.assertEqual(loaded["asset_type"], "step")
        self.assertEqual(loaded["component_name"], "Threaded test fitting")
        self.assertEqual(loaded["manufacturer_part_number"], "FIT-123")

    def test_rejects_non_https_asset_url(self):
        record = self.repo.create_component({"name": "Connector", "category": "connectors"})
        with self.assertRaises(ValueError):
            self.repo.add_asset(record["component_id"], {
                "asset_type": "photograph", "source_url": "http://example.com/part.jpg"
            })

    def test_supplier_filter_does_not_claim_unmatched_offers(self):
        self.repo.create_component({"name": "Fastener", "category": "fasteners"})
        self.assertEqual(self.repo.search("Fastener", supplier="Grainger"), [])
        self.assertEqual(len(self.repo.search("Fastener")), 1)


if __name__ == "__main__":
    unittest.main()
