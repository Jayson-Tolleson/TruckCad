from __future__ import annotations

import copy
import math
import uuid
from dataclasses import dataclass
from typing import Any


class ElectricalError(ValueError):
    pass


# Generic starting values only. Manufacturer-specific cell data must replace
# these defaults before a pack is treated as a design release.
BATTERY_CHEMISTRIES = {
    "LFP": {"label": "Lithium iron phosphate", "nominal_v": 3.2, "min_v": 2.5, "max_v": 3.65, "default_capacity_ah": 100.0},
    "NMC": {"label": "Lithium nickel manganese cobalt", "nominal_v": 3.6, "min_v": 2.8, "max_v": 4.2, "default_capacity_ah": 50.0},
    "NCA": {"label": "Lithium nickel cobalt aluminum oxide", "nominal_v": 3.6, "min_v": 2.8, "max_v": 4.2, "default_capacity_ah": 50.0},
    "LTO": {"label": "Lithium titanate", "nominal_v": 2.3, "min_v": 1.5, "max_v": 2.8, "default_capacity_ah": 40.0},
}

COMPONENT_CATALOG = {
    "sources": ["dc_supply", "ac_supply", "three_phase_supply", "battery", "alternator", "generator", "solar_pv", "wind_generator", "ev_battery_pack", "grid_connection"],
    "wiring": ["wire", "cable", "twisted_pair", "shielded_cable", "busbar", "ground"],
    "protection": ["fuse", "breaker", "fusible_link", "contactor", "isolation_monitor", "rcd", "gfci", "rcbo", "surge_protector", "pyrofuse"],
    "switching": ["switch_spst", "switch_spdt", "relay", "contactor", "emergency_stop"],
    "passive": ["resistor", "capacitor", "inductor", "diode", "led", "transformer", "rectifier", "voltage_regulator"],
    "loads": ["lamp", "motor_dc", "motor_ac", "three_phase_motor", "heater", "electronic_load", "ev_charger", "inverter", "dc_dc_converter"],
    "controls": ["ecu", "plc", "sensor", "can_node", "lin_node", "obd_connector", "bms", "mppt_controller", "inverter_controller", "safety_relay"],
    "connectors": ["terminal", "splice", "connector", "deutsch_dt", "weatherpack", "metri_pack", "busbar"],
    "instruments": ["multimeter", "oscilloscope", "current_probe", "thermocouple"],
    "battery": ["prismatic_cell", "pouch_cell", "cylindrical_cell", "module", "pack", "bms", "cell_monitor", "precharge", "hv_interlock", "service_disconnect", "cooling_plate", "thermal_sensor", "isolation_monitor"],
    "semiconductors": ["mosfet", "bjt", "igbt", "op_amp", "comparator", "zener_diode", "schottky_diode", "rectifier_bridge"],
    "digital_logic": ["logic_and", "logic_or", "logic_not", "logic_nand", "logic_nor", "logic_xor", "logic_xnor", "flip_flop", "counter", "shift_register"],
    "digital_ics": ["NE555", "74HC00", "74HC02", "74HC04", "74HC08", "74HC32", "74HC86", "74HC74", "74HC161", "74HC595"],
    "displays": ["lcd_16x2", "lcd_20x4", "seven_segment", "led_indicator", "rgb_led", "numeric_display"],
    "pcb": ["pcb_board", "pcb_footprint", "pcb_trace", "pcb_via", "pcb_connector"],
}

ELECTRICAL_DOMAINS = ["general", "automotive", "ev", "residential", "industrial", "renewable_energy", "power_electronics"]

