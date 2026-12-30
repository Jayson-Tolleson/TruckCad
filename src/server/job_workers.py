"""
Subprocess-isolated workers for heavy CAD/mesh imports and STEP exports.
Runs under multiprocessing 'spawn' so CPU-bound OpenCASCADE / N-gon work
never holds the main Hypercorn asyncio server's GIL.
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List
import numpy as np


def _emit(progress_queue: Any, stage: str, detail: str = "", pct: int = 0) -> None:
    if progress_queue is None:
        return
    try:
        progress_queue.put_nowait(("progress", str(stage), str(detail), int(max(0, min(100, pct)))))
    except Exception:
        pass


def step_export_worker(
    manifest_path: str,
    out_path: str,
    safe_name: str,
    progress_queue: Any,
) -> None:
    """
    Spawned subprocess entry point for STEP export.
    Reads part mesh snapshots from manifest_path (JSON pointing to .npy/.step files),
    writes the finished STEP file directly to out_path, and pushes progress events
    through progress_queue.
    """
    try:
        with open(manifest_path, "r", encoding="utf-8") as f:
            parts_meta: List[Dict[str, Any]] = json.load(f)

        from src.importers.occt_importer import (
            _load_occt_bindings,
            build_step_from_mesh_to_file,
            write_step_ap242_to_file,
        )

        def _pcb(stage: str, detail: str = "", pct: int = 0):
            _emit(progress_queue, stage, detail, pct)

        if len(parts_meta) == 1:
            pm = parts_meta[0]
            raw_step = pm.get("raw_step_path")
            if raw_step and os.path.exists(raw_step):
                _pcb("Copying lossless B-Rep STEP", pm.get("name", ""), 50)
                with open(raw_step, "rb") as src_f, open(out_path, "wb") as dst_f:
                    while True:
                        buf = src_f.read(4 * 1024 * 1024)
                        if not buf:
                            break
                        dst_f.write(buf)
                size_bytes = os.path.getsize(out_path)
                progress_queue.put(("done", int(size_bytes), ""))
                return

            pv = np.load(pm["verts_path"])
            pi = np.load(pm["idx_path"])
            size_bytes = build_step_from_mesh_to_file(
                pv, pi, out_path, name=safe_name, progress_cb=_pcb
            )
            progress_queue.put(("done", int(size_bytes), ""))
            return

        # Multi-part assembly export in isolated subprocess
        backend, occ = _load_occt_bindings()
        if backend == "OCC.Core":
            from OCC.Core.BRep import BRep_Builder
            from OCC.Core.TopoDS import TopoDS_Compound
            from OCC.Core.gp import gp_Pnt, gp_Dir, gp_Pln
            from OCC.Core.BRepBuilderAPI import BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace
        else:
            from OCP.BRep import BRep_Builder
            from OCP.TopoDS import TopoDS_Compound
            from OCP.gp import gp_Pnt, gp_Dir, gp_Pln
            from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace
        from src.core.sdf import dissolve_coplanar_triangles

        builder = BRep_Builder()
        compound = TopoDS_Compound()
        builder.MakeCompound(compound)
        added_any = False
        n_parts = len(parts_meta)

        for p_idx, pm in enumerate(parts_meta):
            pname = pm.get("name", f"Part_{p_idx + 1}")
            base_pct = int(5 + 75 * (p_idx / n_parts))
            span_pct = max(1, int(75 / n_parts))

            raw_step = pm.get("raw_step_path")
            if raw_step and os.path.exists(raw_step):
                _pcb(f"[{p_idx + 1}/{n_parts}] Reading B-Rep solid", pname, base_pct + span_pct // 2)
                reader = occ["STEPControl_Reader"]()
                if reader.ReadFile(raw_step) == occ["IFSelect_RetDone"]:
                    reader.TransferRoots()
                    sh = reader.OneShape()
                    if sh is not None and not sh.IsNull():
                        builder.Add(compound, sh)
                        added_any = True
                        continue

            pv = np.load(pm["verts_path"])
            pi = np.load(pm["idx_path"])
            if len(pv) == 0:
                continue
            ptris = pi.reshape((-1, 3)) if len(pi) >= 3 else np.arange(len(pv) - (len(pv) % 3), dtype=np.uint32).reshape((-1, 3))

            def _part_pcb(stage, detail="", pct=0, _bp=base_pct, _sp=span_pct, _pi=p_idx, _pn=pname):
                mapped = _bp + int((_sp * 0.65) * (max(0, min(100, pct)) / 100.0))
                _pcb(f"[{_pi + 1}/{n_parts}] {_pn}: {stage}", detail, mapped)

            ngons = dissolve_coplanar_triangles(pv, ptris, progress_cb=_part_pcb)
            total_ng = len(ngons)
            for idx_ng, ng in enumerate(ngons, start=1):
                outer_pts = ng.get("outer") or []
                if len(outer_pts) < 3:
                    continue
                poly = BRepBuilderAPI_MakePolygon()
                prev = None
                added_pts = 0
                for pt in outer_pts:
                    gp_p = gp_Pnt(float(pt[0]), float(pt[1]), float(pt[2]))
                    if prev is None or not gp_p.IsEqual(prev, 1e-6):
                        poly.Add(gp_p)
                        prev = gp_p
                        added_pts += 1
                if added_pts < 3:
                    continue
                poly.Close()
                if not poly.IsDone():
                    continue
                owire = poly.Wire()
                nx, ny, nz = ng.get("normal", [0.0, 0.0, 1.0])
                orig = outer_pts[0]
                plane = gp_Pln(
                    gp_Pnt(float(orig[0]), float(orig[1]), float(orig[2])),
                    gp_Dir(float(nx), float(ny), float(nz)),
                )
                fm = BRepBuilderAPI_MakeFace(plane, owire, True)
                if not fm.IsDone():
                    fm = BRepBuilderAPI_MakeFace(owire, True)
                if fm.IsDone():
                    for hpts in ng.get("inner") or []:
                        if len(hpts) < 3:
                            continue
                        hpoly = BRepBuilderAPI_MakePolygon()
                        hprev = None
                        hcnt = 0
                        for hpt in hpts:
                            gp_hp = gp_Pnt(float(hpt[0]), float(hpt[1]), float(hpt[2]))
                            if hprev is None or not gp_hp.IsEqual(hprev, 1e-6):
                                hpoly.Add(gp_hp)
                                hprev = gp_hp
                                hcnt += 1
                        if hcnt >= 3:
                            hpoly.Close()
                            if hpoly.IsDone():
                                try:
                                    fm.Add(hpoly.Wire())
                                except Exception:
                                    pass
                    builder.Add(compound, fm.Face())
                    added_any = True
                if total_ng > 0 and (idx_ng % max(1, total_ng // 10) == 0 or idx_ng == total_ng):
                    face_pct = base_pct + int(_sp * (0.65 + 0.35 * (idx_ng / total_ng)))
                    _pcb(f"[{p_idx + 1}/{n_parts}] {pname}: Building faces", f"{idx_ng:,} / {total_ng:,}", face_pct)

        if added_any:
            _pcb("Writing ISO-10303-21 STEP file", "Serializing compound to disk", 88)
            writer = occ["STEPControl_Writer"]()
            writer.Transfer(compound, occ["STEPControl_AsIs"])
            status = writer.Write(out_path)
            if status != occ["IFSelect_RetDone"]:
                raise RuntimeError(f"STEPControl_Writer failed with status {status}")
            progress_queue.put(("done", int(os.path.getsize(out_path)), ""))
            return

        # Fallback: combine meshes and stream FreeCAD-compatible surface STEP
        all_v, all_i = [], []
        v_off = 0
        for pm in parts_meta:
            pv = np.load(pm["verts_path"])
            pi = np.load(pm["idx_path"])
            if len(pv) == 0:
                continue
            all_v.append(pv)
            if len(pi) > 0:
                all_i.append(pi + v_off)
            v_off += len(pv)
        verts = np.vstack(all_v).astype(np.float32)
        indices = np.concatenate(all_i).astype(np.uint32) if all_i else np.zeros(0, dtype=np.uint32)
        size_bytes = write_step_ap242_to_file(verts, indices, out_path, name=safe_name, progress_cb=_pcb)
        progress_queue.put(("done", int(size_bytes), ""))
    except Exception as exc:
        try:
            progress_queue.put(("error", 0, str(exc)))
        except Exception:
            pass
