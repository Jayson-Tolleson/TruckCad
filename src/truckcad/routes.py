from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from collections import deque
from pathlib import Path
from typing import Any, Dict, Optional

from quart import Blueprint, current_app, jsonify, request, send_file

from .inspector import inspect_source
from .manager import CATEGORIES, TruckCADError, TruckCADManager, utc_now

truckcad_bp = Blueprint("truckcad", __name__, url_prefix="/api/truckcad")
manager = TruckCADManager()
_build_jobs: Dict[str, Dict[str, Any]] = {}
_build_lock = threading.Lock()
_cad_probe_cache: Dict[str, Any] = {"checked_at": 0.0, "status": None}

MESH_TO_STEP_EXTS = {".stl", ".obj", ".ply", ".off", ".dae", ".glb", ".gltf"}
CAD_TO_STL_EXTS = {".step", ".stp", ".igs", ".iges"}


def _error(message: str, code: int = 400):
    return jsonify({"status": "error", "error": str(message)}), code


def _active_or_error():
    if not manager.active_project_id():
        return None
    return manager.active_project_id()


def _update_job(job_id: str, **fields: Any) -> None:
    now = time.monotonic()
    with _build_lock:
        job = _build_jobs.get(job_id)
        if not job:
            return
        started = job.get("_started_mono", now)
        job.update(fields)
        job["elapsed_s"] = round(max(0.0, now - started), 1)
        job["updated_at"] = utc_now()


def _new_job(job_id: str, kind: str, detail: str) -> Dict[str, Any]:
    now_iso = utc_now()
    entry = {
        "job_id": job_id,
        "kind": kind,
        "stage": "QUEUED",
        "percent": 0,
        "detail": detail,
        "elapsed_s": 0.0,
        "log_tail": "",
        "created_at": now_iso,
        "updated_at": now_iso,
        "_started_mono": time.monotonic(),
    }
    with _build_lock:
        _build_jobs[job_id] = entry
    return entry


def _public_job(job: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in job.items() if not k.startswith("_")}


def _cadquery_python() -> Path:
    """Resolve the isolated CadQuery interpreter without changing the web runtime."""
    configured = os.environ.get("GP3D_CADQUERY_PYTHON")
    project_root = Path(__file__).resolve().parents[2]
    candidates = [Path(configured).expanduser()] if configured else []
    candidates.append(project_root / ".venv" / "bin" / "python")
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved.is_file() and os.access(resolved, os.X_OK):
            return resolved
    expected = candidates[0] if configured else candidates[-1]
    raise RuntimeError(
        "CadQuery worker interpreter is unavailable. Install CadQuery into "
        f"{project_root / '.venv'} (run: bash scripts/install.sh {project_root} "
        f"or python3 -m venv {project_root / '.venv'} && "
        f"{project_root / '.venv' / 'bin' / 'python'} -m pip install -r {project_root / 'requirements-cadquery-worker.txt'}) "
        f"or set GP3D_CADQUERY_PYTHON. Checked: {expected}"
    )


def _probe_cadquery_runtime(force: bool = False) -> Dict[str, Any]:
    """Quickly verify that the isolated worker interpreter exists AND can import cadquery."""
    now = time.monotonic()
    if not force and _cad_probe_cache["status"] is not None and (now - _cad_probe_cache["checked_at"]) < 20.0:
        return dict(_cad_probe_cache["status"])

    project_root = Path(__file__).resolve().parents[2]
    install_hint = (
        f"python3 -m venv {project_root / '.venv'} && "
        f"{project_root / '.venv' / 'bin' / 'python'} -m pip install -r {project_root / 'requirements-cadquery-worker.txt'}"
    )
    try:
        interpreter = _cadquery_python()
    except RuntimeError as exc:
        status = {"ok": False, "python": None, "error": str(exc), "install_hint": install_hint}
        _cad_probe_cache["checked_at"] = now
        _cad_probe_cache["status"] = status
        return dict(status)

    try:
        proc = subprocess.run(
            [
                str(interpreter),
                "-c",
                "import json, cadquery as cq, trimesh; print(json.dumps({'cadquery': cq.__version__, 'trimesh': trimesh.__version__}))",
            ],
            capture_output=True,
            text=True,
            timeout=25,
            check=False,
        )
        if proc.returncode == 0:
            versions = json.loads((proc.stdout or "{}").strip().splitlines()[-1])
            status = {
                "ok": True,
                "python": str(interpreter),
                "versions": versions,
                "error": None,
                "install_hint": install_hint,
            }
        else:
            err = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()
            status = {
                "ok": False,
                "python": str(interpreter),
                "error": f"cadquery import failed in {interpreter}: {err[-600:]}",
                "install_hint": install_hint,
            }
    except Exception as exc:
        status = {
            "ok": False,
            "python": str(interpreter),
            "error": f"Failed probing {interpreter}: {exc}",
            "install_hint": install_hint,
        }
    _cad_probe_cache["checked_at"] = now
    _cad_probe_cache["status"] = status
    return dict(status)


def _run_cadquery_worker(operation: str, *worker_args: str, timeout: int = 3600) -> Dict[str, Any]:
    """Run one geometry operation in the dedicated CadQuery/OCP environment."""
    project_root = Path(__file__).resolve().parents[2]
    interpreter = _cadquery_python()
    env = os.environ.copy()
    existing_pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = str(project_root) + (os.pathsep + existing_pythonpath if existing_pythonpath else "")
    env["PYTHONUNBUFFERED"] = "1"
    command = [str(interpreter), "-m", "src.truckcad.cad_worker", operation, *map(str, worker_args)]
    proc = subprocess.run(
        command,
        cwd=str(project_root),
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
        env=env,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "No worker output").strip()
        raise RuntimeError(
            f"CadQuery worker operation {operation!r} failed "
            f"(exit {proc.returncode}): {detail[-6000:]}"
        )
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"CadQuery worker returned invalid JSON: {proc.stdout[-2000:]}"
        ) from exc
    if payload.get("status") != "success":
        raise RuntimeError(payload.get("error") or "CadQuery worker reported an unknown error")
    result = payload.get("result")
    if not isinstance(result, dict):
        raise RuntimeError("CadQuery worker returned no result object")
    if proc.stderr:
        current_app.logger.info("CadQuery worker %s: %s", operation, proc.stderr[-4000:].strip())
    return result


@truckcad_bp.get("/worker-status")
async def worker_status():
    force = request.args.get("refresh") in {"1", "true", "yes"}
    status = await asyncio.to_thread(_probe_cadquery_runtime, force)
    return jsonify({"status": "success", "cad_worker": status})


@truckcad_bp.get("/catalog")
async def catalog():
    snapshot = manager.get_project()
    cad_worker = await asyncio.to_thread(_probe_cadquery_runtime, False)
    return jsonify({
        "status": "success",
        "format": "truckcad",
        "schema_version": 1,
        "categories": snapshot.get("categories") or manager.category_summary([]),
        "projects": manager.list_projects(),
        "active_project": snapshot,
        "source_extensions": sorted(manager_supported_extensions()),
        "cad_worker": cad_worker,
    })


def manager_supported_extensions():
    from .manager import SUPPORTED_SOURCE_EXTENSIONS
    return SUPPORTED_SOURCE_EXTENSIONS