WIRE_TYPES = {
    "TXL": {"insulation": "thin-wall cross-linked polyethylene", "temperature_c": 125},
    "GXL": {"insulation": "cross-linked polyethylene", "temperature_c": 125},
    "SXL": {"insulation": "thick-wall cross-linked polyethylene", "temperature_c": 125},
    "GPT": {"insulation": "PVC automotive primary wire", "temperature_c": 80},
    "THHN": {"insulation": "thermoplastic, heat-resistant nylon-coated", "temperature_c": 90},
    "MTW": {"insulation": "machine tool wire", "temperature_c": 90},
    "PV_WIRE": {"insulation": "photovoltaic cross-linked insulation", "temperature_c": 90},
    "SHIELDED": {"insulation": "application-specific shielded cable", "temperature_c": None},
}


@dataclass
class ElectricalWorkbench:
    """Small, deterministic electrical project model with nodal DC analysis."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.model = {
            "schema_version": 1,
            "domain": "general",
            "units": {"length": "mm", "voltage": "V", "current": "A", "resistance": "ohm", "temperature": "C"},
            "nodes": [{"id": "GND", "name": "Ground reference", "ground": True}],
            "components": [],
            "wires": [],
            "battery_packs": [],
            "measurements": [],
            "analysis": {"status": "not_run", "warnings": [], "node_voltages": {}, "branch_currents": {}},
        }
        return self.snapshot()

    def snapshot(self):
        return copy.deepcopy(self.model)

    def load_snapshot(self, snapshot):
        if not isinstance(snapshot, dict) or snapshot.get("schema_version") != 1:
            raise ElectricalError("Unsupported electrical model snapshot")
        required = {"nodes", "components", "wires", "battery_packs", "analysis"}
        if not required.issubset(snapshot):
            raise ElectricalError("Electrical model snapshot is incomplete")
        self.model = copy.deepcopy(snapshot)
        return self.snapshot()

    @staticmethod
    def _id(prefix):
        return f"{prefix}_{uuid.uuid4().hex[:10]}"

    def set_domain(self, domain):
        if domain not in ELECTRICAL_DOMAINS:
            raise ElectricalError(f"Unsupported engineering domain: {domain}")
        self.model["domain"] = domain
        return domain

    def add_node(self, name="Node", ground=False, node_id=None):
        node_id = node_id or self._id("N")
        if any(n["id"] == node_id for n in self.model["nodes"]):
            raise ElectricalError(f"Node already exists: {node_id}")
        self.model["nodes"].append({"id": node_id, "name": str(name)[:100], "ground": bool(ground)})
        return node_id

    def add_component(self, kind, name=None, **params):
        allowed = {v for values in COMPONENT_CATALOG.values() for v in values}
        if kind not in allowed:
            raise ElectricalError(f"Unsupported component type: {kind}")
        component = {"id": self._id("C"), "kind": kind, "name": name or kind.replace("_", " ").title(), **params}
        for key in ("from_node", "to_node"):
            if key in component and component[key] and not self._node_exists(component[key]):
                raise ElectricalError(f"Unknown {key}: {component[key]}")
        self.model["components"].append(component)
        return copy.deepcopy(component)

    def add_wire(self, from_node, to_node, gauge_awg=12, wire_type="GXL", color="red", length_m=1.0, resistance_ohm=None, circuit_id=None):
        self._require_nodes(from_node, to_node)
        if from_node == to_node:
            raise ElectricalError("A wire must connect two different nodes")
        if wire_type not in WIRE_TYPES:
            raise ElectricalError(f"Unsupported wire type: {wire_type}")
        gauge = float(gauge_awg)
        length = float(length_m)
        if gauge < 0 or gauge > 40:  # AWG range validation; 0/00/000 are represented by numeric negatives in future UI.
            raise ElectricalError("Gauge is outside supported AWG range")
        if length <= 0 or not math.isfinite(length):
            raise ElectricalError("Wire length must be positive and finite")
        # Approximate copper resistance at 20 C, ohm/km. Used only for simulation.
        awg_ohm_km = {4: 0.815, 6: 1.296, 8: 2.061, 10: 3.277, 12: 5.211, 14: 8.286, 16: 13.17, 18: 20.95, 20: 33.31, 22: 53.0, 24: 84.2}
        if resistance_ohm is None:
            nearest = min(awg_ohm_km, key=lambda x: abs(x - gauge))
            resistance_ohm = awg_ohm_km[nearest] * length / 1000.0
        resistance_ohm = float(resistance_ohm)
        if resistance_ohm < 0 or not math.isfinite(resistance_ohm):
            raise ElectricalError("Wire resistance must be finite and non-negative")
        wire = {"id": self._id("W"), "from_node": from_node, "to_node": to_node, "gauge_awg": gauge_awg, "wire_type": wire_type, "color": str(color), "length_m": length, "resistance_ohm": resistance_ohm, "circuit_id": circuit_id}
        self.model["wires"].append(wire)
        return copy.deepcopy(wire)

    def create_prismatic_pack(self, chemistry="LFP", series=16, parallel=1, capacity_ah=None, cell_model="generic_prismatic", cell_resistance_mohm=0.5, soc=100.0, name="EV Prismatic Pack", cell_part_number=None, max_charge_a=None, max_discharge_a=None):
        if chemistry not in BATTERY_CHEMISTRIES:
            raise ElectricalError(f"Unsupported battery chemistry: {chemistry}")
        series, parallel = int(series), int(parallel)
        if not (1 <= series <= 400 and 1 <= parallel <= 100):
            raise ElectricalError("Pack series/parallel counts are outside supported model limits")
        spec = BATTERY_CHEMISTRIES[chemistry]
        cap = float(capacity_ah if capacity_ah is not None else spec["default_capacity_ah"])
        soc = float(soc)
        if cap <= 0 or not 0 <= soc <= 100:
            raise ElectricalError("Capacity must be positive and SOC must be 0–100%")
        cell_r = float(cell_resistance_mohm) / 1000.0
        if cell_r < 0:
            raise ElectricalError("Cell resistance cannot be negative")
        pack = {
            "id": self._id("PACK"), "name": str(name), "format": "prismatic", "chemistry": chemistry,
            "cell_model": cell_model, "cell_part_number": cell_part_number,
            "series": series, "parallel": parallel, "cell_count": series * parallel,
            "cell_capacity_ah": cap, "pack_capacity_ah": cap * parallel,
            "nominal_voltage_v": spec["nominal_v"] * series,
            "min_voltage_v": spec["min_v"] * series, "max_voltage_v": spec["max_v"] * series,
            "nominal_energy_kwh": spec["nominal_v"] * series * cap * parallel / 1000.0,
            "cell_resistance_ohm": cell_r, "pack_resistance_ohm": cell_r * series / parallel,
            "soc_percent": soc, "max_charge_a": max_charge_a, "max_discharge_a": max_discharge_a,
            "bms": {"enabled": True, "cell_overvoltage_v": spec["max_v"], "cell_undervoltage_v": spec["min_v"], "balancing": "passive", "contactor_state": "open", "precharge_state": "inactive", "hv_interlock": "open"},
            "thermal_model": {"enabled": True, "ambient_c": 25.0, "cell_temp_c": 25.0, "thermal_runaway_model": "not_implemented"},
            "data_quality": "generic_estimate_requires_manufacturer_datasheet",
        }
        self.model["battery_packs"].append(pack)
        return copy.deepcopy(pack)

    def set_bms_state(self, pack_id, **changes):
        pack = self._find_pack(pack_id)
        allowed = {"enabled", "balancing", "contactor_state", "precharge_state", "hv_interlock"}
        if set(changes) - allowed:
            raise ElectricalError("Unsupported BMS state field")
        bms = pack["bms"]
        proposed = {**bms, **changes}
        if proposed.get("contactor_state") not in {"open", "closed"}:
            raise ElectricalError("Contactor state must be open or closed")
        if proposed.get("hv_interlock") not in {"open", "closed"}:
            raise ElectricalError("HVIL state must be open or closed")
        if proposed.get("precharge_state") not in {"inactive", "active", "complete", "faulted"}:
            raise ElectricalError("Invalid precharge state")
        if changes.get("contactor_state") == "closed" and proposed["hv_interlock"] != "closed":
            raise ElectricalError("HV interlock must be closed before contactor closure")
        if proposed["hv_interlock"] == "open" or not proposed.get("enabled") or proposed["precharge_state"] == "faulted":
            proposed["contactor_state"] = "open"
            if proposed["hv_interlock"] == "open" or not proposed.get("enabled"):
                proposed["precharge_state"] = "inactive"
        if proposed["contactor_state"] == "closed":
            if not proposed.get("enabled"):
                raise ElectricalError("BMS must be enabled before closing the main contactor")
            if proposed["hv_interlock"] != "closed":
                raise ElectricalError("HV interlock must be closed before contactor closure")
            if proposed["precharge_state"] != "complete":
                raise ElectricalError("Precharge must be complete before closing the main contactor")
        if proposed["precharge_state"] == "active" and proposed["hv_interlock"] != "closed":
            raise ElectricalError("HV interlock must be closed before precharge")
        if changes.get("precharge_state") == "complete" and (proposed["hv_interlock"] != "closed" or proposed["contactor_state"] != "open"):
            raise ElectricalError("Precharge completion requires closed HVIL and open main contactor")
        bms.update(proposed)
        return copy.deepcopy(bms)

    def analyze_dc(self):
        """Solve linear resistive DC networks by nodal analysis.

        Voltage sources are represented as ideal sources with series resistance
        (or battery internal resistance). Nonlinear switching, AC, PWM, BMS
        dynamics and thermal feedback are separate future solver domains.
        """
        nodes = [n["id"] for n in self.model["nodes"]]
        grounds = {n["id"] for n in self.model["nodes"] if n.get("ground")}
        if not grounds:
            raise ElectricalError("DC analysis requires at least one ground reference node")
        ref = sorted(grounds)[0]
        unknown = [n for n in nodes if n != ref]
        idx = {n: i for i, n in enumerate(unknown)}
        n = len(unknown)
        if n == 0:
            raise ElectricalError("Add at least one non-ground node")
        # Gaussian elimination is implemented with NumPy only when available.
        try:
            import numpy as np
        except Exception as exc:
            raise ElectricalError("NumPy is required for nodal analysis") from exc
        G = np.zeros((n, n), dtype=float)
        I = np.zeros(n, dtype=float)
        branches = []
        warnings = []
        elements = list(self.model["wires"])
        for c in self.model["components"]:
            if c.get("from_node") and c.get("to_node") and c["kind"] in {"resistor", "lamp", "heater", "electronic_load", "motor_dc"}:
                elements.append({**c, "resistance_ohm": c.get("resistance_ohm", c.get("resistance", 10.0))})
            elif c.get("from_node") and c.get("to_node") and c["kind"] in {"dc_supply", "battery"}:
                elements.append({**c, "voltage_v": c.get("voltage_v", c.get("voltage", 12.0)), "resistance_ohm": c.get("internal_resistance_ohm", 0.02), "_source": True})
        def stamp_resistor(a, b, resistance):
            r = float(resistance)
            if r <= 0 or not math.isfinite(r):
                raise ElectricalError("Passive branch resistance must be positive and finite")
            g = 1.0 / r
            if a != ref: G[idx[a], idx[a]] += g
            if b != ref: G[idx[b], idx[b]] += g
            if a != ref and b != ref:
                G[idx[a], idx[b]] -= g; G[idx[b], idx[a]] -= g
        for e in elements:
            a, b = e["from_node"], e["to_node"]
            if a not in idx and a != ref or b not in idx and b != ref:
                raise ElectricalError("Circuit element references an unknown node")
            r = float(e.get("resistance_ohm", 0.01))
            if e.get("_source"):
                v = float(e.get("voltage_v", 0.0))
                # Norton equivalent: current source V/R in parallel with R.
                stamp_resistor(a, b, r)
                current = v / r
                if a != ref: I[idx[a]] += current
                if b != ref: I[idx[b]] -= current
            else:
                stamp_resistor(a, b, r)
            branches.append({"id": e["id"], "from_node": a, "to_node": b, "resistance_ohm": r, "source_voltage_v": e.get("voltage_v", 0.0) if e.get("_source") else None})
        if not elements:
            warnings.append("No electrical branches are connected; add a source and load.")
        try:
            volts = np.linalg.solve(G, I)
        except np.linalg.LinAlgError as exc:
            raise ElectricalError("Circuit is floating, disconnected, or contains an idealized singular network") from exc
        node_v = {ref: 0.0, **{node: float(volts[i]) for node, i in idx.items()}}
        currents = {}
        for b in branches:
            dv = node_v[b["from_node"]] - node_v[b["to_node"]]
            if b["source_voltage_v"] is not None:
                dv -= float(b["source_voltage_v"])
            currents[b["id"]] = dv / b["resistance_ohm"]
        result = {"status": "solved", "analysis_type": "linear_dc_nodal", "reference_node": ref, "node_voltages": node_v, "branch_currents": currents, "warnings": warnings, "limitations": ["Linear DC only; AC/transient/nonlinear semiconductor and electrothermal solvers are not included in this solver."], "power_balance_w": round(sum((node_v[b["from_node"]] - node_v[b["to_node"]]) * currents[b["id"]] for b in branches), 9)}
        self.model["analysis"] = copy.deepcopy(result)
        return result

    def measure(self, mode, red_node, black_node="GND", frequency_hz=None, hold=False, branch_id=None):
        if not self._node_exists(red_node) or not self._node_exists(black_node):
            raise ElectricalError("Both meter probes must be attached to existing electrical nodes")
        result = self.model.get("analysis", {})
        if result.get("status") != "solved":
            raise ElectricalError("Run DC analysis before taking a simulated measurement")
        delta = result["node_voltages"].get(red_node, 0.0) - result["node_voltages"].get(black_node, 0.0)
        modes = {"V_DC": (delta, "V"), "V_AC": ("not_available_without_ac_solver", "V RMS"), "A_DC": (result.get("branch_currents", {}).get(branch_id, "select_a_solved_branch") if branch_id else "select_a_solved_branch", "A"), "A_AC": ("not_available_without_ac_solver", "A RMS"), "OHM": ("not_available_without_test_injection_model", "ohm"), "CONTINUITY": ("not_available_without_test_injection_model", "state"), "HZ": ("not_available_without_signal_solver" if frequency_hz is None else frequency_hz, "Hz"), "DUTY": ("not_available_without_pwm_solver", "%"), "CAP": ("not_available_without_test_injection_model", "F")}
        if mode not in modes:
            raise ElectricalError(f"Unsupported meter mode: {mode}")
        value, unit = modes[mode]
        reading = {"mode": mode, "red_node": red_node, "black_node": black_node, "value": value, "unit": unit, "hold": bool(hold), "source": "simulation", "timestamp": None}
        self.model["measurements"].append(reading)
        self.model["measurements"] = self.model["measurements"][-200:]
        return copy.deepcopy(reading)

    def _node_exists(self, node_id):
        return any(n["id"] == node_id for n in self.model["nodes"])

    def _require_nodes(self, *ids):
        for node_id in ids:
            if not self._node_exists(node_id):
                raise ElectricalError(f"Unknown node: {node_id}")

    def _find_pack(self, pack_id):
        for pack in self.model["battery_packs"]:
            if pack["id"] == pack_id:
                return pack
        raise ElectricalError(f"Unknown battery pack: {pack_id}")
