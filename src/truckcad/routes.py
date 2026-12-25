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
from pathlib import Path
from typing import Any, Dict

from quart import Blueprint, current_app, jsonify, request, send_file

from .inspector import inspect_source
from .manager import CATEGORIES, TruckCADError, TruckCADManager, utc_now

truckcad_bp = Blueprint("truckcad", __name__, url_prefix="/api/truckcad")
manager = TruckCADManager()
_build_jobs: Dict[str, Dict[str, Any]] = {}
_build_lock = threading.Lock()


def _error(message: str, code: int = 400):
    return jsonify({"status": "error", "error": str(message)}), code


def _active_or_error():
    if not manager.active_project_id():
        return None
    return manager.active_project_id()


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
        "CadQuery worker interpreter is unavailable. Install CadQuery in "
        f"{project_root / '.venv'} or set GP3D_CADQUERY_PYTHON. "
        f"Checked: {expected}"
    )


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


@truckcad_bp.get("/catalog")
async def catalog():
    snapshot = manager.get_project()
    return jsonify({
        "status": "success",
        "format": "truckcad",
        "schema_version": 1,
        "categories": snapshot.get("categories") or manager.category_summary([]),
        "projects": manager.list_projects(),
        "active_project": snapshot,
        "source_extensions": sorted(manager_supported_extensions()),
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


@truckcad_bp.get("/parts/<part_id>/file")
async def get_part_file(part_id: str):
    try:
        project_id = manager.active_project_id()
        part = manager.get_part(part_id, project_id)
        variant = (request.args.get("variant") or "best").lower()
        selected = None
        if variant in {"best", "optimized"}:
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
        return await send_file(selected, as_attachment=True, attachment_filename=selected.name)
    except TruckCADError as exc:
        return _error(exc, 404)
    except Exception as exc:
        current_app.logger.exception("TruckCAD source download failed")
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


def _run_reference_drivetrain_build(job_id: str, project_id: str) -> None:
    """Run the fixed, bundled v9.1 drivetrain builder in an isolated work copy."""
    source_engine = Path(__file__).resolve().parent / "reference_drivetrain"
    work_root = manager.root / "jobs" / job_id
    work_engine = work_root / "engine"
    log_path = work_root / "build.log"
    try:
        work_root.mkdir(parents=True, exist_ok=True)
        shutil.copytree(source_engine, work_engine, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "build"))
        with _build_lock:
            _build_jobs[job_id].update({"stage": "BUILDING", "percent": 5, "detail": "Running bundled HM290 + NP205 CadQuery generator", "updated_at": utc_now()})
        cadquery_python = _cadquery_python()
        build_env = os.environ.copy()
        build_env["PYTHONUNBUFFERED"] = "1"
        proc = subprocess.run(
            [str(cadquery_python), "-m", "assemblies.build_full_drivetrain"],
            cwd=str(work_engine),
            capture_output=True,
            text=True,
            timeout=3600,
            check=False,
            env=build_env,
        )
        log = (proc.stdout or "") + "\n--- STDERR ---\n" + (proc.stderr or "")
        log_path.write_text(log[-2_000_000:], encoding="utf-8")
        build_root = work_engine / "build"
        main_step = build_root / "step" / "Full_Drivetrain.step"
        bom = build_root / "bom_manifest.json"
        if proc.returncode != 0 or not main_step.is_file() or not bom.is_file():
            raise RuntimeError(f"Drivetrain builder exited {proc.returncode}; see build log")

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
        def update_manifest(manifest):
            manifest.setdefault("builds", []).append(build_record)
            manifest["modified_at"] = utc_now()
        manifest_path = manager._project_dir(project_id) / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        update_manifest(manifest)
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        with _build_lock:
            _build_jobs[job_id].update({"stage": "COMPLETE", "percent": 100, "detail": f"Built {summary.get('part_count', 0)} drivetrain components", "return_code": 0, "build": build_record, "log_tail": log[-12000:], "updated_at": utc_now()})
    except subprocess.TimeoutExpired:
        with _build_lock:
            _build_jobs[job_id].update({"stage": "FAILED", "percent": 100, "error": "Drivetrain build exceeded the 60-minute limit", "updated_at": utc_now()})
    except Exception as exc:
        with _build_lock:
            _build_jobs[job_id].update({"stage": "FAILED", "percent": 100, "error": str(exc), "updated_at": utc_now()})


@truckcad_bp.post("/build/drivetrain")
async def start_drivetrain_build():
    project_id = _active_or_error()
    if not project_id:
        return _error("Create or open a TruckCAD project first", 409)
    job_id = "truckcad_" + uuid.uuid4().hex[:12]
    with _build_lock:
        _build_jobs[job_id] = {"job_id": job_id, "stage": "QUEUED", "percent": 0, "detail": "Build queued", "created_at": utc_now(), "updated_at": utc_now()}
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
        return await send_file(step_path, as_attachment=True, attachment_filename=step_path.name)
    except TruckCADError as exc:
        return _error(exc, 404)
    except Exception as exc:
        current_app.logger.exception("TruckCAD assembly download failed")
        return _error(exc, 500)


@truckcad_bp.get("/jobs/<job_id>")
async def get_truckcad_job(job_id: str):
    with _build_lock:
        job = _build_jobs.get(job_id)
    if not job:
        return _error("TruckCAD job not found", 404)
    return jsonify(job)


def register_truckcad_routes(app) -> None:
    """Register TruckCAD routes once on the Quart app."""
    if "truckcad" not in app.blueprints:
        app.register_blueprint(truckcad_bp)