@truckcad_bp.post("/project/create")
async def create_project():
    data = await request.get_json() or {}
    try:
        project = manager.create_project(data.get("project_name") or data.get("name") or "My Truck")
        return jsonify({"status": "success", **project}), 201
    except TruckCADError as exc:
        return _error(exc, 409 if "already exists" in str(exc) else 400)
    except Exception as exc:
        current_app.logger.exception("TruckCAD project creation failed")
        return _error(exc, 500)


@truckcad_bp.post("/project/activate")
async def activate_project():
    data = await request.get_json() or {}
    try:
        manager.set_active_project(str(data.get("project_id") or ""))
        return jsonify({"status": "success", **manager.get_project()})
    except TruckCADError as exc:
        return _error(exc, 404)


@truckcad_bp.post("/project/open")
async def open_project():
    files = await request.files
    file_obj = files.get("file")
    if not file_obj:
        return _error("Select a .truckcad project archive")
    filename = (file_obj.filename or "project.truckcad").lower()
    if not filename.endswith(".truckcad"):
        return _error("TruckCAD project archives must use the .truckcad extension")
    temp_root = Path(tempfile.mkdtemp(prefix="truckcad_upload_", dir=manager.root))
    temp_path = temp_root / "upload.truckcad"
    try:
        await asyncio.to_thread(file_obj.save, str(temp_path))
        project = await asyncio.to_thread(manager.open_archive, temp_path)
        return jsonify({"status": "success", **project})
    except TruckCADError as exc:
        return _error(exc, 422)
    except Exception as exc:
        current_app.logger.exception("TruckCAD project open failed")
        return _error(exc, 500)
    finally:
        shutil.rmtree(temp_root, ignore_errors=True)


@truckcad_bp.get("/project/export")
async def export_project():
    try:
        archive = await asyncio.to_thread(manager.project_archive)
        return await send_file(archive, as_attachment=True, attachment_filename=archive.name, mimetype="application/zip")
    except TruckCADError as exc:
        return _error(exc, 404)
    except Exception as exc:
        current_app.logger.exception("TruckCAD project export failed")
        return _error(exc, 500)


@truckcad_bp.get("/project")
async def current_project():
    return jsonify({"status": "success", **manager.get_project()})


@truckcad_bp.post("/parts/upload")
async def upload_parts():
    form = await request.form
    files = await request.files
    category = str(form.get("category") or "")
    subcategory = str(form.get("subcategory") or "")
    project_id = form.get("project_id") or manager.active_project_id()
    selected = files.getlist("files") or files.getlist("file")
    if not selected:
        return _error("No source files were selected")
    added = []
    errors = []
    for file_obj in selected:
        try:
            record = await asyncio.to_thread(
                manager.add_source_stream,
                file_obj.filename or "part.step",
                file_obj.stream,
                category,
                subcategory,
                project_id,
            )
            added.append(record)
        except Exception as exc:
            errors.append({"filename": file_obj.filename or "unknown", "error": str(exc)})
    status = "success" if added and not errors else ("partial" if added else "error")
    return jsonify({
        "status": status,
        "added": added,
        "errors": errors,
        "project": manager.get_project(project_id) if project_id else None,
    }), 200 if added else 422


@truckcad_bp.delete("/parts/<part_id>")
async def delete_part(part_id: str):
    project_id = manager.active_project_id()
    try:
        result = await asyncio.to_thread(manager.delete_part, part_id, project_id)
        return jsonify({
            "status": "success",
            "deleted_part_id": part_id,
            "removed_files": result["removed_files"],
            "project": manager.get_project(project_id),
        })
    except TruckCADError as exc:
        return _error(exc, 404)
    except Exception as exc:
        current_app.logger.exception("TruckCAD part delete failed")
        return _error(exc, 500)


@truckcad_bp.get("/parts/<part_id>/file")
async def get_part_file(part_id: str):
    try:
        project_id = manager.active_project_id()
        part = manager.get_part(part_id, project_id)
        variant = (request.args.get("variant") or "best").lower()
        target_format = (request.args.get("format") or "").lower().lstrip(".")
        selected: Optional[Path] = None

        if variant == "converted" or (target_format and variant not in {"source", "optimized"}):
            for item in reversed(part.get("generated_files", [])):
                if item.get("type") == "FORMAT_CONVERSION" and item.get("file"):
                    if target_format and str(item.get("format") or "").lower().lstrip(".") != target_format:
                        continue
                    candidate = manager.project_file_path(item["file"], project_id)
                    if candidate.is_file():
                        selected = candidate
                        break
            if selected is None:
                return _error(f"No converted {target_format.upper() or ''} derivative exists for this part yet".strip(), 404)
        elif variant in {"best", "optimized"}:
            for item in reversed(part.get("generated_files", [])):
                if item.get("type") == "OCCT_SAME_DOMAIN_OPTIMIZATION" and item.get("file"):
                    candidate = manager.project_file_path(item["file"], project_id)
                    if candidate.is_file():
                        selected = candidate
                        break
            if variant == "optimized" and selected is None:
                return _error("No optimized STEP derivative exists for this part yet", 404)
        if selected is None:
            selected = manager.source_path(part_id, project_id)
        response = await send_file(selected, as_attachment=True, attachment_filename=selected.name)
        response.headers["X-TruckCAD-Filename"] = selected.name
        response.headers["X-TruckCAD-Extension"] = selected.suffix.lower()
        response.headers["Access-Control-Expose-Headers"] = "Content-Disposition, X-TruckCAD-Filename, X-TruckCAD-Extension"
        return response
    except TruckCADError as exc:
        return _error(exc, 404)
    except Exception as exc:
        current_app.logger.exception("TruckCAD source download failed")
        return _error(exc, 500)



def _ensure_preview_stl(source_path: Path, cache_rel: str, project_id: str) -> Path:
    """Return a cached display STL for a STEP/STP file, generating it via CadQuery if needed."""
    cache_path = manager.project_file_path(cache_rel, project_id)
    if cache_path.is_file() and cache_path.stat().st_size > 0:
        if cache_path.stat().st_mtime >= source_path.stat().st_mtime:
            return cache_path
    try:
        import trimesh
        import numpy as np
        from src.importers import get_importer_for_extension

        importer = get_importer_for_extension(source_path.suffix.lower())
        result = importer.import_bytes(source_path.read_bytes(), filename=source_path.name)
        verts = np.ascontiguousarray(result.vertices, dtype=np.float64)
        indices = np.ascontiguousarray(result.indices, dtype=np.uint32).reshape((-1, 3))
        if len(verts) and len(indices):
            mesh = trimesh.Trimesh(vertices=verts[:, :3], faces=indices, process=False)
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            mesh.export(str(cache_path), file_type="stl")
            if cache_path.is_file() and cache_path.stat().st_size > 0:
                return cache_path
    except Exception as web_exc:
        current_app.logger.info("Web runtime STEP preview fallback to CadQuery worker: %s", web_exc)

    _run_cadquery_worker(
        "step-to-stl",
        str(source_path),
        "--output", str(cache_path),
        "--tolerance", "0.35",
        "--angular-tolerance", "0.35",
        timeout=900,
    )
    if not cache_path.is_file() or cache_path.stat().st_size == 0:
        raise RuntimeError(f"Preview STL generation produced no file for {source_path.name}")
    return cache_path


