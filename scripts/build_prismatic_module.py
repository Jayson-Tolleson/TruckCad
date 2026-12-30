#!/usr/bin/env python3
"""Generate a generic prismatic-cell module envelope STEP using CadQuery worker."""
import argparse
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from src.truckcad.electrical.battery_geometry import build_prismatic_module

p = argparse.ArgumentParser()
p.add_argument('--output', type=Path, required=True)
p.add_argument('--count', type=int, default=4)
p.add_argument('--width-mm', type=float, default=174.0)
p.add_argument('--depth-mm', type=float, default=54.0)
p.add_argument('--height-mm', type=float, default=207.0)
p.add_argument('--gap-mm', type=float, default=3.0)
a = p.parse_args()
a.output.parent.mkdir(parents=True, exist_ok=True)
assembly = build_prismatic_module(a.count, a.width_mm, a.depth_mm, a.height_mm, a.gap_mm)
assembly.save(str(a.output), exportType='STEP')
if not a.output.is_file() or a.output.stat().st_size == 0:
    raise SystemExit('STEP export failed')
print(f'Wrote {a.output} ({a.count} prismatic-cell envelopes)')
