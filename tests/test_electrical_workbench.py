import unittest
from src.truckcad.electrical import ElectricalWorkbench, ElectricalError

class ElectricalWorkbenchTests(unittest.TestCase):
    def setUp(self):
        self.w = ElectricalWorkbench()

    def test_general_engineering_domain_selection(self):
        self.assertEqual(self.w.set_domain("ev"), "ev")
        with self.assertRaises(ElectricalError):
            self.w.set_domain("unlisted_domain")

    def test_add_nodes_wire_and_dc_source(self):
        p = self.w.add_node("Battery positive")
        load = self.w.add_node("Load")
        self.w.add_component("dc_supply", name="12 V bench supply", from_node=p, to_node="GND", voltage_v=12.0, internal_resistance_ohm=0.05)
        self.w.add_wire(p, load, gauge_awg=12, length_m=1.0)
        self.w.add_component("resistor", name="12 ohm load", from_node=load, to_node="GND", resistance_ohm=12.0)
        result = self.w.analyze_dc()
        self.assertEqual(result["status"], "solved")
        self.assertAlmostEqual(result["node_voltages"][load], 11.94, delta=0.15)

    def test_meter_dc_voltage_and_branch_current(self):
        p = self.w.add_node("Positive")
        load = self.w.add_node("Load")
        self.w.add_component("dc_supply", from_node=p, to_node="GND", voltage_v=12.0, internal_resistance_ohm=0.02)
        wire = self.w.add_wire(p, load, gauge_awg=12, length_m=1.0)
        self.w.add_component("resistor", from_node=load, to_node="GND", resistance_ohm=12.0)
        self.w.analyze_dc()
        voltage = self.w.measure("V_DC", p, "GND")
        current = self.w.measure("A_DC", p, "GND", branch_id=wire["id"])
        self.assertAlmostEqual(voltage["value"], 12.0, delta=0.1)
        self.assertIsInstance(current["value"], float)

    def test_prismatic_lfp_pack(self):
        pack = self.w.create_prismatic_pack(chemistry="LFP", series=16, parallel=2, capacity_ah=105)
        self.assertEqual(pack["cell_count"], 32)
        self.assertAlmostEqual(pack["nominal_voltage_v"], 51.2)
        self.assertAlmostEqual(pack["pack_capacity_ah"], 210)
        self.assertAlmostEqual(pack["nominal_energy_kwh"], 10.752)
        self.assertEqual(pack["bms"]["contactor_state"], "open")

    def test_bms_requires_interlock_and_precharge_before_contactor_close(self):
        pack = self.w.create_prismatic_pack(chemistry="LFP", series=16, parallel=1)
        with self.assertRaises(ElectricalError):
            self.w.set_bms_state(pack["id"], contactor_state="closed")
        self.w.set_bms_state(pack["id"], hv_interlock="closed")
        self.w.set_bms_state(pack["id"], precharge_state="active")
        self.w.set_bms_state(pack["id"], precharge_state="complete")
        state = self.w.set_bms_state(pack["id"], contactor_state="closed")
        self.assertEqual(state["contactor_state"], "closed")
        state = self.w.set_bms_state(pack["id"], hv_interlock="open")
        self.assertEqual(state["contactor_state"], "open")
        self.assertEqual(state["precharge_state"], "inactive")

    def test_digital_logic_and_pcb_catalog_entries(self):
        logic = self.w.add_component("74HC08", name="Quad AND gate template")
        display = self.w.add_component("lcd_16x2", name="16x2 LCD template")
        pcb = self.w.add_component("pcb_footprint", name="PCB footprint record")
        self.assertEqual(logic["kind"], "74HC08")
        self.assertEqual(display["kind"], "lcd_16x2")
        self.assertEqual(pcb["kind"], "pcb_footprint")

    def test_meter_requires_analysis(self):
        n = self.w.add_node("Positive")
        with self.assertRaises(ElectricalError):
            self.w.measure("V_DC", n, "GND")

    def test_reject_unknown_node(self):
        with self.assertRaises(ElectricalError):
            self.w.add_wire("missing", "GND")

if __name__ == "__main__":
    unittest.main()