@truckcad_bp.get("/parts/<part_id>/preview-stl")
async def get_part_preview_stl(part_id: str):
    try:
        project_id = manager.active_project_id()
        part = manager.get_part(part_id, project_id)
        variant = (request.args.get("variant") or "best").lower()
        selected: Optional[Path] = None
        if variant in {"best", "optimized"}:
            for item in reversed(part.get("generated_files", [])):
                if item.get("type") == "OCCT_SAME_DOMAIN_OPTIMIZATION" and item.get("file"):
                    candidate = manager.project_file_path(item["file"], project_id)
                    if candidate.is_file():
                        selected = candidate
                        break
        if selected is None:
            selected = manager.source_path(part_id, project_id)
        if selected.suffix.lower() == ".stl":
            preview_path = selected
        elif selected.suffix.lower() in {".step", ".stp", ".igs", ".iges"}:
            cache_rel = f"generated/geometry_cache/{part_id}_{selected.stem}_preview.stl"
            preview_path = await asyncio.to_thread(_ensure_preview_stl, selected, cache_rel, project_id)
        else:
            return _error(f"STL preview is not needed or supported for {selected.suffix}", 415)
        response = await send_file(preview_path, as_attachment=True, attachment_filename=preview_path.name)
        response.headers["X-TruckCAD-Filename"] = preview_path.name
        response.headers["X-TruckCAD-Extension"] = ".stl"
        response.headers["Access-Control-Expose-Headers"] = "Content-Disposition, X-TruckCAD-Filename, X-TruckCAD-Extension"
        return response
    except TruckCADError as exc:
        return _error(exc, 404)
    except Exception as exc:
        current_app.logger.exception("TruckCAD part STL preview failed")
        return _error(exc, 500)


@truckcad_bp.get("/builds/<job_id>/preview-stl")
async def get_build_preview_stl(job_id: str):
    try:
        project_id = manager.active_project_id()
        if not project_id:
            return _error("No active TruckCAD project", 404)
        manifest = manager._load_manifest(project_id)
        build = next((item for item in manifest.get("builds", []) if item.get("job_id") == job_id), None)
        if not build:
            return _error("Drivetrain build not found", 404)
        step_path = manager.project_file_path(build["main_step"], project_id)
        if not step_path.is_file():
            return _error("Built STEP assembly is missing", 404)
        cache_rel = f"generated/geometry_cache/build_{job_id}_preview.stl"
        preview_path = await asyncio.to_thread(_ensure_preview_stl, step_path, cache_rel, project_id)
        response = await send_file(preview_path, as_attachment=True, attachment_filename=preview_path.name)
        response.headers["X-TruckCAD-Filename"] = preview_path.name
        response.headers["X-TruckCAD-Extension"] = ".stl"
        response.headers["Access-Control-Expose-Headers"] = "Content-Disposition, X-TruckCAD-Filename, X-TruckCAD-Extension"
        return response
    except TruckCADError as exc:
        return _error(exc, 404)
    except Exception as exc:
        current_app.logger.exception("TruckCAD build STL preview failed")
        return _error(exc, 500)


@truckcad_bp.post("/parts/<part_id>/inspect")
async def inspect_part(part_id: str):
    project_id = manager.active_project_id()
    try:
        source = manager.source_path(part_id, project_id)
        if source.suffix.lower() in {".step", ".stp"}:
            report = await asyncio.to_thread(
                _run_cadquery_worker, "inspect-step", str(source), timeout=900
            )
        else:
            report = await asyncio.to_thread(inspect_source, source)
        report_path = manager.project_file_path(f"reports/inspection/{part_id}_inspection.json", project_id)
        report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

        def update(part, _project_dir):
            part["inspection"] = report
            part["state"] = "INSPECTED"
            part.setdefault("revisions", []).append({"revision": part.get("revision", "A"), "type": "INSPECTION", "report": f"reports/inspection/{part_id}_inspection.json", "created_at": utc_now()})
        record = manager.update_part(part_id, update, project_id)
        return jsonify({"status": "success", "part": record, "inspection": report})
    except TruckCADError as exc:
        return _error(exc, 404)
    except Exception as exc:
        current_app.logger.exception("TruckCAD part inspection failed")
        return _error(exc, 422)


@truckcad_bp.post("/parts/<part_id>/optimize-step")
async def optimize_step_part(part_id: str):
    project_id = manager.active_project_id()
    try:
        source = manager.source_path(part_id, project_id)
        if source.suffix.lower() not in {".step", ".stp"}:
            return _error("Lossless same-domain optimization currently accepts STEP/STP B-rep inputs only", 415)
        part = manager.get_part(part_id, project_id)
        out_rel = f"generated/optimized/{part['category']}/{part_id}_{source.stem}_optimized.step"
        report_rel = f"reports/reconstruction/{part_id}_occt_optimization.json"
        output = manager.project_file_path(out_rel, project_id)
        report_path = manager.project_file_path(report_rel, project_id)

        optimizer_options = {
            "enabled": True,
            "unify_faces": True,
            "unify_edges": True,
            "concat_bspline_edges": True,
            "shape_fix_before": True,
            "shape_fix_after": True,
            "validate": True,
            "max_bbox_delta_mm": 1e-5,
            "max_relative_volume_delta": 1e-7,
        }
        report = await asyncio.to_thread(
            _run_cadquery_worker,
            "optimize-step",
            str(source),
            "--output", str(output),
            "--report", str(report_path),
            "--options-json", json.dumps(optimizer_options),
            "--schema", "AP242",
            timeout=3600,
        )
        generated = {
            "type": "OCCT_SAME_DOMAIN_OPTIMIZATION",
            "file": out_rel,
            "report": report_rel,
            "created_at": utc_now(),
            "size_ratio": report.get("size_ratio"),
            "optimized": report.get("optimized"),
        }

        def update(record, _project_dir):
            record.setdefault("generated_files", []).append(generated)
            if report.get("optimized"):
                record["state"] = "OPTIMIZED"
            record.setdefault("revisions", []).append({"revision": record.get("revision", "A"), "type": "OCCT_OPTIMIZATION", "file": out_rel, "created_at": utc_now()})
        updated = manager.update_part(part_id, update, project_id)
        return jsonify({"status": "success", "part": updated, "optimization": report, "generated_file": out_rel})
    except TruckCADError as exc:
        return _error(exc, 404)
    except Exception as exc:
        current_app.logger.exception("TruckCAD STEP optimization failed")
        return _error(exc, 422)


