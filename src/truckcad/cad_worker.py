from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys
from pathlib import Path
from typing import Any, Dict


def _inspect_step(source: Path) -> Dict[str, Any]:
    from .inspector import inspect_step
    return inspect_step(source)


def _optimize_step(args: argparse.Namespace) -> Dict[str, Any]:
    from .engine.step_optimizer import optimize_step_file
    options = json.loads(args.options_json) if args.options_json else None
    return optimize_step_file(
        args.source,
        args.output,
        options=options,
        schema=args.schema,
        keep_pcurves=args.keep_pcurves,
        report_path=args.report,
    )


def _step_to_stl(args: argparse.Namespace) -> Dict[str, Any]:
    import cadquery as cq

    args.output.parent.mkdir(parents=True, exist_ok=True)
    shape = cq.importers.importStep(str(args.source))
    cq.exporters.export(
        shape,
        str(args.output),
        exportType="STL",
        tolerance=float(args.tolerance),
        angularTolerance=float(args.angular_tolerance),
    )
    if not args.output.is_file() or args.output.stat().st_size == 0:
        raise RuntimeError(f"STL export produced an empty file: {args.output}")
    return {
        "source": str(args.source),
        "output": str(args.output),
        "bytes": int(args.output.stat().st_size),
        "tolerance": float(args.tolerance),
        "angular_tolerance": float(args.angular_tolerance),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Isolated TruckCAD CadQuery worker")
    parser.add_argument("operation", choices=("inspect-step", "optimize-step", "step-to-stl"))
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--options-json", default="")
    parser.add_argument("--schema", default="AP242", choices=("AP203", "AP214", "AP242"))
    parser.add_argument("--keep-pcurves", action="store_true")
    parser.add_argument("--tolerance", type=float, default=0.35)
    parser.add_argument("--angular-tolerance", type=float, default=0.35)
    args = parser.parse_args()

    log_buffer = io.StringIO()
    try:
        if not args.source.is_file():
            raise FileNotFoundError(f"STEP input not found: {args.source}")
        with contextlib.redirect_stdout(log_buffer):
            if args.operation == "inspect-step":
                result = _inspect_step(args.source)
            elif args.operation == "optimize-step":
                if args.output is None:
                    raise ValueError("--output is required for optimize-step")
                result = _optimize_step(args)
            else:
                if args.output is None:
                    raise ValueError("--output is required for step-to-stl")
                result = _step_to_stl(args)
        logs = log_buffer.getvalue().strip()
        if logs:
            print(logs, file=sys.stderr)
        print(json.dumps({"status": "success", "result": result}, allow_nan=False))
        return 0
    except Exception as exc:
        logs = log_buffer.getvalue().strip()
        if logs:
            print(logs, file=sys.stderr)
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
