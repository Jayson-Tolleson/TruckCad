import unittest
from src.ui.canonical_tool_manifest import CANONICAL_TOOL_MANIFEST
from src.core.document import MetrologyUnits

class ImperialToolbarPreferenceTests(unittest.TestCase):
    def test_electrical_is_one_group_and_keeps_wire_routing(self):
        electrical = [tool for tool in CANONICAL_TOOL_MANIFEST if tool.get("category") == "Electrical"]
        self.assertGreaterEqual(len(electrical), 2)
        wire = [tool for tool in electrical if tool.get("command") == "WIRE_CREATE"]
        self.assertEqual(len(wire), 1)
        self.assertEqual(wire[0]["label"], "Wire")
        self.assertTrue(any(f.get("key") == "route_style" for f in wire[0].get("schema", [])))
        self.assertFalse(any(tool.get("category") == "PCB" for tool in CANONICAL_TOOL_MANIFEST))
        self.assertFalse(any(tool.get("category") == "Wiring & Electrical" for tool in CANONICAL_TOOL_MANIFEST))
        self.assertEqual({tool.get("row") for tool in electrical}, {3}, 'canonical electrical commands share one ribbon row')

    def test_new_document_default_units_are_inches(self):
        new_doc = next(tool for tool in CANONICAL_TOOL_MANIFEST if tool.get("command") == "FILE_NEW")
        units = next(field for field in new_doc["schema"] if field["key"] == "unit")
        self.assertEqual(units["default"], "in")
        self.assertEqual(MetrologyUnits().canonical_unit, "mm")
        self.assertEqual(MetrologyUnits().display_unit_linear, "in")

    def test_fasteners_default_to_imperial_standard_and_size(self):
        fastener = next(tool for tool in CANONICAL_TOOL_MANIFEST if tool.get("command") == "FASTENER_CREATE")
        standard = next(field for field in fastener["schema"] if field["key"] == "unit_system")
        size = next(field for field in fastener["schema"] if field["key"] == "size")
        self.assertEqual(standard["default"], "Imperial (ANSI/SAE)")
        self.assertEqual(size["default"], "1/2-13")

if __name__ == "__main__":
    unittest.main()