def _run_format_conversion(job_id: str, project_id: str, part_id: str, target_format: str) -> None:
    """Convert an uploaded part between mesh (STL/OBJ/PLY/...) and STEP in the background."""
    log_lines = deque(maxlen=200)

    def _log(msg: str, stage: Optional[str] = None, percent: Optional[int] = None, detail: Optional[str] = None) -> None:
        ts = time.strftime("%H:%M:%S")
        log_lines.append(f"[{ts}] {msg}")
        fields: Dict[str, Any] = {"log_tail": "\n".join(log_lines)}
        if stage is not None:
            fields["stage"] = stage
        if percent is not None:
            fields["percent"] = int(max(0, min(100, percent)))
        if detail is not None:
            fields["detail"] = detail
        _update_job(job_id, **fields)

    try:
        import numpy as np
        from src.importers import get_importer_for_extension
        from src.importers.occt_importer import build_step_from_mesh_to_file

        source = manager.source_path(part_id, project_id)
        part = manager.get_part(part_id, project_id)
        src_ext = source.suffix.lower()
        target_fmt = target_format.lower().lstrip(".")
        if target_fmt == "stp":
            target_fmt = "step"

        _log(f"Starting conversion: {source.name} ({src_ext}) -> .{target_fmt}", "READING", 5, f"Reading {source.name}")
        raw_bytes = source.read_bytes()
        _log(f"Loaded {len(raw_bytes):,} bytes from disk", "IMPORTING", 12, f"Loaded {len(raw_bytes) / 1048576:.2f} MB")

        def _pcb(stage_name: str, detail_msg: str = "", pct: int = 0) -> None:
            mapped = 12 + int(0.45 * max(0, min(100, pct)))
            _log(f"{stage_name}: {detail_msg}" if detail_msg else stage_name, stage_name.upper(), mapped, detail_msg or stage_name)

        out_rel = f"generated/converted/{part['category']}/{part_id}_{source.stem}.{target_fmt}"
        output = manager.project_file_path(out_rel, project_id)

        used_cadquery_direct = False
        try:
            importer = get_importer_for_extension(src_ext)
            result = importer.import_bytes(raw_bytes, filename=source.name, progress_cb=_pcb)
            verts = np.ascontiguousarray(result.vertices, dtype=np.float32)
            indices = np.ascontiguousarray(result.indices, dtype=np.uint32).reshape(-1)
            if not len(verts) or not len(indices):
                raise RuntimeError("Source file contained no convertible triangle geometry")
        except Exception as imp_exc:
            if target_fmt == "stl" and src_ext in {".step", ".stp"}:
                _log(f"Web importer failed ({imp_exc}); falling back to isolated CadQuery worker...", "CONVERTING", 55, "Converting via CadQuery worker")
                _run_cadquery_worker(
                    "step-to-stl",
                    str(source),
                    "--output", str(output),
                    "--tolerance", "0.35",
                    "--angular-tolerance", "0.35",
                    timeout=900,
                )
                used_cadquery_direct = True
                verts = np.zeros((0, 8), dtype=np.float32)
                indices = np.zeros((0,), dtype=np.uint32)
            else:
                raise

        if used_cadquery_direct:
            pass
        elif target_fmt == "step":
            _log(f"Converting {len(verts):,} verts / {len(indices)//3:,} tris to STEP with primitive fitting...", "CONVERTING", 60, "Building B-Rep / AP214 STEP")

            def _step_cb(stage_name: str, detail_msg: str = "", pct: int = 0) -> None:
                mapped = 58 + int(0.38 * max(0, min(100, pct)))
                _log(f"{stage_name}: {detail_msg}" if detail_msg else stage_name, stage_name.upper(), mapped, detail_msg or stage_name)

            build_step_from_mesh_to_file(verts, indices, str(output), name=source.stem, progress_cb=_step_cb)
        elif target_fmt == "stl":
            import trimesh
            _log(f"Exporting {len(verts):,} verts / {len(indices)//3:,} tris to binary STL...", "CONVERTING", 72, "Writing binary STL")
            positions = np.ascontiguousarray(verts[:, :3], dtype=np.float64)
            faces = indices.reshape((-1, 3))
            mesh = trimesh.Trimesh(vertices=positions, faces=faces, process=False)
            mesh.export(str(output), file_type="stl")
        else:
            raise ValueError(f"Unsupported conversion target format: .{target_fmt}")

        out_bytes = output.stat().st_size
        gen_record = {
            "type": "FORMAT_CONVERSION",
            "format": target_fmt,
            "source_extension": src_ext,
            "file": out_rel,
            "bytes": out_bytes,
            "created_at": utc_now(),
        }

        def update(record, _project_dir):
            record.setdefault("generated_files", []).append(gen_record)
            record.setdefault("revisions", []).append({
                "revision": record.get("revision", "A"),
                "type": f"CONVERT_TO_{target_fmt.upper()}",
                "file": out_rel,
                "created_at": utc_now(),
            })

        updated = manager.update_part(part_id, update, project_id)
        _log(f"Conversion complete: {output.name} ({out_bytes / 1048576:.2f} MB)", "COMPLETE", 100, f"Converted to .{target_fmt.upper()} ({out_bytes / 1048576:.2f} MB)")
        _update_job(job_id, part=updated, generated_file=out_rel, target_format=target_fmt, return_code=0)
    except Exception as exc:
        _log(f"ERROR: {type(exc).__name__}: {exc}", "FAILED", 100, f"Conversion failed: {exc}")
        _update_job(job_id, error=str(exc), return_code=1)


@truckcad_bp.post("/parts/<part_id>/convert")
async def convert_part_format(part_id: str):
    project_id = _active_or_error()
    if not project_id:
        return _error("Create or open a TruckCAD project first", 409)
    try:
        part = manager.get_part(part_id, project_id)
        src_ext = str(part.get("source_extension") or "").lower()
    except TruckCADError as exc:
        return _error(exc, 404)

    data = await request.get_json(silent=True) or {}
    requested = str(data.get("target_format") or "").strip().lower().lstrip(".")
    if not requested:
        if src_ext in MESH_TO_STEP_EXTS:
            requested = "step"
        elif src_ext in CAD_TO_STL_EXTS:
            requested = "stl"
        else:
            return _error(f"Format conversion does not support source extension {src_ext or '(unknown)'}", 415)
    if requested == "stp":
        requested = "step"
    if requested not in {"step", "stl"}:
        return _error(f"Unsupported target format: {requested}. Choose 'step' or 'stl'.", 400)
    if requested == src_ext.lstrip(".") or (requested == "step" and src_ext == ".stp"):
        return _error(f"Part is already in {requested.upper()} format", 400)

    job_id = "truckcad_conv_" + uuid.uuid4().hex[:10]
    _new_job(job_id, "FORMAT_CONVERSION", f"Queued conversion of {part_id} to .{requested.upper()}")
    thread = threading.Thread(
        target=_run_format_conversion,
        args=(job_id, project_id, part_id, requested),
        daemon=True,
    )
    thread.start()
    return jsonify({
        "status": "accepted",
        "job_id": job_id,
        "part_id": part_id,
        "target_format": requested,
    }), 202


def _run_reference_drivetrain_build(job_id: str, project_id: str) -> None:
    """Run the fixed, bundled v9.1 drivetrain builder with live progress and full error reporting."""
    source_engine = Path(__file__).resolve().parent / "reference_drivetrain"
    work_root = manager.root / "jobs" / job_id
    work_engine = work_root / "engine"
    log_path = work_root / "build.log"
    log_lines: deque[str] = deque(maxlen=400)
    full_log_parts = []

    def _record_line(line: str) -> None:
        clean = line.rstrip("\r\n")
        if not clean:
            return
        ts = time.strftime("%H:%M:%S")
        log_lines.append(f"[{ts}] {clean}")
        full_log_parts.append(clean)

    def _progress_from_line(line: str, current_pct: int) -> tuple[int, Optional[str]]:
        low = line.lower()
        if "hm290" in low or "clutch" in low:
            return max(current_pct, 22), "Building HM290 transmission geometry"
        if "np205" in low or "awd" in low:
            return max(current_pct, 42), "Building NP205 transfer case geometry"
        if "adapter" in low or "hardware" in low or "bolt" in low:
            return max(current_pct, 58), "Building adapter & hardware"
        if "interference" in low:
            return max(current_pct, 70), line.strip()[:120]
        if "export" in low or ".step" in low or "bom" in low:
            return max(current_pct, 84), line.strip()[:120]
        return min(90, current_pct + (1 if len(full_log_parts) % 3 == 0 else 0)), None

    try:
        work_root.mkdir(parents=True, exist_ok=True)
        _record_line("Checking isolated CadQuery worker runtime...")
        _update_job(job_id, stage="CHECKING", percent=4, detail="Checking isolated CadQuery runtime", log_tail="\n".join(log_lines))

        probe = _probe_cadquery_runtime(force=True)
        if not probe.get("ok"):
            err_msg = probe.get("error") or "CadQuery is not available in the isolated worker venv."
            hint = probe.get("install_hint") or ""
            _record_line(f"ERROR: {err_msg}")
            if hint:
                _record_line(f"FIX: {hint}")
            log_path.write_text("\n".join(full_log_parts), encoding="utf-8")
            _update_job(
                job_id,
                stage="FAILED",
                percent=100,
                error=err_msg,
                detail="CadQuery worker is not installed or failed to import",
                log_tail="\n".join(log_lines),
                return_code=1,
            )
            return

        versions = probe.get("versions") or {}
        _record_line(f"CadQuery runtime OK: {probe['python']} (cadquery={versions.get('cadquery')}, trimesh={versions.get('trimesh')})")
        _update_job(job_id, stage="PREPARING", percent=10, detail="Copying reference drivetrain engine to isolated job workspace", log_tail="\n".join(log_lines))

        shutil.copytree(source_engine, work_engine, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "build"))
        cadquery_python = Path(probe["python"])
        build_env = os.environ.copy()
        build_env["PYTHONUNBUFFERED"] = "1"

        _record_line("Launching: python -m assemblies.build_full_drivetrain")
        pct = 15
        _update_job(job_id, stage="BUILDING", percent=pct, detail="Running HM290 + NP205 CadQuery generator", log_tail="\n".join(log_lines))

        proc = subprocess.Popen(
            [str(cadquery_python), "-m", "assemblies.build_full_drivetrain"],
            cwd=str(work_engine),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            env=build_env,
        )
        assert proc.stdout is not None
        deadline = time.monotonic() + 3600
        for raw_line in proc.stdout:
            _record_line(raw_line)
            pct, stage_detail = _progress_from_line(raw_line, pct)
            _update_job(
                job_id,
                stage="BUILDING",
                percent=pct,
                detail=stage_detail or raw_line.strip()[:120] or "Building HM290 + NP205...",
                log_tail="\n".join(log_lines),
            )
            if time.monotonic() > deadline:
                proc.kill()
                raise subprocess.TimeoutExpired(proc.args, 3600)

        return_code = proc.wait(timeout=30)
        log_path.write_text("\n".join(full_log_parts)[-2_000_000:], encoding="utf-8")

        build_root = work_engine / "build"
        main_step = build_root / "step" / "Full_Drivetrain.step"
        bom = build_root / "bom_manifest.json"
        if return_code != 0 or not main_step.is_file() or not bom.is_file():
            tail_excerpt = "\n".join(list(log_lines)[-12:])
            raise RuntimeError(f"Drivetrain builder exited {return_code}.\n{tail_excerpt}")

        _update_job(job_id, stage="SAVING", percent=93, detail="Copying generated STEP files & BOM into project", log_tail="\n".join(log_lines))
        target_root = manager.project_file_path(f"generated/STEP/Drivetrain_{job_id}", project_id)
        target_root.mkdir(parents=True, exist_ok=True)
        step_dir = build_root / "step"
        for item in step_dir.glob("*.step"):
            shutil.copy2(item, target_root / item.name)
        bom_rel = f"reports/BOM/drivetrain_bom_{job_id}.json"
        bom_target = manager.project_file_path(bom_rel, project_id)
        shutil.copy2(bom, bom_target)
        main_rel = f"generated/STEP/Drivetrain_{job_id}/Full_Drivetrain.step"
        summary = json.loads(bom.read_text(encoding="utf-8"))
        build_record = {
            "job_id": job_id,
            "type": "REFERENCE_DRIVETRAIN_BUILD",
            "engine": "HM290_NP205_CadQuery_v9.1",
            "status": "COMPLETE",
            "main_step": main_rel,
            "bom": bom_rel,
            "part_count": summary.get("part_count"),
            "created_at": utc_now(),
        }
        manifest_path = manager._project_dir(project_id) / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest.setdefault("builds", []).append(build_record)
        manifest["modified_at"] = utc_now()
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

        _record_line(f"COMPLETE: Built {summary.get('part_count', 0)} drivetrain components -> {main_rel}")
        _update_job(
            job_id,
            stage="COMPLETE",
            percent=100,
            detail=f"Built {summary.get('part_count', 0)} drivetrain components",
            return_code=0,
            build=build_record,
            log_tail="\n".join(log_lines),
        )
    except subprocess.TimeoutExpired:
        _record_line("ERROR: Drivetrain build exceeded the 60-minute limit")
        _update_job(job_id, stage="FAILED", percent=100, error="Drivetrain build exceeded the 60-minute limit", log_tail="\n".join(log_lines), return_code=124)
    except Exception as exc:
        _record_line(f"ERROR: {type(exc).__name__}: {exc}")
        _update_job(job_id, stage="FAILED", percent=100, error=str(exc), detail=str(exc).splitlines()[0][:140], log_tail="\n".join(log_lines), return_code=1)


@truckcad_bp.post("/build/drivetrain")
async def start_drivetrain_build():
    project_id = _active_or_error()
    if not project_id:
        return _error("Create or open a TruckCAD project first", 409)
    job_id = "truckcad_" + uuid.uuid4().hex[:12]
    _new_job(job_id, "REFERENCE_DRIVETRAIN_BUILD", "Drivetrain build queued")
    thread = threading.Thread(target=_run_reference_drivetrain_build, args=(job_id, project_id), daemon=True)
    thread.start()
    return jsonify({"status": "accepted", "job_id": job_id, "project_id": project_id}), 202


@truckcad_bp.get("/builds/<job_id>/file")
async def get_built_assembly_file(job_id: str):
    try:
        project_id = manager.active_project_id()
        if not project_id:
            return _error("No active TruckCAD project", 404)
        manifest = manager._load_manifest(project_id)
        build = next((item for item in manifest.get("builds", []) if item.get("job_id") == job_id), None)
        if not build:
            return _error("Drivetrain build not found", 404)
        step_path = manager.project_file_path(build["main_step"], project_id)
        if not step_path.is_file():
            return _error("Built STEP assembly is missing", 404)
        response = await send_file(step_path, as_attachment=True, attachment_filename=step_path.name)
        response.headers["X-TruckCAD-Filename"] = step_path.name
        response.headers["X-TruckCAD-Extension"] = step_path.suffix.lower()
        response.headers["Access-Control-Expose-Headers"] = "Content-Disposition, X-TruckCAD-Filename, X-TruckCAD-Extension"
        return response
    except TruckCADError as exc:
        return _error(exc, 404)
    except Exception as exc:
        current_app.logger.exception("TruckCAD assembly download failed")
        return _error(exc, 500)



def _build_cadquery_script(
    part_id: str,
    part_name: str,
    source_name: str,
    bbox_min: list[float],
    bbox_max: list[float],
    extents: list[float],
    volume_cm3: float,
    vertex_count: int,
    tri_count: int,
    primitives: list[dict],
    source_path: str = "",
) -> str:
    """Generate an editable CadQuery Python module from mesh bounds & fitted primitives."""
    cx = (bbox_min[0] + bbox_max[0]) * 0.5
    cy = (bbox_min[1] + bbox_max[1]) * 0.5
    cz = (bbox_min[2] + bbox_max[2]) * 0.5
    lines = [
        '"""',
        f'Auto-generated parametric CadQuery template for {part_name} ({part_id}).',
        f'Source: {source_name}',
        f'Mesh stats: {vertex_count:,} vertices, {tri_count:,} triangles',
        f'Bounding box (mm): X={extents[0]:.3f}, Y={extents[1]:.3f}, Z={extents[2]:.3f}',
        f'Estimated volume: {volume_cm3:.3f} cm^3',
        f'Detected analytical primitives: {len(primitives)}',
        '"""',
        'import math',
        'import cadquery as cq',
        '',
        f'PART_ID = {part_id!r}',
        f'PART_NAME = {part_name!r}',
        f'BBOX_MIN_MM = [{bbox_min[0]:.4f}, {bbox_min[1]:.4f}, {bbox_min[2]:.4f}]',
        f'BBOX_MAX_MM = [{bbox_max[0]:.4f}, {bbox_max[1]:.4f}, {bbox_max[2]:.4f}]',
        f'EXTENTS_MM = [{extents[0]:.4f}, {extents[1]:.4f}, {extents[2]:.4f}]',
        f'CENTER_MM = [{cx:.4f}, {cy:.4f}, {cz:.4f}]',
        '',
        'DETECTED_PRIMITIVES = [',
    ]
    max_ext = max(float(extents[0]), float(extents[1]), float(extents[2]), 1.0)
    seen_sigs = set()
    kept_prims = []
    for prim in primitives:
        kind = prim.get("type") or prim.get("kind") or "unknown"
        if kind == "unknown":
            if "ref_radius" in prim and "half_angle_deg" in prim:
                kind = "cone"
            elif "axis" in prim and "height" in prim and "radius" in prim:
                kind = "cylinder"
            elif "center" in prim and "radius" in prim:
                kind = "sphere"
        if kind not in ("cylinder", "cone", "sphere"):
            continue
        is_full = prim.get("is_full")
        rad = float(prim.get("radius") or prim.get("ref_radius") or 0.0)
        # Filter out sweeping partial-arc fillets that create huge phantom cylinders/spheres
        if is_full is not None and float(is_full) == 0.0 and rad > max_ext * 0.65:
            continue
        # Filter out sweeping organic body-panel approximations & large sphere clusters
        min_ext = max(min(float(extents[0]), float(extents[1]), float(extents[2])), 1.0)
        if kind == "sphere" and (rad > min_ext * 0.35 or rad > max_ext * 0.25):
            continue
        if kind == "cylinder" and (rad > max_ext * 0.45 or (is_full is not None and float(is_full) == 0.0 and rad > min_ext * 0.35)):
            continue
        entry = {"kind": kind}
        for key in ("radius", "height", "ref_radius", "half_angle_deg", "is_full", "arc_span_rad"):
            if key in prim and prim[key] is not None:
                val = float(prim[key]) if isinstance(prim[key], (int, float)) else prim[key]
                if key == "height" and isinstance(val, float):
                    val = max(0.05, min(val, max_ext * 1.15))
                entry[key] = round(val, 5) if isinstance(val, float) else val
        for key in ("center", "axis", "origin", "apex"):
            if key in prim and prim[key] is not None:
                entry[key] = [round(float(v), 5) for v in prim[key]]
        pos_ref = entry.get("origin") or entry.get("center") or [0.0, 0.0, 0.0]
        ax_ref = entry.get("axis") or [0.0, 0.0, 1.0]
        sig = (
            kind,
            round(float(entry.get("radius") or entry.get("ref_radius") or 0.0), 1),
            round(float(entry.get("height") or 0.0), 1),
            tuple(round(float(v), 0) for v in pos_ref),
            tuple(round(abs(float(v)), 1) for v in ax_ref),
        )
        if sig in seen_sigs:
            continue
        seen_sigs.add(sig)
        kept_prims.append(entry)
        if len(kept_prims) >= 120:
            break
    for entry in kept_prims:
        lines.append(f'    {entry!r},')
    lines += [
        ']',
        '',
        '',
        'def _align_vector(axis):',
        '    ax, ay, az = axis',
        '    norm = math.sqrt(ax * ax + ay * ay + az * az) or 1.0',
        '    return cq.Vector(ax / norm, ay / norm, az / norm)',
        '',
        '',
        'def build_envelope() -> cq.Workplane:',
        '    """Bounding-box datum envelope in vehicle/source coordinates (mm)."""',
        '    return (',
        '        cq.Workplane("XY")',
        '        .box(max(EXTENTS_MM[0], 0.1), max(EXTENTS_MM[1], 0.1), max(EXTENTS_MM[2], 0.1))',
        '        .translate(tuple(CENTER_MM))',
        '    )',
        '',
        '',
        'def build_primitives() -> list[cq.Workplane]:',
        '    """Construct CadQuery solids for every detected cylinder, cone, and sphere."""',
        '    solids = []',
        '    for prim in DETECTED_PRIMITIVES:',
        '        kind = prim.get("kind") or prim.get("type")',
        '        try:',
        '            if kind == "cylinder":',
        '                r = max(float(prim.get("radius", 1.0)), 0.05)',
        '                h = max(float(prim.get("height", 1.0)), 0.05)',
        '                origin = tuple(prim.get("origin") or prim.get("center") or CENTER_MM)',
        '                axis = _align_vector(prim.get("axis") or [0.0, 0.0, 1.0])',
        '                solids.append(cq.Workplane(cq.Plane(origin=origin, normal=axis)).circle(r).extrude(h))',
        '            elif kind == "sphere":',
        '                r = max(float(prim.get("radius", 1.0)), 0.05)',
        '                center = tuple(prim.get("center") or CENTER_MM)',
        '                solids.append(cq.Workplane("XY").sphere(r).translate(center))',
        '            elif kind == "cone":',
        '                r1 = max(float(prim.get("ref_radius", 1.0)), 0.05)',
        '                h = max(float(prim.get("height", 5.0)), 0.05)',
        '                half = math.radians(max(1.0, min(85.0, float(prim.get("half_angle_deg", 15.0)))))',
        '                r2 = max(0.05, r1 + h * math.tan(half))',
        '                origin = tuple(prim.get("origin") or CENTER_MM)',
        '                axis = _align_vector(prim.get("axis") or [0.0, 0.0, 1.0])',
        '                solids.append(cq.Workplane(cq.Plane(origin=origin, normal=axis)).add(cq.Solid.makeCone(r1, r2, h)))',
        '        except Exception:',
        '            continue',
        '    return solids',
        '',
        '',
        'INCLUDE_ENVELOPE = False  # Set True to include the outer bounding-box datum',
        '',
        '',
        'SOURCE_FILE = ' + repr(source_name),
        'SOURCE_PATH = ' + repr(source_path or source_name),
        'RECONSTRUCT_MODE = "exact_source"  # Options: "exact_source" | "mesh_sew" | "primitives"',
        '',
        '',
        'def load_exact_source(source_path: str | None = None) -> cq.Workplane:',
        '    """Accurately reproduce STEP/IGES/STL geometry without lossy primitive guessing."""',
        '    from pathlib import Path',
        '    candidates = [source_path, SOURCE_PATH, SOURCE_FILE]',
        '    try:',
        '        here = Path(__file__).resolve().parent',
        '        candidates += [str(here / SOURCE_FILE), str(here.parent / SOURCE_FILE), str(here.parent.parent / "parts" / SOURCE_FILE)]',
        '    except Exception:',
        '        pass',
        '    path = next((Path(c) for c in candidates if c and Path(c).is_file()), None)',
        '    if path is None:',
        '        raise FileNotFoundError(f"Source file not found in candidates: {candidates}")',
        '    ext = path.suffix.lower()',
        '    if ext in (".step", ".stp"):',
        '        # Authoritative exact NURBS/B-Rep import (zero tessellation loss)',
        '        return cq.importers.importStep(str(path))',
        '    if ext in (".iges", ".igs"):',
        '        return cq.importers.importShape("IGES", str(path))',
        '    if ext in (".stl", ".obj", ".ply", ".3mf"):',
        '        # Exact triangle/coplanar n-gon B-Rep reconstruction via OCCT sewing + unification',
        '        import trimesh',
        '        from OCP.gp import gp_Pnt',
        '        from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace, BRepBuilderAPI_Sewing, BRepBuilderAPI_MakeSolid',
        '        from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain',
        '        from OCP.TopoDS import TopoDS',
        '        mesh = trimesh.load(str(path), force="mesh", process=True)',
        '        mesh.merge_vertices()',
        '        sewing = BRepBuilderAPI_Sewing(1e-3)',
        '        verts = mesh.vertices',
        '        for tri in mesh.faces:',
        '            p0, p1, p2 = (gp_Pnt(float(verts[i][0]), float(verts[i][1]), float(verts[i][2])) for i in tri)',
        '            poly = BRepBuilderAPI_MakePolygon(p0, p1, p2, True)',
        '            if poly.IsDone():',
        '                face = BRepBuilderAPI_MakeFace(poly.Wire(), True)',
        '                if face.IsDone():',
        '                    sewing.Add(face.Face())',
        '        sewing.Perform()',
        '        sewed = sewing.SewedShape()',
        '        # Merge coplanar triangles into clean exact n-gon planar faces',
        '        unify = ShapeUpgrade_UnifySameDomain(sewed, True, True, False)',
        '        unify.Build()',
        '        unified = unify.Shape()',
        '        try:',
        '            solid_maker = BRepBuilderAPI_MakeSolid(TopoDS.Shell_s(unified))',
        '            if solid_maker.IsDone():',
        '                return cq.Workplane("XY").add(cq.Shape.cast(solid_maker.Solid()))',
        '        except Exception:',
        '            pass',
        '        return cq.Workplane("XY").add(cq.Shape.cast(unified))',
        '    raise ValueError(f"Unsupported source format for exact CadQuery load: {ext}")',
        '',
        '',
        'def build_part(source_path: str | None = None) -> cq.Assembly:',
        '    """Return an exact manifest-faithful CadQuery assembly (default: exact_source)."""',
        '    asm = cq.Assembly(name=f"{PART_ID}_{PART_NAME}")',
        '    if RECONSTRUCT_MODE in ("exact_source", "mesh_sew"):',
        '        try:',
        '            exact = load_exact_source(source_path)',
        '            asm.add(exact, name="exact_body", color=cq.Color(0.24, 0.72, 0.96, 1.0))',
        '            if INCLUDE_ENVELOPE:',
        '                asm.add(build_envelope(), name="envelope", color=cq.Color(0.55, 0.65, 0.78, 0.25))',
        '            return asm',
        '        except Exception as exc:',
        '            print(f"[warn] exact_source load failed ({exc}); falling back to envelope")',
        '    if RECONSTRUCT_MODE == "primitives":',
        '        for idx, solid in enumerate(build_primitives(), start=1):',
        '            asm.add(solid, name=f"primitive_{idx:03d}", color=cq.Color(0.18, 0.62, 0.96, 1.0))',
        '    if INCLUDE_ENVELOPE or not asm.children:',
        '        asm.add(build_envelope(), name="envelope", color=cq.Color(0.55, 0.65, 0.78, 0.35))',
        '    return asm',
        '',
        '',
        'if __name__ == "__main__":',
        '    result = build_part()',
        '    out_step = f"{PART_ID}_{PART_NAME}_cadquery.step"',
        '    result.save(out_step, exportType="STEP")',
        '    print(f"Saved {out_step} with {len(result.children)} solid(s)")',
        '',
    ]
    return "\n".join(lines)


def _run_to_cadquery_job(job_id: str, project_id: str, part_id: str) -> None:
    log_lines = deque(maxlen=200)

    def _log(msg: str, stage: Optional[str] = None, percent: Optional[int] = None, detail: Optional[str] = None) -> None:
        ts = time.strftime("%H:%M:%S")
        log_lines.append(f"[{ts}] {msg}")
        fields: Dict[str, Any] = {"log_tail": "\n".join(log_lines)}
        if stage is not None:
            fields["stage"] = stage
        if percent is not None:
            fields["percent"] = int(max(0, min(100, percent)))
        if detail is not None:
            fields["detail"] = detail
        _update_job(job_id, **fields)

    try:
        import numpy as np
        from src.importers import get_importer_for_extension
        from src.core.primitive_fitter import detect_analytical_primitives

        source = manager.source_path(part_id, project_id)
        part = manager.get_part(part_id, project_id)
        _log(f"Reading {source.name} for CadQuery reconstruction...", "READING", 10, f"Reading {source.name}")
        importer = get_importer_for_extension(source.suffix.lower())
        result = importer.import_bytes(source.read_bytes(), filename=source.name)
        verts = np.ascontiguousarray(result.vertices, dtype=np.float32)
        indices = np.ascontiguousarray(result.indices, dtype=np.uint32).reshape(-1)
        if not len(verts) or not len(indices):
            raise RuntimeError("No triangle geometry found in source file")

        positions = verts[:, :3]
        tris = indices.reshape((-1, 3))
        bbox_min = positions.min(axis=0).tolist()
        bbox_max = positions.max(axis=0).tolist()
        extents = (positions.max(axis=0) - positions.min(axis=0)).tolist()
        vol_cm3 = float(getattr(result, "volume_cm3", 0.0) or 0.0)

        _log(f"Fitting analytical primitives on {len(positions):,} verts / {len(tris):,} tris...", "FITTING", 45, "Detecting cylinders, cones & spheres")

        def _pcb(stage_name: str, detail_msg: str = "", pct: int = 0) -> None:
            mapped = 45 + int(0.40 * max(0, min(100, pct)))
            _log(f"{stage_name}: {detail_msg}" if detail_msg else stage_name, "FITTING", mapped, detail_msg or stage_name)

        fitted, _remaining = detect_analytical_primitives(positions, tris, progress_cb=_pcb)
        _log(f"Detected {len(fitted)} analytical primitive(s)", "GENERATING", 88, f"Writing CadQuery script ({len(fitted)} primitives)")

        script_rel = f"cadquery/{part['category']}/{part_id}_{source.stem}.py"
        script_path = manager.project_file_path(script_rel, project_id)
        script_text = _build_cadquery_script(
            part_id=part_id,
            part_name=part.get("name") or source.stem,
            source_name=source.name,
            source_path=str(source.resolve()),
            bbox_min=bbox_min,
            bbox_max=bbox_max,
            extents=extents,
            volume_cm3=vol_cm3,
            vertex_count=int(len(positions)),
            tri_count=int(len(tris)),
            primitives=fitted,
        )
        script_path.write_text(script_text, encoding="utf-8")

        def update(record, _project_dir):
            record["cadquery_source"] = script_rel
            record["cadquery_primitives_count"] = len(fitted)
            record.setdefault("revisions", []).append({
                "revision": record.get("revision", "A"),
                "type": "CADQUERY_TEMPLATE",
                "file": script_rel,
                "created_at": utc_now(),
            })

        updated = manager.update_part(part_id, update, project_id)
        _log(f"Saved CadQuery script: {script_rel}", "COMPLETE", 100, f"Created {script_path.name} ({len(fitted)} primitives)")
        _update_job(job_id, part=updated, cadquery_source=script_rel, primitive_count=len(fitted), return_code=0)
    except Exception as exc:
        _log(f"ERROR: {type(exc).__name__}: {exc}", "FAILED", 100, f"CadQuery generation failed: {exc}")
        _update_job(job_id, error=str(exc), return_code=1)


@truckcad_bp.post("/parts/<part_id>/to-cadquery")
async def generate_cadquery_part(part_id: str):
    project_id = _active_or_error()
    if not project_id:
        return _error("Create or open a TruckCAD project first", 409)
    try:
        manager.get_part(part_id, project_id)
    except TruckCADError as exc:
        return _error(exc, 404)
    job_id = "truckcad_cq_" + uuid.uuid4().hex[:10]
    _new_job(job_id, "CADQUERY_GENERATION", f"Queued CadQuery script generation for {part_id}")
    thread = threading.Thread(target=_run_to_cadquery_job, args=(job_id, project_id, part_id), daemon=True)
    thread.start()
    return jsonify({"status": "accepted", "job_id": job_id, "part_id": part_id}), 202


@truckcad_bp.get("/parts/<part_id>/cadquery")
async def get_part_cadquery_script(part_id: str):
    try:
        project_id = manager.active_project_id()
        part = manager.get_part(part_id, project_id)
        rel = part.get("cadquery_source")
        if not rel:
            return _error("No CadQuery script generated for this part yet", 404)
        path = manager.project_file_path(rel, project_id)
        if not path.is_file():
            return _error("CadQuery script file is missing", 404)
        return jsonify({
            "status": "success",
            "part_id": part_id,
            "file": rel,
            "filename": path.name,
            "content": path.read_text(encoding="utf-8"),
            "script": path.read_text(encoding="utf-8"),
        })
    except TruckCADError as exc:
        return _error(exc, 404)
    except Exception as exc:
        return _error(exc, 500)


@truckcad_bp.post("/builds/<job_id>/register-parts")
async def register_build_parts(job_id: str):
    """Register individual STEP parts exported by a completed drivetrain build into manifest['parts']."""
    project_id = _active_or_error()
    if not project_id:
        return _error("No active TruckCAD project", 404)
    try:
        manifest = manager._load_manifest(project_id)
        build = next((b for b in manifest.get("builds", []) if b.get("job_id") == job_id), None)
        if not build:
            return _error("Build not found", 404)
        step_dir = manager.project_file_path(f"generated/STEP/Drivetrain_{job_id}", project_id)
        bom_path = manager.project_file_path(build["bom"], project_id) if build.get("bom") else None
        if not step_dir.is_dir():
            return _error("Build STEP directory is missing", 404)

        bom_map = {}
        if bom_path and bom_path.is_file():
            bom_data = json.loads(bom_path.read_text(encoding="utf-8"))
            for item in bom_data.get("parts") or []:
                fname = Path(str(item.get("step_file") or "")).name
                if fname:
                    bom_map[fname] = item
                bom_map[f"{item.get('part_id')}_{item.get('part_name')}.step"] = item

        existing_sources = {
            p.get("source_build_key") for p in manifest.get("parts", []) if p.get("source_build_key")
        }
        registered = []
        skipped = 0

        for step_file in sorted(step_dir.glob("*.step")):
            if step_file.name == "Full_Drivetrain.step":
                continue
            key = f"{job_id}:{step_file.name}"
            if key in existing_sources:
                skipped += 1
                continue
            meta = bom_map.get(step_file.name) or {}
            sub_asm = str(meta.get("sub_assembly") or "Drivetrain")
            category = "Electrical" if "12v" in sub_asm.lower() or "harness" in sub_asm.lower() else "Drivetrain"
            with step_file.open("rb") as fh:
                rec = await asyncio.to_thread(
                    manager.add_source_stream,
                    step_file.name,
                    fh,
                    category,
                    sub_asm,
                    project_id,
                )

            def _attach_meta(record, _pd, _key=key, _meta=meta, _jid=job_id):
                record["source_build_key"] = _key
                record["source_build_job_id"] = _jid
                if _meta:
                    record["material"] = _meta.get("material_name") or _meta.get("material_code")
                    record["bom_metadata"] = {
                        "bom_part_id": _meta.get("part_id"),
                        "sub_assembly": _meta.get("sub_assembly"),
                        "material_code": _meta.get("material_code"),
                        "mass_kg": _meta.get("mass_kg"),
                        "volume_cm3": _meta.get("volume_cm3"),
                        "notes": _meta.get("notes"),
                    }

            rec = manager.update_part(rec["part_id"], _attach_meta, project_id)
            registered.append(rec)

        return jsonify({
            "status": "success",
            "job_id": job_id,
            "registered_count": len(registered),
            "skipped_count": skipped,
            "project": manager.get_project(project_id),
        })
    except TruckCADError as exc:
        return _error(exc, 404)
    except Exception as exc:
        current_app.logger.exception("Register build parts failed")
        return _error(exc, 500)


@truckcad_bp.get("/jobs/<job_id>")
async def get_truckcad_job(job_id: str):
    with _build_lock:
        job = _build_jobs.get(job_id)
        if not job:
            return _error("TruckCAD job not found", 404)
        return jsonify(_public_job(job))


def register_truckcad_routes(app) -> None:
    """Register TruckCAD routes once on the Quart app."""
    if "truckcad" not in app.blueprints:
        app.register_blueprint(truckcad_bp)
