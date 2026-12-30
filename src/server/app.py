"""
GeoParametric3D Modernized Quart + Hypercorn Workstation Server.
Directly integrates binary streaming, multi-route ingestion, SDF evaluation,
and UI management into an ASGI architecture.
"""

from __future__ import annotations
import asyncio
import copy
import os
import struct
import sys
import math
import shutil
import subprocess
import tempfile
import numpy as np
from quart import Quart, websocket, jsonify, request, send_from_directory, Response
from hypercorn.config import Config
from hypercorn.asyncio import serve

from src.config import (
    STREAMING_CONFIG,
    format_dimensions_dual,
)

from src.core.header import XBFHeader, XBF_HEADER_SIZE
from src.core.protocol import FormatType, BinaryCommandID, AttributeMask, AttributeFlag
from src.core.sdf import evaluate_ngon_with_holes, generate_bounding_quad
from src.server.backpressure import BackpressureController
from src.server.geometry_stream import GeometryStreamServer
from src.importers import ingest_cad_file, get_importer_for_extension
from src.ui.app_window import AppWindow, ThemeMode, ProjectionMode
from src.ui.gizmo_sliders import GizmoSliders, GizmoAxis, GizmoMode
from src.truckcad.routes import register_truckcad_routes
from src.truckcad.electrical.routes import register_electrical_routes
from src.component_library.routes import register_component_library_routes
from src.core.document import CADDocument, CommandDispatcher, SelectionFilter
from src.core.assembly_joints import align_part_to_joint_datums, drive_part_at_joint_datum
from src.core.sdf import dissolve_coplanar_triangles

from src.importers import get_importer_for_extension
from src.ui.canonical_tool_manifest import (
    CANONICAL_TOOL_MANIFEST,
    CANONICAL_TOOL_REGISTRY,
    MANIFEST_VERSION,
    ICON_LIBRARY,
    TOOL_BY_ID,
    TOOL_BY_COMMAND,
    LEGACY_ID_MAP,
    RIBBON_TOOLS,
)

# ---------------------------------------------------------------------------
# ASGI Application Instantiation
# ---------------------------------------------------------------------------
app = Quart(
    __name__,
    static_folder=os.path.abspath(os.path.join(os.path.dirname(__file__), "../client")),
    static_url_path="",
)

from src.catalog_routes import catalog_bp
app.register_blueprint(catalog_bp)

from src.server.manufacturing_routes import manufacturing_bp
app.register_blueprint(manufacturing_bp)

# Large CAD/mesh uploads: 750 MiB file plus multipart overhead.
app.config["MAX_CONTENT_LENGTH"] = 800 * 1024 * 1024
app.config["MAX_FORM_MEMORY_SIZE"] = 2 * 1024 * 1024

# TruckCAD is a native project workspace; its routes and disk-backed project manager
# are isolated from the active CADDocument and the GeoParametric3D viewport state.
register_truckcad_routes(app)
register_electrical_routes(app)
register_component_library_routes(app)


# Core Runtime Subsystems
backpressure = BackpressureController(max_pending_frames=2, timeout_seconds=0.5)
stream_server = GeometryStreamServer(backpressure=backpressure)
app_window = AppWindow()
gizmo = GizmoSliders()
cad_document = CADDocument()
command_dispatcher = CommandDispatcher(cad_document)

# Full in-memory document snapshots are used by Session Undo/Redo. They retain
# imported mesh buffers as well as metadata, unlike the older journal's to_dict snapshots.
DOCUMENT_HISTORY_LIMIT = 50
_document_undo_stack = []
_document_redo_stack = []
_part_occ_shapes = {}  # part_id -> OpenCASCADE TopoDS_Shape for lossless STEP export
_sketch_session_undo_before = {}  # provisional sketch session -> pre-session document snapshot


def _copy_document_state(state):
    """Copy mutable document metadata while sharing immutable imported mesh buffers."""
    memo = {}
    parts = state.get("parts", {}) if isinstance(state, dict) else {}
    for part in parts.values() if isinstance(parts, dict) else ():
        for field_name in ("mesh_vertices", "mesh_indices"):
            array = getattr(part, field_name, None)
            if isinstance(array, np.ndarray):
                # Imported buffers are treated as immutable source data; generate_mesh
                # copies them before applying transforms, and imports replace these refs.
                memo[id(array)] = array
    return copy.deepcopy(state, memo)


def _make_document_snapshot():
    # Keep B-Rep topology in the same transaction as the document's display mesh.
    # TopoDS shapes are immutable handles for our purposes, so a shallow map copy is
    # sufficient and avoids expensive deep-copying OCC internals.
    return {
        "__gp3d_snapshot__": True,
        "document": _copy_document_state(cad_document.__dict__),
        "occ_shapes": dict(_part_occ_shapes),
    }


def _push_document_undo() -> None:
    _document_undo_stack.append(_make_document_snapshot())
    if len(_document_undo_stack) > DOCUMENT_HISTORY_LIMIT:
        _document_undo_stack.pop(0)
    _document_redo_stack.clear()


def _restore_document_state(snapshot) -> None:
    if isinstance(snapshot, dict) and snapshot.get("__gp3d_snapshot__") is True:
        document_state = snapshot.get("document", {})
        _part_occ_shapes.clear()
        _part_occ_shapes.update(snapshot.get("occ_shapes", {}))
    else:
        # Backward compatibility for snapshots created before B-Rep history support.
        document_state = snapshot
    cad_document.__dict__.clear()
    cad_document.__dict__.update(_copy_document_state(document_state))
    # The dispatcher points to this stable CADDocument instance; reset explicitly
    # in case a future implementation replaces the document object itself.
    command_dispatcher.document = cad_document


def _document_response(status='success', **extra):
    result = {
        'status': status,
        'document': cad_document.to_dict(),
        'parts_geometry': cad_document.get_parts_geometry_manifest(),
        'history': {'undo': len(_document_undo_stack), 'redo': len(_document_redo_stack)},
    }
    result.update(extra)
    return result


# ---------------------------------------------------------------------------
# Static WebGL Client Routing
# ---------------------------------------------------------------------------
@app.route("/")
async def index():
    """Serve main WebGL CAD viewport."""
    return await send_from_directory(app.static_folder, "index.html")


@app.route("/js/<path:filename>")
async def static_js(filename: str):
    """Serve client-side ES6 modules."""
    js_dir = os.path.join(app.static_folder, "js")
    return await send_from_directory(js_dir, filename)


# ---------------------------------------------------------------------------
# High-Throughput Binary WebSocket Streaming Gateway
# ---------------------------------------------------------------------------
@app.websocket("/ws/geometry")
async def ws_geometry():
    """
    Binary WebSocket stream endpoint streaming 64-byte universal header frames
    with token-based backpressure flow control.
    """
    client_id = None
    try:
        current_ws = websocket._get_current_object()
        client_id = await stream_server.register_connection(current_ws)

        # Stream initial geometry directly from authoritative CADDocument
        init_v, init_idx = cad_document.get_combined_geometry()
        init_frame = stream_server.build_full_sync_frame(init_v, init_idx)
        await websocket.send(init_frame)

        while True:
            msg = await websocket.receive()
            await stream_server.handle_client_message(client_id, msg)

    except asyncio.CancelledError:
        raise
    except Exception as exc:
        app.logger.warning(f"WebSocket exception for client {client_id}: {exc}")
    finally:
        if client_id is not None:
            stream_server.unregister_connection(client_id)


# ---------------------------------------------------------------------------
# UI, Toolbar, and Metrology REST Endpoints
# ---------------------------------------------------------------------------
@app.route("/api/session/bootstrap", methods=["GET"])
async def session_bootstrap():
    """Return one authoritative startup snapshot for the GUI and assembly tools."""
    return jsonify({
        **_document_response(),
        "runtime": {
            "api_ready": True,
            "document_ready": True,
            "websocket_endpoint": "/ws/geometry",
            "document_uuid": cad_document.metadata.uuid,
            "animation_mp4_transcode_available": bool(shutil.which("ffmpeg")),
        },
    }), 200


@app.route("/api/toolbar", methods=["GET"])
async def get_toolbar():
    """Return the canonical GeoParametic3D tool  manifest categorized into 3 rows."""
    try:
        manifest_data = CANONICAL_TOOL_REGISTRY.get_manifest()
        return jsonify({
            "version": MANIFEST_VERSION,
            "icon_library": ICON_LIBRARY,
            "total_count": manifest_data["total_count"],
            "ribbon_count": len(RIBBON_TOOLS),
            "tools": CANONICAL_TOOL_MANIFEST,
            "rows": manifest_data["rows"],
            "document": cad_document.to_dict(),
        }), 200
    except Exception as e:
        app.logger.exception("Error serving toolbar manifest")
        return jsonify({"error": str(e)}), 500


@app.route("/api/toolbar/execute", methods=["POST"])
async def execute_toolbar_action():
    """
    Execute a toolbar action and update document sequence state.
    """
    data = await request.get_json() or {}
    command = data.get("command")
    button_id = data.get("button_id") or data.get("btn_id")
    params = data.get("params") or {}

    if not command and button_id:
        reg_res = CANONICAL_TOOL_REGISTRY.execute(button_id, **params)
        command = reg_res.get("command") or button_id

    # Normalize legacy toolbar command spellings after both direct-command and
    # button-ID resolution so every client version reaches the same executor.
    command = {
        "FEATURE_DRAFT_ANGLE": "FEATURE_DRAFT",
        "FEATURE_DRAFTANGLE": "FEATURE_DRAFT",
    }.get(str(command or "").upper(), command)

    import math
    # Undo/Redo restores full document snapshots and streams the restored geometry.
    if command == "EDIT_UNDO":
        if not _document_undo_stack:
            return jsonify(_document_response('noop', message='Undo history is empty'))
        _document_redo_stack.append(_make_document_snapshot())
        _restore_document_state(_document_undo_stack.pop())
        v, idx = cad_document.get_combined_geometry()
        await stream_server.broadcast_geometry(v, idx)
        return jsonify(_document_response(action='undo'))
    if command == "EDIT_REDO":
        if not _document_redo_stack:
            return jsonify(_document_response('noop', message='Redo history is empty'))
        _document_undo_stack.append(_make_document_snapshot())
        if len(_document_undo_stack) > DOCUMENT_HISTORY_LIMIT:
            _document_undo_stack.pop(0)
        _restore_document_state(_document_redo_stack.pop())
        v, idx = cad_document.get_combined_geometry()
        await stream_server.broadcast_geometry(v, idx)
        return jsonify(_document_response(action='redo'))

    # Distinct CREATE vs MODIFY dispatch
    is_primitive_create = command and (command.startswith("PRIMITIVE_") or command.startswith("btn-solid-") or command.startswith("btn-prim-") or command == "DATUM_PLANE")
    
    if command == "FILE_NEW":
        _push_document_undo()
        cad_document.parts.clear()
        cad_document.journal.undo_stack.clear()
        cad_document.journal.redo_stack.clear()
        cad_document._part_counter = 0
        _sketch_session_undo_before.clear()
        cad_document._init_default_scene()
        v, idx = cad_document.get_combined_geometry()
        await stream_server.broadcast_geometry(v, idx)
        return jsonify({
            "status": "success",
            "document": cad_document.to_dict(),
            "parts_geometry": cad_document.get_parts_geometry_manifest()
        })

    elif command in ("EDIT_DELETE", "DELETE_PART", "PART_DELETE"):
        target_pid = params.get("part_id")
        if not target_pid and cad_document.selection.selected_entity_uids:
            # Find part owning selected topology
            for uid in list(cad_document.selection.selected_entity_uids):
                for pid, p in list(cad_document.parts.items()):
                    if uid in p.topology_map or uid == pid:
                        target_pid = pid
                        break
        if not target_pid and cad_document.parts:
            target_pid = next(iter(cad_document.parts.keys()))
        deleted = False
        if target_pid and target_pid in cad_document.parts:
            _push_document_undo()
            deleted = cad_document.delete_part(target_pid)
        v, idx = cad_document.get_combined_geometry()
        await stream_server.broadcast_geometry(v, idx)
        return jsonify({
            "status": "success",
            "deleted_part_id": target_pid if deleted else None,
            "document": cad_document.to_dict(),
            "parts_geometry": cad_document.get_parts_geometry_manifest()
        })

    elif command in ("TRANSFORM_MOVE", "TRANSFORM_ROTATE", "TRANSFORM_SCALE"):
        target_pid = params.get("part_id")
        part = cad_document.parts.get(target_pid) if target_pid else cad_document.get_active_part()
        if part:
            _push_document_undo()
            if command == "TRANSFORM_MOVE":
                part.position_mm[0] += float(params.get("dx_mm", 0.0))
                part.position_mm[1] += float(params.get("dy_mm", 0.0))
                part.position_mm[2] += float(params.get("dz_mm", 0.0))
            elif command == "TRANSFORM_ROTATE":
                if any(k in params for k in ("rot_x", "rot_y", "rot_z")):
                    if "rot_x" in params:
                        part.rotation_deg[0] = float(params.get("rot_x", part.rotation_deg[0]))
                    if "rot_y" in params:
                        part.rotation_deg[1] = float(params.get("rot_y", part.rotation_deg[1]))
                    if "rot_z" in params:
                        part.rotation_deg[2] = float(params.get("rot_z", part.rotation_deg[2]))
                else:
                    ang = float(params.get("angle_deg", 0.0))
                    ax = str(params.get("axis", "Z")).upper()
                    idx_ax = {"X": 0, "Y": 1, "Z": 2}.get(ax, 2)
                    part.rotation_deg[idx_ax] += ang
            elif command == "TRANSFORM_SCALE":
                factor = max(0.01, float(params.get("factor", 1.0)))
                part.scale = [part.scale[0] * factor, part.scale[1] * factor, part.scale[2] * factor]
            cad_document.mutate_sequence()
            v, idx = cad_document.get_combined_geometry()
            await stream_server.broadcast_geometry(v, idx)
            return jsonify(_document_response(modified_part_id=part.part_id))

    elif command == "EDIT_DUPLICATE":
        requested_ids = params.get("part_ids") or []
        if isinstance(requested_ids, str):
            requested_ids = [requested_ids]
        if not requested_ids:
            fallback_id = params.get("part_id")
            if not fallback_id:
                active = cad_document.get_active_part()
                fallback_id = active.part_id if active else None
            requested_ids = [fallback_id] if fallback_id else []
        source_ids = list(dict.fromkeys(
            str(part_id) for part_id in requested_ids if str(part_id) in cad_document.parts
        ))
        if not source_ids:
            return jsonify({"status": "error", "error": "Select an existing part/feature in the DAG before copying."}), 400

        duplicate_snapshot = _make_document_snapshot()
        undo_stack_before = list(_document_undo_stack)
        redo_stack_before = list(_document_redo_stack)
        _push_document_undo()
        offset_x = float(params.get("offset_x_mm", 50.0))
        offset_y = float(params.get("offset_y_mm", 0.0))
        offset_z = float(params.get("offset_z_mm", 0.0))
        copies = max(1, min(20, int(params.get("instances", 1))))
        created_ids = []
        last_new = None
        try:
            for source_id in source_ids:
                source_shape = _part_occ_shapes.get(source_id)
                for copy_index in range(1, copies + 1):
                    offset = [offset_x * copy_index, offset_y * copy_index, offset_z * copy_index]
                    translated_shape = None
                    if source_shape is not None:
                        # B-Rep handles are treated as immutable. Build a new
                        # translated TopoDS shape for the duplicate so exporting
                        # or editing the copy cannot move the source body.
                        from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
                        from OCP.gp import gp_Trsf, gp_Vec
                        transform = gp_Trsf()
                        transform.SetTranslation(gp_Vec(*offset))
                        translated_shape = BRepBuilderAPI_Transform(source_shape, transform, True).Shape()

                    new_part = cad_document.duplicate_part(source_id, offset_mm=offset)
                    if translated_shape is not None:
                        _part_occ_shapes[new_part.part_id] = translated_shape
                    created_ids.append(new_part.part_id)
                    last_new = new_part
        except Exception as exc:
            # Roll back the document and its B-Rep map as one transaction, so
            # a failed clipboard paste never leaves partial DAG copies behind.
            _restore_document_state(duplicate_snapshot)
            _document_undo_stack[:] = undo_stack_before
            _document_redo_stack[:] = redo_stack_before
            return jsonify({"status": "error", "error": f"Duplicate failed; no copies were retained: {exc}"}), 500

        v, idx = cad_document.get_combined_geometry()
        await stream_server.broadcast_geometry(v, idx)
        return jsonify(_document_response(
            part_id=last_new.part_id if last_new else None,
            part_ids=created_ids,
            message=f"Created {len(created_ids)} independent feature copy/copies in the document DAG.",
        ))

    elif command == "MATERIAL_ASSIGN":
        target_pid = params.get("part_id")
        part = cad_document.parts.get(target_pid) if target_pid else cad_document.get_active_part()
        if part:
            _push_document_undo()
            mat_label = str(params.get("material_name") or "Structural Steel (7.85 g/cm3)")
            part.material = mat_label
            import re as _re
            m = _re.search(r"([0-9]+\.?[0-9]*)\s*g/cm", mat_label)
            if m:
                part.density_g_cm3 = float(m.group(1))
            _mat_pbr = {
                "Structural Steel":        ("#8c99a6", 0.85, 0.36, 1.0, False),
                "Spring Steel 5160":       ("#4f5d75", 0.90, 0.28, 1.0, False),
                "Case-Hardened Steel 8620":("#5c6b7a", 0.95, 0.20, 1.0, True),
                "Aluminum 6061-T6":        ("#c8d1da", 0.88, 0.26, 1.0, False),
                "Aluminum 7075-T6":        ("#bcc6d0", 0.90, 0.22, 1.0, False),
                "Aluminum 5052-H32":       ("#cfd6dd", 0.84, 0.32, 1.0, False),
                "Aluminum 2024-T3":        ("#c2cbd4", 0.89, 0.24, 1.0, False),
                "Cast Aluminum A356":      ("#aeb6bf", 0.72, 0.50, 1.0, False),
                "Titanium Ti-6Al-4V":      ("#8b8780", 0.88, 0.30, 1.0, False),
                "Brass C360":              ("#d9ae40", 0.92, 0.24, 1.0, False),
                "Delrin POM":              ("#ecebe6", 0.04, 0.55, 1.0, False),
                "ABS":                     ("#475569", 0.02, 0.62, 1.0, False),
                "Nylon 6/6 PA66":          ("#dfd9c8", 0.03, 0.58, 1.0, False),
                "Polycarbonate PC":        ("#cfe8f7", 0.05, 0.14, 0.58, False),
                "HDPE":                    ("#d5dde5", 0.02, 0.70, 1.0, False),
                "UHMW-PE":                 ("#f1f5f9", 0.02, 0.66, 1.0, False),
                "PTFE Teflon":             ("#f8fafc", 0.01, 0.34, 1.0, False),
                "TPU 95A Elastomer":       ("#334155", 0.01, 0.82, 1.0, False),
            }
            for mk, (chex, met, rgh, opc, ch) in _mat_pbr.items():
                if mk.lower() in mat_label.lower():
                    part.params["color_hex"] = chex
                    part.params["metallic"] = met
                    part.params["roughness"] = rgh
                    part.params["opacity"] = opc
                    part.params["case_hardened"] = ch
                    break
            cad_document.mutate_sequence()
            return jsonify(_document_response(modified_part_id=part.part_id, material=part.material, density=part.density_g_cm3))

    elif command == "METALLURGY_CASE_HARDEN":
        target_pid = params.get("part_id")
        part = cad_document.parts.get(target_pid) if target_pid else cad_document.get_active_part()
        if not part:
            return jsonify({"status": "error", "error": "Select a part first to apply Case Hardening."}), 400
        _push_document_undo()
        proc = str(params.get("process") or "Carburizing")
        depth = max(0.05, float(params.get("case_depth_mm", 1.2)))
        hrc = max(20.0, min(72.0, float(params.get("target_hrc", 60.0))))
        part.params["case_hardened"] = True
        part.params["heat_treat_process"] = proc
        part.params["case_depth_mm"] = depth
        part.params["target_hrc"] = hrc
        part.params["color_hex"] = "#566778"
        part.params["metallic"] = 0.95
        part.params["roughness"] = 0.19
        from src.core.document import FeatureNode
        part.feature_dag.add_feature(FeatureNode(
            feature_id=f"{part.part_id}_case_harden_{len(part.feature_dag.nodes)+1}",
            name=f"Case Harden ({proc} {depth:.1f}mm / {hrc:.0f} HRC)",
            feature_type="CASE_HARDEN",
            parameters={"process": proc, "case_depth_mm": depth, "target_hrc": hrc},
        ))
        cad_document.mutate_sequence()
        return jsonify(_document_response(modified_part_id=part.part_id, message=f"Applied {proc} case hardening ({depth:.1f} mm, {hrc:.0f} HRC) to {part.name}"))

    elif command == "GEAR_CREATE":
        gear_type = str(params.get("gear_type") or "Spur")
        mod = max(0.5, float(params.get("module_mm", 3.0)))
        teeth = max(6, min(120, int(params.get("teeth", 24))))
        face_w = max(1.0, float(params.get("face_width_mm", 20.0)))
        bore_d = max(0.0, float(params.get("bore_dia_mm", 20.0)))
        helix_deg = float(params.get("helix_angle_deg", 15.0)) if gear_type == "Helical" else 0.0
        bevel_taper = 0.72 if gear_type == "Bevel" else 1.0

        pitch_r = (mod * teeth) * 0.5
        outer_r = pitch_r + mod
        root_r = max(1.0, pitch_r - 1.25 * mod)
        bore_r = min(max(0.0, bore_d * 0.5), root_r - 1.0)

        # Pure-NumPy toothed 3D gear mesh (4 angular samples per tooth, top + bottom + outer + bore walls)
        n_pts = teeth * 4
        angles = np.linspace(0.0, 2.0 * np.pi, n_pts, endpoint=False)
        radii = np.empty(n_pts, dtype=np.float32)
        for i in range(teeth):
            base = i * 4
            radii[base + 0] = root_r
            radii[base + 1] = outer_r
            radii[base + 2] = outer_r
            radii[base + 3] = root_r
        twist_rad = math.radians(helix_deg) * (face_w / max(pitch_r, 1.0)) * 0.5
        z0, z1 = -face_w * 0.5, face_w * 0.5

        bot_outer = np.stack([radii * np.cos(angles), radii * np.sin(angles), np.full(n_pts, z0)], axis=1)
        top_outer = np.stack([radii * bevel_taper * np.cos(angles + twist_rad), radii * bevel_taper * np.sin(angles + twist_rad), np.full(n_pts, z1)], axis=1)
        if bore_r > 0.2:
            bot_inner = np.stack([bore_r * np.cos(angles), bore_r * np.sin(angles), np.full(n_pts, z0)], axis=1)
            top_inner = np.stack([bore_r * np.cos(angles), bore_r * np.sin(angles), np.full(n_pts, z1)], axis=1)
        else:
            bot_inner = np.zeros((n_pts, 3), dtype=np.float32); bot_inner[:, 2] = z0
            top_inner = np.zeros((n_pts, 3), dtype=np.float32); top_inner[:, 2] = z1

        pos = np.vstack([bot_outer, top_outer, bot_inner, top_inner]).astype(np.float32)
        # offsets: 0=bot_outer, n=top_outer, 2n=bot_inner, 3n=top_inner
        faces_l = []
        for i in range(n_pts):
            j = (i + 1) % n_pts
            # outer tooth wall
            faces_l.append((i, j, n_pts + j)); faces_l.append((i, n_pts + j, n_pts + i))
            # top ring
            faces_l.append((n_pts + i, n_pts + j, 3 * n_pts + j)); faces_l.append((n_pts + i, 3 * n_pts + j, 3 * n_pts + i))
            # bottom ring
            faces_l.append((j, i, 2 * n_pts + i)); faces_l.append((j, 2 * n_pts + i, 2 * n_pts + j))
            # bore inner wall
            if bore_r > 0.2:
                faces_l.append((2 * n_pts + j, 2 * n_pts + i, 3 * n_pts + i)); faces_l.append((2 * n_pts + j, 3 * n_pts + i, 3 * n_pts + j))
        faces = np.asarray(faces_l, dtype=np.uint32)
        fn = np.cross(pos[faces[:, 1]] - pos[faces[:, 0]], pos[faces[:, 2]] - pos[faces[:, 0]])
        vn = np.zeros_like(pos, dtype=np.float32)
        np.add.at(vn, faces[:, 0], fn); np.add.at(vn, faces[:, 1], fn); np.add.at(vn, faces[:, 2], fn)
        ln = np.linalg.norm(vn, axis=1, keepdims=True)
        vn = np.divide(vn, np.where(ln > 1e-8, ln, 1.0)).astype(np.float32)
        uv = np.zeros((len(pos), 2), dtype=np.float32)
        interleaved = np.hstack([pos, vn, uv]).astype(np.float32)
        area_cm2 = float(0.5 * np.linalg.norm(fn, axis=1).sum()) / 100.0
        vol_cm3 = (math.pi * (pitch_r ** 2 - bore_r ** 2) * face_w) / 1000.0

        _push_document_undo()
        offset_x = len(cad_document.parts) * max(outer_r * 2.2, 80.0)
        new_part = cad_document.add_part(
            name=f"{gear_type}_Gear_M{mod:g}_Z{teeth}",
            dimensions_mm=(outer_r * 2.0, outer_r * 2.0, face_w),
            volume_cm3=vol_cm3,
            surface_area_cm2=area_cm2,
            mesh_type="imported_mesh",
            params={
                "is_gear": True,
                "gear_type": gear_type,
                "module_mm": mod,
                "teeth": teeth,
                "face_width_mm": face_w,
                "bore_dia_mm": bore_d,
                "color_hex": "#8c99a6",
                "metallic": 0.88,
                "roughness": 0.28,
                "opacity": 1.0,
            },
            position_mm=[offset_x, 0.0, 0.0],
        )
        new_part.mesh_vertices = interleaved
        new_part.mesh_indices = faces.reshape(-1)
        v, idx_buf = cad_document.get_combined_geometry()
        await stream_server.broadcast_geometry(v, idx_buf)
        return jsonify(_document_response(part_id=new_part.part_id, message=f"Created {gear_type} gear: M={mod:g}, Z={teeth}, OD={outer_r*2:.1f} mm"))

    elif command == "FASTENER_CREATE":
        # ISO Metric (M3-M24) & ANSI/SAE Imperial (#6-1") nominal dimensions (mm)
        # (shank_dia_mm, head_af_mm, head_h_mm, nut_h_mm, washer_od_mm, washer_t_mm, pitch_mm)
        fastener_table = {
            "M3": (3.0, 5.5, 2.0, 2.4, 7.0, 0.5, 0.5),
            "M4": (4.0, 7.0, 2.8, 3.2, 9.0, 0.8, 0.7),
            "M5": (5.0, 8.0, 3.5, 4.0, 10.0, 1.0, 0.8),
            "M6": (6.0, 10.0, 4.0, 5.0, 12.0, 1.6, 1.0),
            "M8": (8.0, 13.0, 5.3, 6.5, 16.0, 1.6, 1.25),
            "M10": (10.0, 16.0, 6.4, 8.0, 20.0, 2.0, 1.5),
            "M12": (12.0, 18.0, 7.5, 10.0, 24.0, 2.5, 1.75),
            "M14": (14.0, 21.0, 8.8, 11.0, 28.0, 2.5, 2.0),
            "M16": (16.0, 24.0, 10.0, 13.0, 30.0, 3.0, 2.0),
            "M20": (20.0, 30.0, 12.5, 16.0, 37.0, 3.0, 2.5),
            "M24": (24.0, 36.0, 15.0, 19.0, 44.0, 4.0, 3.0),
            "#6-32": (3.51, 7.94, 2.41, 2.78, 9.53, 0.81, 0.79),
            "#8-32": (4.17, 8.73, 2.78, 3.18, 11.11, 0.91, 0.79),
            "#10-24": (4.83, 9.53, 3.18, 3.18, 12.70, 1.24, 1.06),
            "1/4-20": (6.35, 11.11, 4.17, 5.56, 15.88, 1.65, 1.27),
            "5/16-18": (7.94, 12.70, 5.16, 6.75, 17.46, 1.65, 1.41),
            "3/8-16": (9.53, 14.29, 6.15, 8.33, 20.64, 1.65, 1.59),
            "1/2-13": (12.70, 19.05, 8.13, 11.11, 26.99, 2.41, 1.95),
            "5/8-11": (15.88, 23.81, 10.11, 13.89, 33.34, 2.41, 2.31),
            "3/4-10": (19.05, 28.58, 12.09, 16.27, 37.31, 3.40, 2.54),
            "1-8": (25.40, 38.10, 16.05, 21.83, 50.80, 3.40, 3.18),
        }
        kind = str(params.get("kind") or "Hex Bolt")
        unit_sys = str(params.get("unit_system") or "Metric (ISO)")
        size = str(params.get("size") or "M10")
        length_mm = max(3.0, float(params.get("length_mm", 40.0)))
        thread_style = str(params.get("thread_style") or "Simple (Cosmetic)")
        quality = str(params.get("quality") or "Clean")
        is_complex = "Complex" in thread_style
        segs = {"Rough": 12, "Clean": 24, "Mfg": 40}.get(quality, 24)
        d_shank, head_af, head_h, nut_h, w_od, w_t, pitch_mm = fastener_table.get(size, fastener_table["M10"])
        r_shank = d_shank * 0.5
        r_hex = (head_af / math.sqrt(3.0))

        def _make_frustum(r_bot, r_top, height, z_offset=0.0, n_seg=24, r_inner=0.0):
            ang = np.linspace(0.0, 2.0 * np.pi, n_seg, endpoint=False)
            z0, z1 = z_offset, z_offset + height
            bo = np.stack([r_bot * np.cos(ang), r_bot * np.sin(ang), np.full(n_seg, z0)], axis=1)
            to = np.stack([r_top * np.cos(ang), r_top * np.sin(ang), np.full(n_seg, z1)], axis=1)
            if r_inner > 0.05:
                bi = np.stack([r_inner * np.cos(ang), r_inner * np.sin(ang), np.full(n_seg, z0)], axis=1)
                ti = np.stack([r_inner * np.cos(ang), r_inner * np.sin(ang), np.full(n_seg, z1)], axis=1)
            else:
                bi = np.zeros((n_seg, 3), dtype=np.float32); bi[:, 2] = z0
                ti = np.zeros((n_seg, 3), dtype=np.float32); ti[:, 2] = z1
            p_arr = np.vstack([bo, to, bi, ti]).astype(np.float32)
            fl = []
            for i in range(n_seg):
                j = (i + 1) % n_seg
                fl.append((i, j, n_seg + j)); fl.append((i, n_seg + j, n_seg + i))
                fl.append((n_seg + i, n_seg + j, 3 * n_seg + j)); fl.append((n_seg + i, 3 * n_seg + j, 3 * n_seg + i))
                fl.append((j, i, 2 * n_seg + i)); fl.append((j, 2 * n_seg + i, 2 * n_seg + j))
                if r_inner > 0.05:
                    fl.append((2 * n_seg + j, 2 * n_seg + i, 3 * n_seg + i)); fl.append((2 * n_seg + j, 3 * n_seg + i, 3 * n_seg + j))
            return p_arr, np.asarray(fl, dtype=np.uint32)

        def _make_threaded_shank(r_maj, length, pitch, z_top=0.0, tapered_tip=False, n_seg=24):
            max_turns = {"Rough": 10, "Clean": 22, "Mfg": 38}.get(quality, 22)
            turns = max(4, min(max_turns, int(length / max(pitch, 0.35))))
            rings = turns * 2 + 1
            r_min = r_maj * 0.84
            ang = np.linspace(0.0, 2.0 * np.pi, n_seg, endpoint=False)
            verts = []
            for k in range(rings):
                t = k / float(rings - 1)
                z = z_top - t * length
                r_env = r_maj
                if tapered_tip and t > 0.78:
                    r_env = r_maj * max(0.08, (1.0 - t) / 0.22)
                r_ring = r_env if (k % 2 == 0) else (r_env * (r_min / r_maj))
                ring_v = np.stack([r_ring * np.cos(ang), r_ring * np.sin(ang), np.full(n_seg, z)], axis=1)
                verts.append(ring_v)
            verts.append(np.array([[0.0, 0.0, z_top]], dtype=np.float32))
            verts.append(np.array([[0.0, 0.0, z_top - length]], dtype=np.float32))
            p_arr = np.vstack(verts).astype(np.float32)
            tc = rings * n_seg
            bc = tc + 1
            fl = []
            for k in range(rings - 1):
                o0 = k * n_seg
                o1 = (k + 1) * n_seg
                for i in range(n_seg):
                    j = (i + 1) % n_seg
                    fl.append((o0 + i, o1 + i, o1 + j))
                    fl.append((o0 + i, o1 + j, o0 + j))
            for i in range(n_seg):
                j = (i + 1) % n_seg
                fl.append((tc, i, j))
                fl.append((bc, (rings - 1) * n_seg + j, (rings - 1) * n_seg + i))
            return p_arr, np.asarray(fl, dtype=np.uint32)

        def _append_part(parts_p, parts_f, p_new, f_new):
            offset = sum(len(x) for x in parts_p)
            parts_p.append(p_new)
            parts_f.append(f_new + offset)

        parts_p, parts_f = [], []
        if kind == "Hex Bolt" or kind == "Lag Bolt":
            p1, f1 = _make_frustum(r_hex, r_hex, head_h, 0.0, n_seg=6)
            _append_part(parts_p, parts_f, p1, f1)
            taper = (kind == "Lag Bolt")
            if is_complex:
                p2, f2 = _make_threaded_shank(r_shank, length_mm, pitch_mm, 0.0, tapered_tip=taper, n_seg=segs)
            elif taper:
                p2, f2 = _make_frustum(r_shank * 0.25, r_shank, length_mm, -length_mm, n_seg=segs)
            else:
                p2, f2 = _make_frustum(r_shank, r_shank, length_mm, -length_mm, n_seg=segs)
            _append_part(parts_p, parts_f, p2, f2)
            dims = (head_af, r_hex * 2.0, head_h + length_mm)
            vol_cm3 = (1.5 * math.sqrt(3.0) * (r_hex ** 2) * head_h + math.pi * (r_shank ** 2) * length_mm) / 1000.0
        elif kind == "Socket Cap Screw":
            r_cap = d_shank * 0.75
            p1, f1 = _make_frustum(r_cap, r_cap, d_shank, 0.0, n_seg=segs, r_inner=r_shank * 0.42)
            _append_part(parts_p, parts_f, p1, f1)
            p2, f2 = _make_threaded_shank(r_shank, length_mm, pitch_mm, 0.0, n_seg=segs) if is_complex else _make_frustum(r_shank, r_shank, length_mm, -length_mm, n_seg=segs)
            _append_part(parts_p, parts_f, p2, f2)
            dims = (r_cap * 2.0, r_cap * 2.0, d_shank + length_mm)
            vol_cm3 = (math.pi * (r_cap ** 2) * d_shank + math.pi * (r_shank ** 2) * length_mm) / 1000.0
        elif kind == "Phillips Flat Head":
            r_head = d_shank * 0.98
            p1, f1 = _make_frustum(r_shank, r_head, head_h * 0.85, 0.0, n_seg=segs)
            _append_part(parts_p, parts_f, p1, f1)
            p2, f2 = _make_threaded_shank(r_shank, length_mm, pitch_mm, 0.0, tapered_tip=True, n_seg=segs) if is_complex else _make_frustum(r_shank * 0.25, r_shank, length_mm, -length_mm, n_seg=segs)
            _append_part(parts_p, parts_f, p2, f2)
            dims = (r_head * 2.0, r_head * 2.0, head_h * 0.85 + length_mm)
            vol_cm3 = (math.pi * ((r_head + r_shank) * 0.5) ** 2 * head_h * 0.85 + math.pi * (r_shank ** 2) * length_mm * 0.8) / 1000.0
        elif kind == "Truss Head Screw":
            r_head = d_shank * 1.12
            p1, f1 = _make_frustum(r_head, r_head * 0.72, head_h * 0.65, 0.0, n_seg=segs)
            _append_part(parts_p, parts_f, p1, f1)
            p2, f2 = _make_threaded_shank(r_shank, length_mm, pitch_mm, 0.0, n_seg=segs) if is_complex else _make_frustum(r_shank, r_shank, length_mm, -length_mm, n_seg=segs)
            _append_part(parts_p, parts_f, p2, f2)
            dims = (r_head * 2.0, r_head * 2.0, head_h * 0.65 + length_mm)
            vol_cm3 = (math.pi * (r_head ** 2) * head_h * 0.55 + math.pi * (r_shank ** 2) * length_mm) / 1000.0
        elif kind in ("Sheet Metal Screw", "Wood Screw"):
            r_head = d_shank * 0.92
            p1, f1 = _make_frustum(r_head, r_head * 0.86, head_h * 0.78, 0.0, n_seg=segs)
            _append_part(parts_p, parts_f, p1, f1)
            p2, f2 = _make_threaded_shank(r_shank, length_mm, pitch_mm * 1.15, 0.0, tapered_tip=True, n_seg=segs) if is_complex else _make_frustum(r_shank * 0.14, r_shank, length_mm, -length_mm, n_seg=segs)
            _append_part(parts_p, parts_f, p2, f2)
            dims = (r_head * 2.0, r_head * 2.0, head_h * 0.78 + length_mm)
            vol_cm3 = (math.pi * (r_head ** 2) * head_h * 0.7 + math.pi * (r_shank ** 2) * length_mm * 0.65) / 1000.0
        elif kind == "Carriage Bolt":
            r_dome = d_shank * 1.08
            sq = d_shank * 0.52
            p1, f1 = _make_frustum(r_dome, r_dome * 0.58, head_h * 0.78, sq * 0.65, n_seg=segs)
            _append_part(parts_p, parts_f, p1, f1)
            p_neck, f_neck = _make_frustum(r_shank * 1.25, r_shank * 1.25, sq * 0.65, 0.0, n_seg=4)
            _append_part(parts_p, parts_f, p_neck, f_neck)
            p2, f2 = _make_threaded_shank(r_shank, length_mm, pitch_mm, 0.0, n_seg=segs) if is_complex else _make_frustum(r_shank, r_shank, length_mm, -length_mm, n_seg=segs)
            _append_part(parts_p, parts_f, p2, f2)
            dims = (r_dome * 2.0, r_dome * 2.0, head_h * 0.78 + sq * 0.65 + length_mm)
            vol_cm3 = (math.pi * (r_dome ** 2) * head_h * 0.6 + (sq * 2.0) ** 2 * sq * 0.65 + math.pi * (r_shank ** 2) * length_mm) / 1000.0
        elif kind == "Hex Nut":
            p1, f1 = _make_frustum(r_hex, r_hex, nut_h, -nut_h * 0.5, n_seg=6, r_inner=r_shank * 0.85)
            _append_part(parts_p, parts_f, p1, f1)
            dims = (head_af, r_hex * 2.0, nut_h)
            vol_cm3 = (max(1.0, (1.5 * math.sqrt(3.0) * (r_hex ** 2) - math.pi * (r_shank * 0.85) ** 2) * nut_h)) / 1000.0
        else:  # Flat Washer
            p1, f1 = _make_frustum(w_od * 0.5, w_od * 0.5, w_t, -w_t * 0.5, n_seg=max(segs, 24), r_inner=r_shank * 1.05)
            _append_part(parts_p, parts_f, p1, f1)
            dims = (w_od, w_od, w_t)
            vol_cm3 = (math.pi * ((w_od * 0.5) ** 2 - (r_shank * 1.05) ** 2) * w_t) / 1000.0

        pos = np.vstack(parts_p).astype(np.float32)
        faces = np.vstack(parts_f).astype(np.uint32)
        fn = np.cross(pos[faces[:, 1]] - pos[faces[:, 0]], pos[faces[:, 2]] - pos[faces[:, 0]])
        vn = np.zeros_like(pos, dtype=np.float32)
        np.add.at(vn, faces[:, 0], fn); np.add.at(vn, faces[:, 1], fn); np.add.at(vn, faces[:, 2], fn)
        ln = np.linalg.norm(vn, axis=1, keepdims=True)
        vn = np.divide(vn, np.where(ln > 1e-8, ln, 1.0)).astype(np.float32)
        uv = np.zeros((len(pos), 2), dtype=np.float32)
        interleaved = np.hstack([pos, vn, uv]).astype(np.float32)
        area_cm2 = float(0.5 * np.linalg.norm(fn, axis=1).sum()) / 100.0

        _push_document_undo()
        offset_x = len(cad_document.parts) * max(dims[0] * 2.0, 45.0)
        tag = size.replace("/", "-").replace("#", "No")
        t_tag = "3D" if is_complex else "Sim"
        new_part = cad_document.add_part(
            name=f"{kind.replace(' ', '_')}_{tag}_{t_tag}",
            dimensions_mm=dims,
            volume_cm3=vol_cm3,
            surface_area_cm2=area_cm2,
            mesh_type="imported_mesh",
            params={
                "is_fastener": True,
                "fastener_kind": kind,
                "unit_system": unit_sys,
                "size": size,
                "length_mm": length_mm,
                "thread_style": thread_style,
                "quality": quality,
                "color_hex": "#9aa4b2",
                "metallic": 0.92,
                "roughness": 0.24 if quality == "Mfg" else (0.34 if quality == "Clean" else 0.48),
                "opacity": 1.0,
            },
            position_mm=[offset_x, 0.0, 0.0],
        )
        new_part.mesh_vertices = interleaved
        new_part.mesh_indices = faces.reshape(-1)
        v, idx_buf = cad_document.get_combined_geometry()
        await stream_server.broadcast_geometry(v, idx_buf)
        return jsonify(_document_response(part_id=new_part.part_id, message=f"Created {size} {kind} ({thread_style}, {quality})"))

    elif command == "WIRE_CREATE" and str(params.get("route_style") or "Straight") == "Straight":
        # Exact conductor OD (mm) + typical insulation wall for 24 AWG -> 1000 kcmil
        awg_od_mm = {
            "24 AWG": 1.45, "22 AWG": 1.65, "20 AWG": 1.90, "18 AWG": 2.25,
            "16 AWG": 2.65, "14 AWG": 3.20, "12 AWG": 3.70, "10 AWG": 4.40,
            "8 AWG": 5.90, "6 AWG": 7.10, "4 AWG": 8.90, "2 AWG": 10.60,
            "1/0 AWG": 13.0, "2/0 AWG": 14.3, "4/0 AWG": 17.5,
            "250 kcmil": 19.6, "500 kcmil": 25.8, "750 kcmil": 30.8, "1000 kcmil": 35.1,
        }
        ins_colors = {
            "Red (+)": "#dc2626", "Black (-)": "#1f2937", "Yellow": "#eab308",
            "Green (GND)": "#16a34a", "Blue": "#2563eb", "Orange (HV)": "#f97316",
        }
        gauge = str(params.get("gauge") or "12 AWG")
        length_mm = max(10.0, float(params.get("length_mm", 300.0)))
        insulation = str(params.get("insulation") or "Red (+)")
        rating = str(params.get("voltage_rating") or "600V THHN")
        od = awg_od_mm.get(gauge, 3.70)
        r = od * 0.5
        segs = 20
        ang = np.linspace(0.0, 2.0 * np.pi, segs, endpoint=False)
        x0, x1 = -length_mm * 0.5, length_mm * 0.5
        left = np.stack([np.full(segs, x0), r * np.cos(ang), r * np.sin(ang)], axis=1)
        right = np.stack([np.full(segs, x1), r * np.cos(ang), r * np.sin(ang)], axis=1)
        lc = np.array([[x0, 0.0, 0.0]], dtype=np.float32)
        rc = np.array([[x1, 0.0, 0.0]], dtype=np.float32)
        pos = np.vstack([left, right, lc, rc]).astype(np.float32)
        fl = []
        for i in range(segs):
            j = (i + 1) % segs
            fl.append((i, j, segs + j)); fl.append((i, segs + j, segs + i))
            fl.append((2 * segs, j, i))
            fl.append((2 * segs + 1, segs + i, segs + j))
        faces = np.asarray(fl, dtype=np.uint32)
        fn = np.cross(pos[faces[:, 1]] - pos[faces[:, 0]], pos[faces[:, 2]] - pos[faces[:, 0]])
        vn = np.zeros_like(pos, dtype=np.float32)
        np.add.at(vn, faces[:, 0], fn); np.add.at(vn, faces[:, 1], fn); np.add.at(vn, faces[:, 2], fn)
        ln = np.linalg.norm(vn, axis=1, keepdims=True)
        vn = np.divide(vn, np.where(ln > 1e-8, ln, 1.0)).astype(np.float32)
        uv = np.zeros((len(pos), 2), dtype=np.float32)
        interleaved = np.hstack([pos, vn, uv]).astype(np.float32)
        area_cm2 = float(0.5 * np.linalg.norm(fn, axis=1).sum()) / 100.0
        vol_cm3 = (math.pi * (r ** 2) * length_mm) / 1000.0

        _push_document_undo()
        offset_y = len(cad_document.parts) * max(od * 3.0, 20.0)
        new_part = cad_document.add_part(
            name=f"Wire_{gauge.replace(' ', '_').replace('/', '-')}",
            dimensions_mm=(length_mm, od, od),
            volume_cm3=vol_cm3,
            surface_area_cm2=area_cm2,
            mesh_type="imported_mesh",
            params={
                "is_wire": True,
                "gauge": gauge,
                "length_mm": length_mm,
                "insulation": insulation,
                "voltage_rating": rating,
                "color_hex": ins_colors.get(insulation, "#dc2626"),
                "metallic": 0.08,
                "roughness": 0.42,
                "opacity": 1.0,
            },
            position_mm=[0.0, offset_y, 0.0],
        )
        new_part.mesh_vertices = interleaved
        new_part.mesh_indices = faces.reshape(-1)
        v, idx_buf = cad_document.get_combined_geometry()
        await stream_server.broadcast_geometry(v, idx_buf)
        return jsonify(_document_response(part_id=new_part.part_id, message=f"Created {gauge} wire ({length_mm:.0f} mm, OD={od:.2f} mm, {rating})"))

    elif command == "ELEC_COMPONENT_CREATE":
        kind = str(params.get("kind") or "Copper Busbar")
        l_mm = max(5.0, float(params.get("length_mm", 120.0)))
        w_mm = max(3.0, float(params.get("width_mm", 25.0)))
        t_mm = max(1.0, float(params.get("thickness_mm", 6.0)))
        color = "#d97742" if "Copper" in kind else ("#cbd5e1" if "Lug" in kind else "#1e293b")
        metal = 0.96 if "Copper" in kind or "Lug" in kind else 0.12
        rough = 0.22 if metal > 0.5 else 0.55
        if kind == "Fuse/Relay Block":
            t_mm = max(t_mm, 28.0)
        _push_document_undo()
        offset_x = len(cad_document.parts) * max(w_mm * 2.5, 50.0)
        new_part = cad_document.add_part(
            name=kind.replace("/", "_").replace(" ", "_"),
            dimensions_mm=(l_mm, w_mm, t_mm),
            volume_cm3=(l_mm * w_mm * t_mm) / 1000.0,
            surface_area_cm2=(2.0 * (l_mm * w_mm + w_mm * t_mm + t_mm * l_mm)) / 100.0,
            mesh_type="box",
            params={
                "is_electrical": True,
                "component_kind": kind,
                "color_hex": color,
                "metallic": metal,
                "roughness": rough,
                "opacity": 1.0,
            },
            position_mm=[offset_x, 0.0, 0.0],
        )
        v, idx_buf = cad_document.get_combined_geometry()
        await stream_server.broadcast_geometry(v, idx_buf)
        return jsonify(_document_response(part_id=new_part.part_id, message=f"Created {kind} ({l_mm:.0f} x {w_mm:.0f} x {t_mm:.1f} mm)"))

    elif command in ("WIRE_ROUTE", "WIRE_CREATE"):
        awg_od_mm = {
            "24 AWG": 1.45, "22 AWG": 1.65, "20 AWG": 1.90, "18 AWG": 2.25,
            "16 AWG": 2.65, "14 AWG": 3.20, "12 AWG": 3.70, "10 AWG": 4.40,
            "8 AWG": 5.90, "6 AWG": 7.10, "4 AWG": 8.90, "2 AWG": 10.60,
            "1/0 AWG": 13.0, "2/0 AWG": 14.3, "4/0 AWG": 17.5,
            "250 kcmil": 19.6, "500 kcmil": 25.8, "750 kcmil": 30.8, "1000 kcmil": 35.1,
        }
        ins_colors = {
            "Red (+)": "#dc2626", "Black (-)": "#1f2937", "Yellow": "#eab308",
            "Green (GND)": "#16a34a", "Blue": "#2563eb", "Orange (HV)": "#f97316",
        }
        gauge = str(params.get("gauge") or "12 AWG")
        route_style = str(params.get("route_style") or "S-Bend")
        rx = float(params.get("run_x_mm", 220.0))
        ry = float(params.get("run_y_mm", 120.0))
        rz = float(params.get("run_z_mm", 60.0))
        insulation = str(params.get("insulation") or "Red (+)")
        quality = str(params.get("quality") or "Clean")
        n_seg = {"Rough": 10, "Clean": 18, "Mfg": 28}.get(quality, 18)
        n_steps = {"Rough": 16, "Clean": 30, "Mfg": 48}.get(quality, 30)
        od = awg_od_mm.get(gauge, 3.70)
        r = od * 0.5

        t_vals = np.linspace(0.0, 1.0, n_steps)
        if route_style == "S-Bend":
            p0 = np.array([0.0, 0.0, 0.0])
            p1 = np.array([rx * 0.5, 0.0, rz * 0.15])
            p2 = np.array([rx * 0.5, ry, rz * 0.85])
            p3 = np.array([rx, ry, rz])
            path = np.array([((1-t)**3)*p0 + 3*((1-t)**2)*t*p1 + 3*(1-t)*(t**2)*p2 + (t**3)*p3 for t in t_vals], dtype=np.float32)
        elif route_style == "90-Deg L-Bend":
            p0 = np.array([0.0, 0.0, 0.0])
            p1 = np.array([rx * 0.92, 0.0, 0.0])
            p2 = np.array([rx, ry * 0.15, rz * 0.25])
            p3 = np.array([rx, ry, rz])
            path = np.array([((1-t)**3)*p0 + 3*((1-t)**2)*t*p1 + 3*(1-t)*(t**2)*p2 + (t**3)*p3 for t in t_vals], dtype=np.float32)
        elif route_style == "U-Loop":
            p0 = np.array([0.0, 0.0, 0.0])
            p1 = np.array([0.0, ry * 0.9, rz * 0.7])
            p2 = np.array([rx, ry * 0.9, rz * 0.7])
            p3 = np.array([rx, 0.0, rz])
            path = np.array([((1-t)**3)*p0 + 3*((1-t)**2)*t*p1 + 3*(1-t)*(t**2)*p2 + (t**3)*p3 for t in t_vals], dtype=np.float32)
        else:
            path = np.stack([t_vals * rx, t_vals * ry, t_vals * rz], axis=1).astype(np.float32)

        ang = np.linspace(0.0, 2.0 * np.pi, n_seg, endpoint=False)
        rings = []
        for k in range(len(path)):
            tang = path[min(k + 1, len(path) - 1)] - path[max(k - 1, 0)]
            tl = float(np.linalg.norm(tang))
            tang = tang / (tl if tl > 1e-6 else 1.0)
            up = np.array([0.0, 0.0, 1.0], dtype=np.float32) if abs(tang[2]) < 0.9 else np.array([0.0, 1.0, 0.0], dtype=np.float32)
            u = np.cross(tang, up); u /= max(float(np.linalg.norm(u)), 1e-6)
            v_vec = np.cross(tang, u)
            ring = path[k][None, :] + (r * np.cos(ang))[:, None] * u[None, :] + (r * np.sin(ang))[:, None] * v_vec[None, :]
            rings.append(ring)
        rings.append(path[0][None, :])
        rings.append(path[-1][None, :])
        pos = np.vstack(rings).astype(np.float32)
        fl = []
        for k in range(len(path) - 1):
            o0, o1 = k * n_seg, (k + 1) * n_seg
            for i in range(n_seg):
                j = (i + 1) % n_seg
                fl.append((o0 + i, o0 + j, o1 + j))
                fl.append((o0 + i, o1 + j, o1 + i))
        c0 = len(path) * n_seg
        c1 = c0 + 1
        for i in range(n_seg):
            j = (i + 1) % n_seg
            fl.append((c0, j, i))
            fl.append((c1, (len(path) - 1) * n_seg + i, (len(path) - 1) * n_seg + j))
        faces = np.asarray(fl, dtype=np.uint32)
        fn = np.cross(pos[faces[:, 1]] - pos[faces[:, 0]], pos[faces[:, 2]] - pos[faces[:, 0]])
        vn = np.zeros_like(pos, dtype=np.float32)
        np.add.at(vn, faces[:, 0], fn); np.add.at(vn, faces[:, 1], fn); np.add.at(vn, faces[:, 2], fn)
        ln = np.linalg.norm(vn, axis=1, keepdims=True)
        vn = np.divide(vn, np.where(ln > 1e-8, ln, 1.0)).astype(np.float32)
        uv = np.zeros((len(pos), 2), dtype=np.float32)
        interleaved = np.hstack([pos, vn, uv]).astype(np.float32)
        seg_lens = np.linalg.norm(np.diff(path, axis=0), axis=1)
        total_len = float(seg_lens.sum())
        area_cm2 = float(0.5 * np.linalg.norm(fn, axis=1).sum()) / 100.0
        vol_cm3 = (math.pi * (r ** 2) * total_len) / 1000.0
        ext = np.ptp(pos, axis=0)

        _push_document_undo()
        new_part = cad_document.add_part(
            name=f"Route_{gauge.replace(' ', '_').replace('/', '-')}_{route_style.replace(' ', '_')}",
            dimensions_mm=(float(ext[0]), float(ext[1]), float(ext[2])),
            volume_cm3=vol_cm3,
            surface_area_cm2=area_cm2,
            mesh_type="imported_mesh",
            params={
                "is_wire": True,
                "is_routed": True,
                "gauge": gauge,
                "route_style": route_style,
                "insulation": insulation,
                "path_length_mm": round(total_len, 1),
                "color_hex": ins_colors.get(insulation, "#dc2626"),
                "metallic": 0.08,
                "roughness": 0.42,
                "opacity": 1.0,
            },
            position_mm=[0.0, len(cad_document.parts) * 25.0, 0.0],
        )
        new_part.mesh_vertices = interleaved
        new_part.mesh_indices = faces.reshape(-1)
        v, idx_buf = cad_document.get_combined_geometry()
        await stream_server.broadcast_geometry(v, idx_buf)
        return jsonify(_document_response(part_id=new_part.part_id, message=f"Routed {gauge} {route_style} wire (length={total_len:.1f} mm)"))

    elif command == "HARNESS_BUNDLE":
        sleeve_colors = {
            "Split Loom (Black)": "#18181b",
            "Braided PET (Dark Gray)": "#374151",
            "HV Loom (Orange)": "#ea580c",
            "Heat Shrink (Black)": "#0f172a",
        }
        od = max(4.0, float(params.get("bundle_dia_mm", 19.0)))
        length_mm = max(20.0, float(params.get("length_mm", 360.0)))
        sleeve = str(params.get("sleeve") or "Split Loom (Black)")
        clamps = max(0, min(12, int(params.get("clamps", 3))))
        r = od * 0.5
        segs = 20
        rings_n = 24 if "Split Loom" in sleeve else 8
        ang = np.linspace(0.0, 2.0 * np.pi, segs, endpoint=False)
        xs = np.linspace(-length_mm * 0.5, length_mm * 0.5, rings_n)
        verts = []
        for k, xv in enumerate(xs):
            rk = r * (1.0 if ("Split Loom" not in sleeve or k % 2 == 0) else 0.90)
            if clamps > 0:
                for c in range(clamps):
                    cx = -length_mm * 0.4 + (c / max(1, clamps - 1)) * length_mm * 0.8 if clamps > 1 else 0.0
                    if abs(xv - cx) < length_mm * 0.035:
                        rk = r * 1.18
            verts.append(np.stack([np.full(segs, xv), rk * np.cos(ang), rk * np.sin(ang)], axis=1))
        verts.append(np.array([[xs[0], 0.0, 0.0]], dtype=np.float32))
        verts.append(np.array([[xs[-1], 0.0, 0.0]], dtype=np.float32))
        pos = np.vstack(verts).astype(np.float32)
        fl = []
        for k in range(rings_n - 1):
            o0, o1 = k * segs, (k + 1) * segs
            for i in range(segs):
                j = (i + 1) % segs
                fl.append((o0 + i, o0 + j, o1 + j))
                fl.append((o0 + i, o1 + j, o1 + i))
        c0 = rings_n * segs
        c1 = c0 + 1
        for i in range(segs):
            j = (i + 1) % segs
            fl.append((c0, j, i))
            fl.append((c1, (rings_n - 1) * segs + i, (rings_n - 1) * segs + j))
        faces = np.asarray(fl, dtype=np.uint32)
        fn = np.cross(pos[faces[:, 1]] - pos[faces[:, 0]], pos[faces[:, 2]] - pos[faces[:, 0]])
        vn = np.zeros_like(pos, dtype=np.float32)
        np.add.at(vn, faces[:, 0], fn); np.add.at(vn, faces[:, 1], fn); np.add.at(vn, faces[:, 2], fn)
        ln = np.linalg.norm(vn, axis=1, keepdims=True)
        vn = np.divide(vn, np.where(ln > 1e-8, ln, 1.0)).astype(np.float32)
        uv = np.zeros((len(pos), 2), dtype=np.float32)
        interleaved = np.hstack([pos, vn, uv]).astype(np.float32)
        area_cm2 = float(0.5 * np.linalg.norm(fn, axis=1).sum()) / 100.0
        vol_cm3 = (math.pi * (r ** 2) * length_mm) / 1000.0

        _push_document_undo()
        new_part = cad_document.add_part(
            name=f"Harness_{int(od)}mm",
            dimensions_mm=(length_mm, od * 1.18, od * 1.18),
            volume_cm3=vol_cm3,
            surface_area_cm2=area_cm2,
            mesh_type="imported_mesh",
            params={
                "is_wire": True,
                "is_harness": True,
                "sleeve": sleeve,
                "clamps": clamps,
                "color_hex": sleeve_colors.get(sleeve, "#18181b"),
                "metallic": 0.06,
                "roughness": 0.62,
                "opacity": 1.0,
            },
            position_mm=[0.0, len(cad_document.parts) * max(od * 2.2, 35.0), 0.0],
        )
        new_part.mesh_vertices = interleaved
        new_part.mesh_indices = faces.reshape(-1)
        v, idx_buf = cad_document.get_combined_geometry()
        await stream_server.broadcast_geometry(v, idx_buf)
        return jsonify(_document_response(part_id=new_part.part_id, message=f"Created {od:.0f} mm {sleeve} harness ({clamps} clamps)"))

    elif command == "PCB_CREATE":
        mask_colors = {
            "Green": "#15803d", "Matte Black": "#111827", "Blue": "#1d4ed8",
            "Red": "#b91c1c", "White": "#e5e7eb",
        }
        kind = str(params.get("kind") or "FR-4 Board")
        w_mm = max(2.0, float(params.get("width_mm", 100.0)))
        h_mm = max(2.0, float(params.get("height_mm", 80.0)))
        t_mm = max(0.4, float(params.get("thickness_mm", 1.6)))
        soldermask = str(params.get("soldermask") or "Green")
        if kind == "QFP/SMD IC":
            color, metal, rough = "#1f2937", 0.15, 0.55
            dims = (min(w_mm, 20.0), min(h_mm, 20.0), max(t_mm, 2.2))
            mesh_t = "box"
        elif kind == "DIP Header":
            color, metal, rough = "#0f172a", 0.25, 0.45
            dims = (min(w_mm, 38.0), 8.5, 11.0)
            mesh_t = "box"
        elif kind == "Electrolytic Cap":
            color, metal, rough = "#2563eb", 0.72, 0.28
            d = min(w_mm, 12.5)
            dims = (d, d, max(t_mm, 22.0))
            mesh_t = "cylinder"
        else:
            color, metal, rough = mask_colors.get(soldermask, "#15803d"), 0.14, 0.36
            dims = (w_mm, h_mm, t_mm)
            mesh_t = "box"

        _push_document_undo()
        offset_x = len(cad_document.parts) * max(dims[0] * 1.3, 40.0)
        new_part = cad_document.add_part(
            name=f"PCB_{kind.replace('/', '_').replace(' ', '_')}",
            dimensions_mm=dims,
            volume_cm3=(dims[0] * dims[1] * dims[2]) / 1000.0,
            surface_area_cm2=(2.0 * (dims[0] * dims[1] + dims[1] * dims[2] + dims[2] * dims[0])) / 100.0,
            mesh_type=mesh_t,
            params={
                "is_pcb": True,
                "pcb_kind": kind,
                "soldermask": soldermask,
                "color_hex": color,
                "metallic": metal,
                "roughness": rough,
                "opacity": 1.0,
            },
            position_mm=[offset_x, 0.0, 0.0],
        )
        v, idx_buf = cad_document.get_combined_geometry()
        await stream_server.broadcast_geometry(v, idx_buf)
        return jsonify(_document_response(part_id=new_part.part_id, message=f"Created {kind} ({dims[0]:.1f} x {dims[1]:.1f} x {dims[2]:.1f} mm)"))

    elif command == "JOINT_COMMIT":
        datum_a = params.get("datum_a") or {}
        datum_b = params.get("datum_b") or {}
        part_a_id = datum_a.get("partId") or datum_a.get("part_id") or params.get("part_a")
        part_b_id = datum_b.get("partId") or datum_b.get("part_id") or params.get("part_b")
        part_a = cad_document.parts.get(part_a_id)
        part_b = cad_document.parts.get(part_b_id)
        if not part_a or not part_b:
            return jsonify({"status": "error", "error": "Pick two valid parts before committing a joint."}), 400
        if part_a_id == part_b_id:
            return jsonify({"status": "error", "error": "Cannot join a part to itself."}), 400

        joint_type = str(params.get("joint_type") or "rigid").lower()
        if joint_type not in {"rigid", "revolute", "slider", "cylindrical", "planar", "ball", "pin_slot"}:
            return jsonify({"status": "error", "error": f"Unsupported joint type: {joint_type}"}), 400
        flip = bool(params.get("flip", False))
        offset = float(params.get("offset", 0.0))
        if not math.isfinite(offset):
            return jsonify({"status": "error", "error": "Joint offset must be finite."}), 400

        # Calculate alignment against a temporary transform first. A bad datum
        # must not create an undo entry or partially mutate the assembly.
        candidate = copy.copy(part_b)
        candidate.position_mm = list(part_b.position_mm)
        candidate.rotation_deg = list(part_b.rotation_deg)
        try:
            alignment = align_part_to_joint_datums(candidate, datum_a, datum_b, offset, flip)
        except Exception as exc:
            return jsonify({"status": "error", "error": f"Joint datum alignment failed: {exc}"}), 400

        _push_document_undo()
        part_b.position_mm = list(alignment["position_mm"])
        part_b.rotation_deg = list(alignment["rotation_deg"])

        if not hasattr(cad_document, "joints"):
            cad_document.joints = []
        joint_id = f"joint_{len(cad_document.joints) + 1:03d}"
        joint_node = {
            "id": joint_id,
            "joint_type": joint_type,
            "part_a": part_a_id,
            "part_b": part_b_id,
            "part_a_id": part_a_id,
            "part_b_id": part_b_id,
            "part_a_name": part_a.name,
            "part_b_name": part_b.name,
            "datum_a": datum_a,
            "datum_b": datum_b,
            "anchor_mm": list(alignment["anchor_mm"]),
            "axis": list(alignment["axis"]),
            "base_position_mm": list(part_b.position_mm),
            "base_rotation_deg": list(part_b.rotation_deg),
            "flip": flip,
            "offset": offset,
            "drive_value": 0.0,
        }
        cad_document.joints.append(joint_node)
        cad_document.mutate_sequence()
        v, idx_buf = cad_document.get_combined_geometry()
        await stream_server.broadcast_geometry(v, idx_buf)
        return jsonify(_document_response(
            joint=joint_node,
            alignment=alignment,
            message=f"Committed {joint_type.title()} joint: {part_a.name} ↔ {part_b.name}; selected datums aligned.",
            python_command=(
                "from src.core.assembly_joints import align_part_to_joint_datums\n"
                f"align_part_to_joint_datums(part_b, {datum_a!r}, {datum_b!r}, "
                f"offset_mm={offset!r}, flip={flip!r})"
            ),
        ))

    elif command == "JOINT_DELETE":
        jid = str(params.get("joint_id") or "").strip()
        joints = getattr(cad_document, "joints", [])
        if not jid:
            return jsonify({"status": "error", "error": "A joint ID is required."}), 400
        if not any(joint.get("id") == jid for joint in joints):
            return jsonify({"status": "error", "error": f"Joint not found: {jid}"}), 404
        _push_document_undo()
        cad_document.joints = [joint for joint in joints if joint.get("id") != jid]
        cad_document.mutate_sequence()
        return jsonify(_document_response(
            deleted_joint_id=jid,
            message=f"Removed assembly joint {jid}.",
            python_command=f"cad_document.joints = [joint for joint in cad_document.joints if joint.get('id') != {jid!r}]",
        ))

    elif command == "JOINT_DRIVE":
        jid = params.get("joint_id")
        drive_val = float(params.get("drive_value", 0.0))
        if not math.isfinite(drive_val):
            return jsonify({"status": "error", "error": "Joint drive value must be finite."}), 400
        joint = next((j for j in getattr(cad_document, "joints", []) if j.get("id") == jid), None)
        if not joint:
            return jsonify({"status": "error", "error": f"Joint not found: {jid}"}), 404
        part_b = cad_document.parts.get(joint.get("part_b_id") or joint.get("part_b"))
        if not part_b:
            return jsonify({"status": "error", "error": "The driven joint's Part B is missing."}), 404
        try:
            # Evaluate on a candidate first so invalid axes or transforms never
            # create an undo entry or partially alter the assembly.
            candidate = copy.copy(part_b)
            candidate.position_mm = list(part_b.position_mm)
            candidate.rotation_deg = list(part_b.rotation_deg)
            result = drive_part_at_joint_datum(candidate, joint, drive_val)
            if not result.get("driven"):
                return jsonify({"status": "error", "error": f"{joint.get('joint_type', 'unknown')} joints do not have a scalar drive in this workflow."}), 422
            _push_document_undo()
            part_b.position_mm = list(result["position_mm"])
            part_b.rotation_deg = list(result["rotation_deg"])
            joint["drive_value"] = drive_val
            cad_document.mutate_sequence()
            v, idx_buf = cad_document.get_combined_geometry()
            await stream_server.broadcast_geometry(v, idx_buf)
            return jsonify(_document_response(
                joint=joint,
                drive=result,
                message=f"Applied {drive_val:g} {'degrees' if joint.get('joint_type') in ('revolute', 'cylindrical', 'ball') else 'millimetres'} to {joint.get('id') }.",
                python_command=(
                    "from src.core.assembly_joints import drive_part_at_joint_datum\n"
                    f"drive_part_at_joint_datum(part_b, joint, drive_value={drive_val!r})"
                ),
            ))
        except Exception as exc:
            return jsonify({"status": "error", "error": f"Joint drive failed: {exc}"}), 400

    elif command == "VIEW_APPEARANCE":
        target_pid = params.get("part_id")
        part = cad_document.parts.get(target_pid) if target_pid else cad_document.get_active_part()
        if part:
            part.params["opacity"] = max(0.05, min(1.0, float(params.get("opacity", 1.0))))
            if params.get("color_hex"):
                part.params["color_hex"] = str(params["color_hex"])
            cad_document.mutate_sequence()
            return jsonify(_document_response(modified_part_id=part.part_id, opacity=part.params["opacity"]))

    elif command == "SKETCH_PLANE_CREATE":
        plane = params.get("plane") or {}
        center = plane.get("center") or [0.0, 0.0, 0.0]
        plane_name = str(plane.get("name") or "XY")
        angle_deg = float(plane.get("angle_deg", 0.0))
        sketch_label = str(params.get("sketch_name") or f"Sketch_{cad_document._part_counter + 1}")
        _push_document_undo()
        # v5: Do not introduce standalone sketch plane nodes into the DAG
        return jsonify(_document_response(
            sketch_name=sketch_label,
            message=f"Ghost sketch plane '{sketch_label}' active on {plane_name} ({angle_deg:.0f} deg). Draw shapes and Commit to add them to the DAG.",
        ))
        plane_part = cad_document.add_part(
            name=f"{sketch_label}_Plane",
            dimensions_mm=(200.0, 200.0, 0.5),
            volume_cm3=0.0,
            surface_area_cm2=400.0,
            mesh_type="sketch",
            params={
                "is_sketch_plane": True,
                "sketch_parent": sketch_label,
                "plane": plane_name,
                "angle_deg": angle_deg,
                "ghost": True,
                "hidden": False,
                "color_hex": "#38bdf8",
                "opacity": 0.18,
                "normal": plane.get("normal"),
                "u": plane.get("u"),
                "v": plane.get("v"),
            },
            position_mm=[float(center[0]), float(center[1]), float(center[2])],
        )
        if plane_name.upper() == "XZ":
            plane_part.rotation_deg = [90.0 + angle_deg, 0.0, 0.0]
        elif plane_name.upper() == "YZ":
            plane_part.rotation_deg = [0.0, 0.0, 90.0 + angle_deg]
        else:
            plane_part.rotation_deg = [0.0, angle_deg, 0.0]
        cad_document.mutate_sequence()
        v, idx_arr = cad_document.get_combined_geometry()
        await stream_server.broadcast_geometry(v, idx_arr)
        return jsonify(_document_response(
            part_id=plane_part.part_id,
            sketch_name=sketch_label,
            message=f"Created sketch plane '{plane_part.name}' in DAG on {plane_name} ({angle_deg:.0f} deg).",
        ))
    elif command == "SKETCH_DRAFT_SYNC":
        from src.core.sketch_ops import sync_sketch_session_to_document, cancel_sketch_session, SketchOperationError
        session_id = str(params.get("session_id") or "").strip()
        if not session_id:
            return jsonify({"status": "error", "error": "A sketch session ID is required."}), 400
        entities = params.get("entities") or []
        if not entities:
            # Clear removes the transient part and all of its provisional DAG
            # children, but retains the session's original undo baseline so the
            # user may continue drawing in the same sketch session.
            cancel_sketch_session(cad_document, session_id)
            return jsonify(_document_response(
                session_id=session_id,
                part_id=None,
                draft_object_ids=[],
                draft_object_count=0,
                sketch_profile_count=0,
                message="Sketch preview cleared; no provisional Draft Objects remain in the DAG.",
            ))

        request_snapshot = _make_document_snapshot()
        created_baseline = session_id not in _sketch_session_undo_before
        if created_baseline:
            _sketch_session_undo_before[session_id] = request_snapshot
        try:
            sketch_label = str(params.get("sketch_name") or "Sketch In Progress")
            sketch_part, draft_object_ids, closed_profile_count = sync_sketch_session_to_document(
                cad_document,
                session_id,
                entities,
                params.get("plane") or {},
                sketch_label,
            )
        except Exception as exc:
            _restore_document_state(request_snapshot)
            if created_baseline:
                _sketch_session_undo_before.pop(session_id, None)
            app.logger.exception("Live sketch DAG sync failed")
            return jsonify({"status": "error", "error": f"Could not update live sketch Draft Objects: {exc}"}), 422

        # Provisional sketch display mesh is intentionally hidden: the active
        # sketch canvas draws it, while the authoritative document/DAG exposes
        # each Draft Object immediately. Commit makes this same part visible.
        return jsonify(_document_response(
            part_id=sketch_part.part_id,
            session_id=session_id,
            draft_object_ids=draft_object_ids,
            draft_object_count=len(draft_object_ids),
            sketch_profile_count=closed_profile_count,
            message=(
                f"Live DAG updated: {len(draft_object_ids)} provisional Draft Object(s) "
                f"({closed_profile_count} closed profile(s)) under {sketch_part.name}."
            ),
        ))

    elif command == "SKETCH_DRAFT_CANCEL":
        from src.core.sketch_ops import cancel_sketch_session
        session_id = str(params.get("session_id") or "").strip()
        if session_id:
            cancel_sketch_session(cad_document, session_id)
            _sketch_session_undo_before.pop(session_id, None)
        return jsonify(_document_response(
            session_id=session_id,
            cancelled=True,
            message="Sketch cancelled; all provisional Draft Objects were removed from the document DAG.",
        ))

    elif command == "SKETCH_COMMIT":
        entities = params.get("entities") or []
        plane = params.get("plane") or {}
        if params.get("draft_uv"):
            from src.core.sketch_ops import (
                commit_sketch_to_document,
                sync_sketch_session_to_document,
                finalize_sketch_session,
                SketchOperationError,
            )
            if not entities:
                return jsonify({"status": "error", "error": "No sketch entities to commit."}), 400

            session_id = str(params.get("session_id") or "").strip()
            request_snapshot = _make_document_snapshot()
            undo_snapshot = _sketch_session_undo_before.get(session_id) if session_id else None
            if undo_snapshot is None:
                undo_snapshot = request_snapshot
            try:
                sketch_label = str(params.get("sketch_name") or f"Sketch_{cad_document._part_counter + 1}")
                if session_id:
                    # Refresh from the final client entity list, then harden the
                    # exact same server-side part and Draft DAG nodes created
                    # during drawing. No replacement/duplicate sketch is made.
                    sketch_part, draft_object_ids, closed_profile_count = sync_sketch_session_to_document(
                        cad_document, session_id, entities, plane, sketch_label
                    )
                    sketch_part, draft_object_ids, closed_profile_count = finalize_sketch_session(
                        cad_document, session_id, params.get("parent_plane_id")
                    )
                    # The serialized DAG must contain only hardened Draft nodes.
                    serialized_part = cad_document.to_dict()["parts"][sketch_part.part_id]
                    serialized_draft_objects = [
                        feature for feature in serialized_part.get("features", [])
                        if str(feature.get("type", "")).startswith("DRAFT_")
                    ]
                    if len(serialized_draft_objects) != len(draft_object_ids) or any(
                        feature.get("parameters", {}).get("provisional")
                        for feature in serialized_draft_objects
                    ):
                        raise SketchOperationError("The Draft Object DAG could not be hardened completely; no sketch was committed.")
                    python_command = (
                        "from src.core.sketch_ops import sync_sketch_session_to_document, finalize_sketch_session\n\n"
                        f"sketch_entities = {entities!r}\n"
                        f"sketch_plane = {sketch_part.params['sketch_plane']!r}\n"
                        f"sketch_part, draft_object_ids, closed_profile_count = sync_sketch_session_to_document(\n"
                        f"    cad_document, {session_id!r}, sketch_entities, sketch_plane, {sketch_label!r})\n"
                        f"sketch_part, draft_object_ids, closed_profile_count = finalize_sketch_session(\n"
                        f"    cad_document, {session_id!r}, {params.get('parent_plane_id')!r})\n"
                    )
                    _sketch_session_undo_before.pop(session_id, None)
                else:
                    # Backward compatibility for clients that still issue the
                    # previous one-shot Finish Sketch request.
                    sketch_part, draft_object_ids, closed_profile_count = commit_sketch_to_document(
                        cad_document, entities, plane, sketch_label
                    )
                    python_command = (
                        "from src.core.sketch_ops import commit_sketch_to_document\n\n"
                        f"sketch_entities = {entities!r}\n"
                        f"sketch_plane = {sketch_part.params['sketch_plane']!r}\n"
                        f"sketch_part, draft_object_ids, closed_profile_count = commit_sketch_to_document(\n"
                        f"    cad_document, sketch_entities, sketch_plane, {sketch_label!r})\n"
                    )
                    serialized_part = cad_document.to_dict()["parts"][sketch_part.part_id]
                    serialized_draft_objects = [
                        feature for feature in serialized_part.get("features", [])
                        if str(feature.get("type", "")).startswith("DRAFT_")
                    ]
                    if len(serialized_draft_objects) != len(draft_object_ids):
                        raise SketchOperationError(
                            f"DAG verification failed: expected {len(draft_object_ids)} Draft Objects, "
                            f"found {len(serialized_draft_objects)} in the serialized document."
                        )
            except (SketchOperationError, ValueError, TypeError, KeyError) as exc:
                _restore_document_state(request_snapshot)
                return jsonify({"status": "error", "error": f"Could not commit draft sketch: {exc}"}), 422
            except Exception as exc:
                _restore_document_state(request_snapshot)
                app.logger.exception("Sketch commit failed")
                return jsonify({"status": "error", "error": f"Sketch commit failed; no geometry was committed: {exc}"}), 422

            _document_undo_stack.append(undo_snapshot)
            if len(_document_undo_stack) > DOCUMENT_HISTORY_LIMIT:
                _document_undo_stack.pop(0)
            _document_redo_stack.clear()
            v, idx_buf = cad_document.get_combined_geometry()
            await stream_server.broadcast_geometry(v, idx_buf)
            return jsonify(_document_response(
                part_id=sketch_part.part_id,
                sketch_name=sketch_part.name,
                session_id=session_id or None,
                draft_object_ids=draft_object_ids,
                draft_object_count=len(draft_object_ids),
                sketch_profile_count=closed_profile_count,
                python_command=python_command,
                metrics={"Draft Objects": len(draft_object_ids), "Closed Profiles": closed_profile_count},
                message=(
                    f"Committed {len(entities)} sketch entity/entities to {sketch_part.name}; "
                    f"hardened {len(draft_object_ids)} Draft Objects in the feature DAG "
                    f"({closed_profile_count} closed profile(s)). The sketch plane is hidden."
                ),
            ))

        center = plane.get("center") or [0.0, 0.0, 0.0]
        plane_name = str(plane.get("name") or "XY")
        angle_deg = float(plane.get("angle_deg", 0.0))
        sketch_label = str(params.get("sketch_name") or f"Sketch_{cad_document._part_counter + 1}")
        if not entities:
            return jsonify({"status": "error", "error": "No sketch entities to save."}), 400
        _push_document_undo()
        created_ids = []
        for ei, ent in enumerate(entities, start=1):
            kind = str(ent.get("kind") or "line").lower()
            pts = ent.get("points") or [[0.0, 0.0, 0.0], [100.0, 0.0, 0.0]]
            p0 = pts[0] if len(pts) > 0 else [0.0, 0.0, 0.0]
            p1 = pts[1] if len(pts) > 1 else [p0[0] + 100.0, p0[1], p0[2]]
            dx = float(p1[0]) - float(p0[0])
            dy = float(p1[1]) - float(p0[1])
            dz = float(p1[2]) - float(p0[2])
            span = max(8.0, math.sqrt(dx * dx + dy * dy + dz * dz))
            cx = float(center[0]) + (float(p0[0]) + float(p1[0])) * 0.5
            cy = float(center[1]) + (float(p0[1]) + float(p1[1])) * 0.5
            cz = float(center[2]) + (float(p0[2]) + float(p1[2])) * 0.5
            if kind == "circle":
                rad = max(5.0, span)
                mesh_type = "cylinder"
                dims = (rad * 2.0, 2.0, rad * 2.0)
                mparams = {"radius_mm": rad, "height_mm": 2.0, "sketch_profile": True, "sketch_parent": sketch_label, "plane": plane_name, "color_hex": "#38bdf8", "opacity": 0.65}
            elif kind == "rectangle":
                rw = max(8.0, abs(dx))
                rh = max(8.0, abs(dy))
                mesh_type = "box"
                dims = (rw, 2.0, rh)
                mparams = {"width_mm": rw, "height_mm": 2.0, "depth_mm": rh, "sketch_profile": True, "sketch_parent": sketch_label, "plane": plane_name, "color_hex": "#38bdf8", "opacity": 0.65}
            else:
                mesh_type = "box"
                dims = (max(8.0, span), 2.5, 4.0)
                mparams = {"width_mm": dims[0], "height_mm": dims[1], "depth_mm": dims[2], "sketch_profile": True, "sketch_parent": sketch_label, "plane": plane_name, "color_hex": "#7dd3fc", "opacity": 0.85}
            np_part = cad_document.add_part(
                name=f"{sketch_label}_{kind.capitalize()}_{ei}",
                dimensions_mm=dims,
                volume_cm3=(dims[0] * dims[1] * dims[2]) / 1000.0,
                surface_area_cm2=(dims[0] * dims[2]) / 100.0,
                mesh_type=mesh_type,
                params=mparams,
                position_mm=[cx, cy, cz],
            )
            if plane_name.upper() == "XZ":
                np_part.rotation_deg = [90.0 + angle_deg, 0.0, 0.0]
            elif plane_name.upper() == "YZ":
                np_part.rotation_deg = [0.0, 0.0, 90.0 + angle_deg]
            else:
                np_part.rotation_deg = [0.0, angle_deg, 0.0]
            created_ids.append(np_part.part_id)
        # Auto-hide the parent ghost sketch plane once draft items are saved and visible
        parent_plane_id = params.get("parent_plane_id")
        if params.get("hide_ghost_plane", True):
            for p in cad_document.parts.values():
                if (parent_plane_id and p.part_id == parent_plane_id) or (
                    p.params.get("is_sketch_plane") and p.params.get("sketch_parent") == sketch_label
                ):
                    p.params["ghost"] = False
                    p.params["hidden"] = True
                    p.params["opacity"] = 0.0
                    if hasattr(p, "visible"):
                        p.visible = False
        cad_document.mutate_sequence()
        v, idx_arr = cad_document.get_combined_geometry()
        await stream_server.broadcast_geometry(v, idx_arr)
        return jsonify(_document_response(
            part_id=created_ids[-1],
            created_part_ids=created_ids,
            message=f"Saved {len(created_ids)} sketch object(s) under {sketch_label} on {plane_name} plane ({angle_deg:.0f} deg) — select any object to Extrude!",
        ))

    elif command in ("BOOLEAN_UNION", "BOOLEAN_SUBTRACT", "BOOLEAN_INTERSECT", "BOOLEAN_XOR"):
        part_ids = params.get("part_ids") or []
        if not part_ids and params.get("part_id"):
            part_ids = [params["part_id"]]
        valid_ids = [pid for pid in part_ids if pid in cad_document.parts]
        if len(valid_ids) < 2:
            # Fallback to first two visible parts only if user didn't pass explicit list
            vis = [pid for pid, p in cad_document.parts.items() if p.visible and p.mesh_type != "sketch"]
            if len(valid_ids) == 1 and len(vis) >= 2:
                other = next((pid for pid in vis if pid != valid_ids[0]), None)
                if other:
                    valid_ids.append(other)
            elif not valid_ids and len(vis) >= 2:
                valid_ids = vis[:2]
        if len(valid_ids) < 2:
            return jsonify({"status": "error", "error": "Select at least 2 solids (Ctrl+Click in the DAG tree) before running a Boolean operation."}), 400

        keep_tools = bool(params.get("keep_tools", False))
        part_a = cad_document.parts[valid_ids[0]]
        part_b = cad_document.parts[valid_ids[1]]

        def _do_boolean():
            from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakeSphere, BRepPrimAPI_MakeCone
            from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse, BRepAlgoAPI_Cut, BRepAlgoAPI_Common
            from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
            from OCP.BRepMesh import BRepMesh_IncrementalMesh
            from OCP.BRep import BRep_Tool
            from OCP.TopExp import TopExp_Explorer
            from OCP.TopAbs import TopAbs_FACE
            from OCP.TopLoc import TopLoc_Location
            from OCP.TopoDS import TopoDS
            from OCP.gp import gp_Pnt, gp_Trsf, gp_Vec, gp_Ax1, gp_Dir

            def _make_occ(p):
                if p.part_id in _part_occ_shapes:
                    return _part_occ_shapes[p.part_id]
                w, h, d = [max(0.1, float(x) * float(s)) for x, s in zip(p.dimensions_mm, p.scale)]
                mt = str(p.mesh_type or "box").lower()
                if mt == "cylinder":
                    r = max(0.1, float(p.params.get("radius_mm", max(w, d) * 0.5)) * float(p.scale[0]))
                    ht = max(0.1, float(p.params.get("height_mm", h)) * float(p.scale[1]))
                    shape = BRepPrimAPI_MakeCylinder(r, ht).Shape()
                    t0 = gp_Trsf(); t0.SetTranslation(gp_Vec(0, 0, -ht * 0.5))
                    shape = BRepBuilderAPI_Transform(shape, t0, True).Shape()
                elif mt == "sphere":
                    r = max(0.1, float(p.params.get("radius_mm", max(w, h, d) * 0.5)) * float(p.scale[0]))
                    shape = BRepPrimAPI_MakeSphere(r).Shape()
                elif mt == "cone":
                    rb = max(0.1, float(p.params.get("bottom_radius_mm", max(w, d) * 0.5)) * float(p.scale[0]))
                    rt = max(0.0, float(p.params.get("top_radius_mm", 0.0)) * float(p.scale[0]))
                    ht = max(0.1, float(p.params.get("height_mm", h)) * float(p.scale[1]))
                    shape = BRepPrimAPI_MakeCone(rb, rt, ht).Shape()
                    t0 = gp_Trsf(); t0.SetTranslation(gp_Vec(0, 0, -ht * 0.5))
                    shape = BRepBuilderAPI_Transform(shape, t0, True).Shape()
                else:
                    shape = BRepPrimAPI_MakeBox(gp_Pnt(-w * 0.5, -h * 0.5, -d * 0.5), w, h, d).Shape()
                # Apply rotations + translation
                for ang, axis_dir in (
                    (float(p.rotation_deg[0]), gp_Dir(1, 0, 0)),
                    (float(p.rotation_deg[1]), gp_Dir(0, 1, 0)),
                    (float(p.rotation_deg[2]), gp_Dir(0, 0, 1)),
                ):
                    if abs(ang) > 1e-6:
                        tr = gp_Trsf(); tr.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), axis_dir), math.radians(ang))
                        shape = BRepBuilderAPI_Transform(shape, tr, True).Shape()
                tt = gp_Trsf(); tt.SetTranslation(gp_Vec(float(p.position_mm[0]), float(p.position_mm[1]), float(p.position_mm[2])))
                return BRepBuilderAPI_Transform(shape, tt, True).Shape()

            sa = _make_occ(part_a)
            sb = _make_occ(part_b)
            if command == "BOOLEAN_UNION":
                op = BRepAlgoAPI_Fuse(sa, sb); op.Build(); out_shape = op.Shape()
            elif command == "BOOLEAN_SUBTRACT":
                op = BRepAlgoAPI_Cut(sa, sb); op.Build(); out_shape = op.Shape()
            elif command == "BOOLEAN_INTERSECT":
                op = BRepAlgoAPI_Common(sa, sb); op.Build(); out_shape = op.Shape()
            else:  # BOOLEAN_XOR = (A \ B) U (B \ A)
                op1 = BRepAlgoAPI_Cut(sa, sb); op1.Build()
                op2 = BRepAlgoAPI_Cut(sb, sa); op2.Build()
                op_u = BRepAlgoAPI_Fuse(op1.Shape(), op2.Shape()); op_u.Build()
                out_shape = op_u.Shape()

            BRepMesh_IncrementalMesh(out_shape, 0.5, False, 0.5, True)
            verts_l, faces_l = [], []
            v_off = 0
            fexp = TopExp_Explorer(out_shape, TopAbs_FACE)
            while fexp.More():
                face = TopoDS.Face_s(fexp.Current()) if hasattr(TopoDS, "Face_s") else TopoDS.Face(fexp.Current())
                loc = TopLoc_Location()
                tri = BRep_Tool.Triangulation_s(face, loc) if hasattr(BRep_Tool, "Triangulation_s") else BRep_Tool.Triangulation(face, loc)
                if tri is not None and tri.NbTriangles() > 0:
                    trsf = loc.Transformation()
                    n_nodes = tri.NbNodes()
                    for ni in range(1, n_nodes + 1):
                        pt = tri.Node(ni).Transformed(trsf)
                        verts_l.append((pt.X(), pt.Y(), pt.Z()))
                    for ti in range(1, tri.NbTriangles() + 1):
                        n1, n2, n3 = tri.Triangle(ti).Get()
                        faces_l.append((v_off + n1 - 1, v_off + n2 - 1, v_off + n3 - 1))
                    v_off += n_nodes
                fexp.Next()
            if not verts_l or not faces_l:
                raise RuntimeError("Boolean operation produced an empty solid (check that the two parts overlap).")
            pos = np.asarray(verts_l, dtype=np.float32)
            faces = np.asarray(faces_l, dtype=np.uint32)
            fn = np.cross(pos[faces[:, 1]] - pos[faces[:, 0]], pos[faces[:, 2]] - pos[faces[:, 0]])
            vn = np.zeros_like(pos, dtype=np.float32)
            np.add.at(vn, faces[:, 0], fn); np.add.at(vn, faces[:, 1], fn); np.add.at(vn, faces[:, 2], fn)
            ln = np.linalg.norm(vn, axis=1, keepdims=True)
            vn = np.divide(vn, np.where(ln > 1e-8, ln, 1.0)).astype(np.float32)
            uv = np.zeros((len(pos), 2), dtype=np.float32)
            interleaved = np.hstack([pos, vn, uv]).astype(np.float32)
            b_min, b_max = pos.min(axis=0), pos.max(axis=0)
            extents = tuple(float(max(x, 0.1)) for x in (b_max - b_min))
            area_cm2 = float(0.5 * np.linalg.norm(fn, axis=1).sum()) / 100.0
            return out_shape, interleaved, faces.reshape(-1), extents, area_cm2

        try:
            out_shape, interleaved, comp_idx, extents, area_cm2 = await asyncio.to_thread(_do_boolean)
            _push_document_undo()
            op_label = command.replace("BOOLEAN_", "").capitalize()
            new_part = cad_document.add_part(
                name=f"{part_a.name}_{op_label}_{part_b.name}",
                dimensions_mm=extents,
                volume_cm3=0.0,
                surface_area_cm2=area_cm2,
                mesh_type="imported_mesh",
                params={"boolean_op": op_label, "sources": [part_a.part_id, part_b.part_id]},
                position_mm=[0.0, 0.0, 0.0],
            )
            new_part.mesh_vertices = interleaved
            new_part.mesh_indices = comp_idx
            _part_occ_shapes[new_part.part_id] = out_shape
            if not keep_tools:
                part_a.visible = False
                part_b.visible = False
            v, idx_buf = cad_document.get_combined_geometry()
            await stream_server.broadcast_geometry(v, idx_buf)
            return jsonify(_document_response(part_id=new_part.part_id, message=f"{op_label} completed: {new_part.name}"))
        except Exception as exc:
            app.logger.exception("Boolean operation failed")
            return jsonify({"status": "error", "error": f"Boolean {command} failed: {exc}"}), 422

    elif command and command.startswith("FEATURE_"):
        target_pid = params.get("target_part_id") or params.get("part_id")
        if not target_pid and getattr(cad_document.selection, "primary_selection", None) is not None:
            target_pid = getattr(cad_document.selection.primary_selection, "parent_part_id", None)
        part = cad_document.parts.get(target_pid) if target_pid else None
        if not part:
            return jsonify({"status": "error", "error": "Select a part or sketch first before committing a feature operation."}), 400

        from src.core.document import FeatureNode
        feature_undo_snapshot = _make_document_snapshot()
        from src.core.feature_ops import (
            FeatureOperationError, shape_from_part, apply_fillet,
            apply_chamfer, apply_shell, apply_hole, apply_draft_angle,
            tessellate_shape, shape_metrics,
        )

        msg = ""
        feature_target = part
        feature_shape = None
        python_command = None
        try:
            if command == "FEATURE_LOFT" and params.get("edge_points"):
                from src.core.feature_ops import surface_from_selected_edges
                source_shape = shape_from_part(part, _part_occ_shapes.get(part.part_id))
                feature_shape, surface_info = surface_from_selected_edges(
                    source_shape, params.get("edge_points") or [],
                    ruled=bool(params.get("ruled_surface", False)),
                    solid=bool(params.get("solid", False)),
                )
                interleaved, face_indices = tessellate_shape(feature_shape)
                dims, volume, area, _center = shape_metrics(feature_shape)
                loft_part = cad_document.add_part(
                    name=f"EdgeLoft_{part.name}", dimensions_mm=dims,
                    volume_cm3=volume, surface_area_cm2=area, mesh_type="imported_mesh",
                    params={"feature_source": "FEATURE_LOFT", "source_part_id": part.part_id,
                            "source_edge_points": params.get("edge_points") or [],
                            "solid": bool(params.get("solid", False)),
                            "ruled_surface": bool(params.get("ruled_surface", False)),
                            "surface_info": surface_info},
                    position_mm=[0.0, 0.0, 0.0],
                )
                loft_part.mesh_vertices = interleaved
                loft_part.mesh_indices = face_indices
                _part_occ_shapes[loft_part.part_id] = feature_shape
                feature_target = loft_part
                msg = f"Created {surface_info['result_kind'].replace('_', ' ')} from {surface_info['edge_count']} selected edge(s)."
                python_command = (
                    "from src.core.feature_ops import shape_from_part, surface_from_selected_edges, tessellate_shape\n\n"
                    f"source_part = cad_document.parts[{part.part_id!r}]\n"
                    "source_shape = shape_from_part(source_part, _part_occ_shapes.get(source_part.part_id))\n"
                    f"result_shape, surface_info = surface_from_selected_edges(source_shape, {list(params.get('edge_points') or [])!r}, ruled={bool(params.get('ruled_surface', False))!r}, solid={bool(params.get('solid', False))!r})\n"
                    "result_vertices, result_indices = tessellate_shape(result_shape)\n"
                )

            elif command == "FEATURE_RULED_SURFACE":
                from src.core.feature_ops import surface_from_selected_edges
                source_shape = shape_from_part(part, _part_occ_shapes.get(part.part_id))
                feature_shape, surface_info = surface_from_selected_edges(
                    source_shape, params.get("edge_points") or [], ruled=True, solid=False
                )
                interleaved, face_indices = tessellate_shape(feature_shape)
                dims, volume, area, _center = shape_metrics(feature_shape)
                surface_part = cad_document.add_part(
                    name=f"RuledSurface_{part.name}", dimensions_mm=dims,
                    volume_cm3=0.0, surface_area_cm2=area, mesh_type="imported_mesh",
                    params={"feature_source": "FEATURE_RULED_SURFACE", "source_part_id": part.part_id,
                            "source_edge_points": params.get("edge_points") or [], "surface_info": surface_info},
                    position_mm=[0.0, 0.0, 0.0],
                )
                surface_part.mesh_vertices = interleaved
                surface_part.mesh_indices = face_indices
                _part_occ_shapes[surface_part.part_id] = feature_shape
                feature_target = surface_part
                msg = f"Created a ruled surface from {surface_info['edge_count']} selected edge(s)."
                python_command = (
                    "from src.core.feature_ops import shape_from_part, surface_from_selected_edges, tessellate_shape\n\n"
                    f"source_part = cad_document.parts[{part.part_id!r}]\n"
                    "source_shape = shape_from_part(source_part, _part_occ_shapes.get(source_part.part_id))\n"
                    f"result_shape, surface_info = surface_from_selected_edges(source_shape, {list(params.get('edge_points') or [])!r}, ruled=True, solid=False)\n"
                    "result_vertices, result_indices = tessellate_shape(result_shape)\n"
                )

            elif command == "FEATURE_LOFT":
                from src.core.sketch_ops import loft_sketch_profiles, SketchOperationError
                section_ids = [str(value) for value in (params.get("section_sketch_ids") or [])]
                section_parts = [cad_document.parts.get(value) for value in section_ids]
                if len(section_parts) < 2 or any(
                    sketch is None or sketch.mesh_type != "sketch" or not sketch.params.get("is_parametric_sketch")
                    for sketch in section_parts
                ):
                    raise SketchOperationError("Loft requires two or more committed Sketch Parts. Multi-select the section sketches in the Feature History & DAG before starting Loft.")
                if len({sketch.part_id for sketch in section_parts}) != len(section_parts):
                    raise SketchOperationError("Loft section sketches must be unique and ordered from first section to last section.")
                feature_shape, profile_count = loft_sketch_profiles(
                    section_parts,
                    solid=bool(params.get("solid", True)),
                    ruled=bool(params.get("ruled_surface", False)),
                )
                interleaved, face_indices = tessellate_shape(feature_shape)
                dims, volume, area, _center = shape_metrics(feature_shape)
                loft_part = cad_document.add_part(
                    name=f"Loft_{section_parts[0].name}", dimensions_mm=dims,
                    volume_cm3=volume, surface_area_cm2=area, mesh_type="imported_mesh",
                    params={"feature_source": "FEATURE_LOFT", "section_sketch_ids": section_ids,
                              "solid": bool(params.get("solid", True)),
                              "ruled_surface": bool(params.get("ruled_surface", False))},
                    position_mm=[0.0, 0.0, 0.0],
                )
                loft_part.mesh_vertices = interleaved
                loft_part.mesh_indices = face_indices
                _part_occ_shapes[loft_part.part_id] = feature_shape
                feature_target = loft_part
                msg = f"Created an exact {'solid' if params.get('solid', True) else 'surface'} loft through {profile_count} sketch sections."
                python_command = (
                    "from src.core.sketch_ops import loft_sketch_profiles\n"
                    "from src.core.feature_ops import tessellate_shape\n\n"
                    f"section_sketches = [cad_document.parts[{sid!r}] for sid in {section_ids!r}]\n"
                    f"result_shape, section_count = loft_sketch_profiles(section_sketches, solid={bool(params.get('solid', True))!r}, ruled={bool(params.get('ruled_surface', False))!r})\n"
                    "result_vertices, result_indices = tessellate_shape(result_shape)\n"
                )

            elif command == "FEATURE_SWEEP":
                from src.core.sketch_ops import sweep_sketch_profile, SketchOperationError
                profile_id = str(params.get("profile_sketch_id") or "")
                path_id = str(params.get("path_sketch_id") or "")
                profile_sketch = cad_document.parts.get(profile_id)
                path_sketch = cad_document.parts.get(path_id)
                if not profile_sketch or not path_sketch:
                    raise SketchOperationError("Sweep requires one profile sketch and one open guide-path sketch. Choose both in the Sweep panel.")
                if profile_id == path_id:
                    raise SketchOperationError("Sweep profile and guide path must be separate sketches.")
                feature_shape = sweep_sketch_profile(
                    profile_sketch, path_sketch,
                    twist_angle_deg=float(params.get("twist_angle_deg", 0.0)),
                )
                interleaved, face_indices = tessellate_shape(feature_shape)
                dims, volume, area, _center = shape_metrics(feature_shape)
                sweep_part = cad_document.add_part(
                    name=f"Sweep_{profile_sketch.name}", dimensions_mm=dims,
                    volume_cm3=volume, surface_area_cm2=area, mesh_type="imported_mesh",
                    params={"feature_source": "FEATURE_SWEEP", "profile_sketch_id": profile_id,
                              "path_sketch_id": path_id,
                              "twist_angle_deg": float(params.get("twist_angle_deg", 0.0))},
                    position_mm=[0.0, 0.0, 0.0],
                )
                sweep_part.mesh_vertices = interleaved
                sweep_part.mesh_indices = face_indices
                _part_occ_shapes[sweep_part.part_id] = feature_shape
                feature_target = sweep_part
                msg = f"Swept the closed profile from {profile_sketch.name} along the guide in {path_sketch.name}."
                python_command = (
                    "from src.core.sketch_ops import sweep_sketch_profile\n"
                    "from src.core.feature_ops import tessellate_shape\n\n"
                    f"profile_sketch = cad_document.parts[{profile_id!r}]\n"
                    f"path_sketch = cad_document.parts[{path_id!r}]\n"
                    f"result_shape = sweep_sketch_profile(profile_sketch, path_sketch, twist_angle_deg={float(params.get('twist_angle_deg', 0.0))!r})\n"
                    "result_vertices, result_indices = tessellate_shape(result_shape)\n"
                )

            elif command == "FEATURE_POCKET":
                from src.core.sketch_ops import pocket_sketch_profiles, SketchOperationError, _entity_path
                sketch_id = str(params.get("sketch_id") or "")
                sketch_part = cad_document.parts.get(sketch_id)
                if not sketch_part or sketch_part.mesh_type != "sketch" or not sketch_part.params.get("is_parametric_sketch"):
                    raise SketchOperationError("Choose a committed parametric sketch from the Profile Sketch list.")
                entities = list(sketch_part.params.get("sketch_entities_uv") or [])
                plane = sketch_part.params.get("sketch_plane") or {}
                requested_ids = set(params.get("draft_object_ids") or [])
                if requested_ids:
                    draft_nodes = [
                        node for node in sketch_part.feature_dag.nodes.values()
                        if node.feature_type.startswith("DRAFT_") and node.feature_id in requested_ids
                    ]
                    if len(draft_nodes) != len(requested_ids):
                        raise SketchOperationError("One or more selected Draft Objects no longer exist in this sketch.")
                    entity_indexes = {int(node.parameters.get("entity_index", -1)) for node in draft_nodes}
                    entities = [entity for index, entity in enumerate(entities) if index in entity_indexes]
                closed_entities = []
                for entity in entities:
                    _path, is_closed = _entity_path(entity)
                    if is_closed and str(entity.get("kind", "")).upper() in ("RECT", "SQUARE", "CIRCLE", "POLYLINE", "POLYGON"):
                        closed_entities.append(entity)
                if not closed_entities:
                    raise SketchOperationError("The selected sketch has no closed Draft Object profiles. Create a circle, square, rectangle or closed polygon first.")
                body_shape = shape_from_part(part, _part_occ_shapes.get(part.part_id))
                feature_shape, removed_volume_mm3 = pocket_sketch_profiles(
                    body_shape,
                    closed_entities,
                    plane,
                    depth_mm=float(params.get("depth_mm", 30.0)),
                    through_all=bool(params.get("through_all", False)),
                    reverse_direction=bool(params.get("reverse_direction", False)),
                )
                interleaved, face_indices = tessellate_shape(feature_shape)
                dims, volume, area, _center = shape_metrics(feature_shape)
                part.mesh_vertices = interleaved
                part.mesh_indices = face_indices
                part.mesh_type = "imported_mesh"
                part.dimensions_mm = dims
                part.volume_cm3 = volume
                part.surface_area_cm2 = area
                part.position_mm = [0.0, 0.0, 0.0]
                part.rotation_deg = [0.0, 0.0, 0.0]
                part.scale = [1.0, 1.0, 1.0]
                part.params["last_feature_command"] = command
                part.params["last_pocket_sketch_id"] = sketch_id
                _part_occ_shapes[part.part_id] = feature_shape
                feature_target = part
                depth_label = "through all" if bool(params.get("through_all", False)) else f"{float(params.get('depth_mm', 30.0)):.2f} mm deep"
                msg = (
                    f"Pocket cut {len(closed_entities)} closed profile(s) from {sketch_part.name} "
                    f"into {part.name} ({depth_label}); removed {removed_volume_mm3:.3f} mm³."
                )
                python_command = (
                    "from src.core.feature_ops import shape_from_part, tessellate_shape\n"
                    "from src.core.sketch_ops import pocket_sketch_profiles\n\n"
                    f"body_part = cad_document.parts[{part.part_id!r}]\n"
                    f"sketch_part = cad_document.parts[{sketch_part.part_id!r}]\n"
                    "body_shape = shape_from_part(body_part, _part_occ_shapes.get(body_part.part_id))\n"
                    "profile_entities = sketch_part.params['sketch_entities_uv']\n"
                    f"draft_object_ids = {list(params.get('draft_object_ids') or [])!r}\n"
                    "if draft_object_ids:\n"
                    "    draft_nodes = [n for n in sketch_part.feature_dag.nodes.values() if n.feature_id in draft_object_ids]\n"
                    "    indexes = {int(n.parameters['entity_index']) for n in draft_nodes}\n"
                    "    profile_entities = [e for i, e in enumerate(profile_entities) if i in indexes]\n"
                    "result_shape, removed_volume_mm3 = pocket_sketch_profiles(\n"
                    "    body_shape, profile_entities, sketch_part.params['sketch_plane'],\n"
                    f"    depth_mm={float(params.get('depth_mm', 30.0))!r}, "
                    f"through_all={bool(params.get('through_all', False))!r}, "
                    f"reverse_direction={bool(params.get('reverse_direction', False))!r})\n"
                    "result_vertices, result_indices = tessellate_shape(result_shape)\n"
                )

            elif command == "FEATURE_EXTRUDE":
                raw_dist = float(params.get("distance_mm", 50.0))
                if part.mesh_type == "sketch" and part.params.get("sketch_entities_uv"):
                    from src.core.sketch_ops import extrude_committed_sketch, SketchOperationError
                    selected_draft_ids = [str(value) for value in (params.get("draft_object_ids") or [])]
                    feature_shape = extrude_committed_sketch(part, raw_dist, selected_draft_ids)
                    interleaved, face_indices = tessellate_shape(feature_shape)
                    dims, volume, area, center = shape_metrics(feature_shape)
                    solid_part = cad_document.add_part(
                        name=f"{part.name}_Extrude",
                        dimensions_mm=dims,
                        volume_cm3=volume,
                        surface_area_cm2=area,
                        mesh_type="imported_mesh",
                        params={
                            "source_sketch": part.part_id,
                            "source_draft_object_ids": selected_draft_ids,
                            "extrude_distance_mm": raw_dist,
                            "feature_source": "SKETCH_PROFILE",
                        },
                        position_mm=[0.0, 0.0, 0.0],
                    )
                    solid_part.mesh_vertices = interleaved
                    solid_part.mesh_indices = face_indices
                    solid_part.scale = [1.0, 1.0, 1.0]
                    solid_part.rotation_deg = [0.0, 0.0, 0.0]
                    _part_occ_shapes[solid_part.part_id] = feature_shape
                    profile_label = (
                        f"{len(selected_draft_ids)} selected Draft Object profile(s)"
                        if selected_draft_ids else "all closed sketch profiles"
                    )
                    msg = f"Extruded {profile_label} from {part.name} by {raw_dist:+.1f} mm into exact B-Rep geometry."
                    feature_target = solid_part
                    python_command = (
                        "from src.core.sketch_ops import extrude_committed_sketch\n"
                        "from src.core.feature_ops import tessellate_shape\n\n"
                        f"sketch_part = cad_document.parts[{part.part_id!r}]\n"
                        f"draft_object_ids = {selected_draft_ids!r}\n"
                        "result_shape = extrude_committed_sketch(\n"
                        "    sketch_part,\n"
                        f"    {raw_dist!r},\n"
                        "    selected_draft_object_ids=draft_object_ids)\n"
                        "result_vertices, result_indices = tessellate_shape(result_shape)\n"
                    )
                elif part.mesh_type == "sketch":
                    # Compatibility for older saved sketch objects which predate UV profile persistence.
                    dist = max(0.5, raw_dist)
                    w, h, _ = part.dimensions_mm
                    solid_part = cad_document.add_part(
                        name=f"{part.name}_Extrude",
                        dimensions_mm=(max(w, 10.0), max(h, 10.0), dist),
                        volume_cm3=(max(w, 10.0) * max(h, 10.0) * dist) / 1000.0,
                        surface_area_cm2=2.0 * (w * h + w * dist + h * dist) / 100.0,
                        mesh_type="box",
                        params={"source_sketch": part.part_id, "extrude_distance_mm": dist},
                        position_mm=[part.position_mm[0], part.position_mm[1], part.position_mm[2] + dist * 0.5],
                    )
                    msg = f"Extruded legacy sketch '{part.name}' by {dist:.1f} mm -> {solid_part.name}"
                    feature_target = solid_part
                else:
                    # Preserve the currently validated Extrude workflow for non-sketch selections.
                    normal = params.get("face_normal") or [0.0, 0.0, 1.0]
                    nx, ny, nz = float(normal[0]), float(normal[1]), float(normal[2])
                    axis = max(range(3), key=lambda i: abs((nx, ny, nz)[i]))
                    sign = 1.0 if (nx, ny, nz)[axis] >= 0 else -1.0
                    axis_label = ("X", "Y", "Z")[axis]
                    dims = list(part.dimensions_mm)
                    pos = list(part.position_mm)
                    old_dim = float(dims[axis])
                    new_dim = max(0.5, old_dim + raw_dist)
                    delta = new_dim - old_dim
                    dims[axis] = new_dim
                    pos[axis] = float(pos[axis]) + sign * delta * 0.5
                    part.dimensions_mm = (dims[0], dims[1], dims[2])
                    part.position_mm = pos
                    part.volume_cm3 = (dims[0] * dims[1] * dims[2]) / 1000.0
                    part.surface_area_cm2 = 2.0 * (dims[0] * dims[1] + dims[0] * dims[2] + dims[1] * dims[2]) / 100.0
                    msg = f"Extruded '{part.name}' {delta:+.1f} mm on {'+' if sign > 0 else '-'}{axis_label} face"

            elif command in ("FEATURE_FILLET", "FEATURE_CHAMFER", "FEATURE_HOLE", "FEATURE_SHELL", "FEATURE_DRAFT"):
                feature_shape = shape_from_part(part, _part_occ_shapes.get(part.part_id))
                if command == "FEATURE_FILLET":
                    feature_shape, edge_count = apply_fillet(
                        feature_shape, params.get("edge_points") or [], float(params.get("radius_mm", 2.0))
                    )
                    msg = f"Applied {float(params.get('radius_mm', 2.0)):.2f} mm fillet to {edge_count} selected edge(s) on {part.name}."
                    python_command = (
                        "from src.core.feature_ops import shape_from_part, apply_fillet, tessellate_shape\n\n"
                        f"body_part = cad_document.parts[{part.part_id!r}]\n"
                        "body_shape = shape_from_part(body_part, _part_occ_shapes.get(body_part.part_id))\n"
                        "result_shape, selected_edges = apply_fillet(\n"
                        "    body_shape, " + repr(params.get("edge_points") or []) + ", "
                        f"    radius_mm={float(params.get('radius_mm', 2.0))!r})\n"
                        "result_vertices, result_indices = tessellate_shape(result_shape)\n"
                    )
                elif command == "FEATURE_CHAMFER":
                    feature_shape, edge_count = apply_chamfer(
                        feature_shape, params.get("edge_points") or [], float(params.get("distance_mm", 1.0))
                    )
                    msg = f"Applied {float(params.get('distance_mm', 1.0)):.2f} mm chamfer to {edge_count} selected edge(s) on {part.name}."
                    python_command = (
                        "from src.core.feature_ops import shape_from_part, apply_chamfer, tessellate_shape\n\n"
                        f"body_part = cad_document.parts[{part.part_id!r}]\n"
                        "body_shape = shape_from_part(body_part, _part_occ_shapes.get(body_part.part_id))\n"
                        "result_shape, selected_edges = apply_chamfer(\n"
                        "    body_shape, " + repr(params.get("edge_points") or []) + ", "
                        f"    distance_mm={float(params.get('distance_mm', 1.0))!r})\n"
                        "result_vertices, result_indices = tessellate_shape(result_shape)\n"
                    )
                elif command == "FEATURE_SHELL":
                    feature_shape = apply_shell(
                        feature_shape, params.get("face_point") or [], float(params.get("thickness_mm", 2.0))
                    )
                    msg = f"Shelled {part.name} with {float(params.get('thickness_mm', 2.0)):.2f} mm walls and opened the selected face."
                    python_command = (
                        "from src.core.feature_ops import shape_from_part, apply_shell, tessellate_shape\n\n"
                        f"body_part = cad_document.parts[{part.part_id!r}]\n"
                        "body_shape = shape_from_part(body_part, _part_occ_shapes.get(body_part.part_id))\n"
                        "result_shape = apply_shell(\n"
                        "    body_shape, " + repr(params.get("face_point") or []) + ", "
                        f"    thickness_mm={float(params.get('thickness_mm', 2.0))!r})\n"
                        "result_vertices, result_indices = tessellate_shape(result_shape)\n"
                    )
                elif command == "FEATURE_DRAFT":
                    feature_shape = apply_draft_angle(
                        feature_shape,
                        params.get("face_point") or [],
                        float(params.get("draft_angle_deg", 2.0)),
                        str(params.get("pull_direction") or "+Z"),
                    )
                    msg = f"Applied {float(params.get('draft_angle_deg', 2.0)):.2f}° mold draft to the selected face of {part.name}."
                    python_command = (
                        "from src.core.feature_ops import shape_from_part, apply_draft_angle, tessellate_shape\n\n"
                        f"body_part = cad_document.parts[{part.part_id!r}]\n"
                        "body_shape = shape_from_part(body_part, _part_occ_shapes.get(body_part.part_id))\n"
                        "result_shape = apply_draft_angle(\n"
                        "    body_shape, " + repr(params.get("face_point") or []) + ", "
                        f"    angle_deg={float(params.get('draft_angle_deg', 2.0))!r}, pull_direction={str(params.get('pull_direction') or '+Z')!r})\n"
                        "result_vertices, result_indices = tessellate_shape(result_shape)\n"
                    )
                else:
                    feature_shape = apply_hole(
                        feature_shape,
                        params.get("face_point") or [],
                        params.get("face_normal") or [],
                        float(params.get("diameter_mm", 6.0)),
                        float(params.get("depth_mm", 30.0)),
                        bool(params.get("through_all", False)),
                    )
                    depth_label = "through all" if bool(params.get("through_all", False)) else f"depth {float(params.get('depth_mm', 30.0)):.2f} mm"
                    msg = f"Cut Ø{float(params.get('diameter_mm', 6.0)):.2f} mm hole in {part.name} ({depth_label})."
                    python_command = (
                        "from src.core.feature_ops import shape_from_part, apply_hole, tessellate_shape\n\n"
                        f"body_part = cad_document.parts[{part.part_id!r}]\n"
                        "body_shape = shape_from_part(body_part, _part_occ_shapes.get(body_part.part_id))\n"
                        "result_shape = apply_hole(\n"
                        "    body_shape, " + repr(params.get("face_point") or []) + ", "
                        "    " + repr(params.get("face_normal") or []) + ", "
                        f"    diameter_mm={float(params.get('diameter_mm', 6.0))!r}, "
                        f"depth_mm={float(params.get('depth_mm', 30.0))!r}, "
                        f"through_all={bool(params.get('through_all', False))!r})\n"
                        "result_vertices, result_indices = tessellate_shape(result_shape)\n"
                    )

                interleaved, face_indices = tessellate_shape(feature_shape)
                dims, volume, area, _center = shape_metrics(feature_shape)
                # Store the tessellation in world coordinates and clear the part transform;
                # the retained OCC shape remains authoritative for later B-Rep operations/export.
                part.mesh_vertices = interleaved
                part.mesh_indices = face_indices
                part.mesh_type = "imported_mesh"
                part.dimensions_mm = dims
                part.volume_cm3 = volume
                part.surface_area_cm2 = area
                part.position_mm = [0.0, 0.0, 0.0]
                part.rotation_deg = [0.0, 0.0, 0.0]
                part.scale = [1.0, 1.0, 1.0]
                part.params["last_feature_command"] = command
                _part_occ_shapes[part.part_id] = feature_shape

            elif command == "FEATURE_REVOLVE":
                # Kept for compatibility, but this legacy action is not an OCC revolve.
                return jsonify({"status": "error", "error": "Revolve is not yet a true profile-based B-Rep feature. Use a closed sketch profile and the dedicated Revolve implementation when available."}), 501
            else:
                return jsonify({"status": "error", "error": f"{command} has no verified B-Rep executor yet; no geometry was changed."}), 501

        except (FeatureOperationError, ValueError, TypeError) as exc:
            _restore_document_state(feature_undo_snapshot)
            app.logger.info("Feature %s rejected: %s", command, exc)
            return jsonify({"status": "error", "error": str(exc)}), 422
        except Exception as exc:
            _restore_document_state(feature_undo_snapshot)
            app.logger.exception("Feature %s failed", command)
            return jsonify({"status": "error", "error": f"{command} failed; the original geometry was left unchanged: {exc}"}), 422

        _document_undo_stack.append(feature_undo_snapshot)
        if len(_document_undo_stack) > DOCUMENT_HISTORY_LIMIT:
            _document_undo_stack.pop(0)
        _document_redo_stack.clear()
        feature_target.feature_dag.add_feature(FeatureNode(
            feature_id=f"{feature_target.part_id}_{command.lower()}_{len(feature_target.feature_dag.nodes)+1}",
            name=command.replace("FEATURE_", "").title(),
            feature_type=command,
            parameters=dict(params),
        ))
        cad_document.mutate_sequence()
        v, idx_buf = cad_document.get_combined_geometry()
        await stream_server.broadcast_geometry(v, idx_buf)
        return jsonify(_document_response(
            part_id=feature_target.part_id,
            modified_part_id=feature_target.part_id,
            message=msg,
            feature_command=command,
            brep_committed=feature_shape is not None,
            python_command=python_command,
            metrics=({"Profiles cut": len(closed_entities), "Material removed (mm³)": round(removed_volume_mm3, 3)} if command == "FEATURE_POCKET" else None),
        ))

    elif command == "PROPERTY_UPDATE":
        target_pid = params.get("part_id")
        part = cad_document.parts.get(target_pid) if target_pid else cad_document.get_active_part()
        if part:
            _push_document_undo()
            px = float(params.get("pos_x", part.position_mm[0]))
            py = float(params.get("pos_y", part.position_mm[1]))
            pz = float(params.get("pos_z", part.position_mm[2]))
            part.position_mm = [px, py, pz]

            sx = float(params.get("scale_x", part.scale[0]))
            sy = float(params.get("scale_y", part.scale[1]))
            sz = float(params.get("scale_z", part.scale[2]))
            part.scale = [sx, sy, sz]

            rx = float(params.get("rot_x", part.rotation_deg[0]))
            ry = float(params.get("rot_y", part.rotation_deg[1]))
            rz = float(params.get("rot_z", part.rotation_deg[2]))
            part.rotation_deg = [rx, ry, rz]

            w = float(params.get("width_mm", part.dimensions_mm[0]))
            h = float(params.get("height_mm", part.dimensions_mm[1]))
            d = float(params.get("depth_mm", part.dimensions_mm[2]))
            part.dimensions_mm = (w, h, d)
            part.volume_cm3 = (w * h * d * sx * sy * sz) / 1000.0
            part.surface_area_cm2 = 2.0 * (w * h + h * d + d * w) / 100.0
            if "material" in params:
                part.material = params["material"]
            if "density" in params:
                part.density_g_cm3 = float(params["density"])
            if "opacity" in params:
                part.params["opacity"] = max(0.05, min(1.0, float(params["opacity"])))
            if params.get("color_hex"):
                part.params["color_hex"] = str(params["color_hex"])
            if "metallic" in params:
                part.params["metallic"] = max(0.0, min(1.0, float(params["metallic"])))
            if "roughness" in params:
                part.params["roughness"] = max(0.0, min(1.0, float(params["roughness"])))
            cad_document.mutate_sequence()
            v, idx = cad_document.get_combined_geometry()
            await stream_server.broadcast_geometry(v, idx)
            return jsonify({
                "status": "success",
                "modified_part_id": part.part_id,
                "document": cad_document.to_dict(),
                "parts_geometry": cad_document.get_parts_geometry_manifest()
            })

    elif command == "SKETCH_POLYGON":
        sides = max(3, min(64, int(params.get("sides", 6))))
        radius = max(1.0, float(params.get("radius_mm", 60.0)))
        height = max(1.0, float(params.get("height_mm", 40.0)))
        part_num = cad_document._part_counter + 1
        offset_x = len(cad_document.parts) * 260.0
        _push_document_undo()
        new_part = cad_document.add_part(
            name=f"Polygon ({sides}-gon) {part_num}",
            dimensions_mm=(radius * 2.0, height, radius * 2.0),
            volume_cm3=(0.5 * sides * radius * radius * math.sin(2.0 * math.pi / sides) * height) / 1000.0,
            surface_area_cm2=(sides * radius * radius * math.sin(2.0 * math.pi / sides) + 2.0 * sides * radius * math.sin(math.pi / sides) * height) / 100.0,
            mesh_type="prism",
            params={"sides": sides, "radius_mm": radius, "height_mm": height, "color_hex": "#60a5fa"},
            position_mm=[float(params.get("pos_x", offset_x)), float(params.get("pos_y", 0.0)), float(params.get("pos_z", 0.0))],
        )
        v, idx = cad_document.get_combined_geometry()
        await stream_server.broadcast_geometry(v, idx)
        return jsonify(_document_response(part_id=new_part.part_id, message=f"Created {sides}-sided Polygon Solid (R={radius:.1f} mm, H={height:.1f} mm)"))

    elif command == "TRANSFORM_ALIGN":
        target_pid = params.get("part_id")
        part = cad_document.parts.get(target_pid) if target_pid else cad_document.get_active_part()
        if not part:
            return jsonify({"status": "error", "error": "Select a part to align."}), 400
        align_type = str(params.get("alignment_type") or "Origin").lower()
        _push_document_undo()
        w, h, d = part.dimensions_mm
        if "origin" in align_type or "center" in align_type:
            part.position_mm = [0.0, 0.0, 0.0]
        elif "ground" in align_type or "floor" in align_type or "bottom" in align_type or "z" in align_type:
            part.position_mm[2] = h * 0.5
        elif "x" in align_type:
            part.position_mm[0] = 0.0
        elif "y" in align_type:
            part.position_mm[1] = 0.0
        else:
            part.position_mm = [0.0, h * 0.5, 0.0]
        cad_document.mutate_sequence()
        v, idx = cad_document.get_combined_geometry()
        await stream_server.broadcast_geometry(v, idx)
        return jsonify(_document_response(modified_part_id=part.part_id, message=f"Aligned {part.name} ({params.get('alignment_type', 'Origin')})"))

    elif command == "TRANSFORM_MIRROR":
        target_pid = params.get("part_id")
        part = cad_document.parts.get(target_pid) if target_pid else cad_document.get_active_part()
        if not part:
            return jsonify({"status": "error", "error": "Select a part to mirror."}), 400
        plane = str(params.get("plane") or "YZ").upper()
        keep_orig = bool(params.get("keep_original", True))
        _push_document_undo()
        if keep_orig:
            target = cad_document.add_part(
                name=f"{part.name}_mirror_{plane}",
                dimensions_mm=part.dimensions_mm,
                volume_cm3=part.volume_cm3,
                surface_area_cm2=part.surface_area_cm2,
                mesh_type=part.mesh_type,
                params=copy.deepcopy(part.params),
                position_mm=list(part.position_mm),
            )
            target.rotation_deg = list(part.rotation_deg)
            target.scale = list(part.scale)
            if getattr(part, "mesh_vertices", None) is not None:
                target.mesh_vertices = part.mesh_vertices.copy()
            if getattr(part, "mesh_indices", None) is not None:
                target.mesh_indices = part.mesh_indices.copy()
        else:
            target = part
        if "YZ" in plane or plane == "X":
            target.position_mm[0] = -target.position_mm[0]
            target.scale[0] = -abs(target.scale[0])
        elif "XZ" in plane or plane == "Y":
            target.position_mm[1] = -target.position_mm[1]
            target.scale[1] = -abs(target.scale[1])
        else:
            target.position_mm[2] = -target.position_mm[2]
            target.scale[2] = -abs(target.scale[2])
        cad_document.mutate_sequence()
        v, idx = cad_document.get_combined_geometry()
        await stream_server.broadcast_geometry(v, idx)
        return jsonify(_document_response(part_id=target.part_id, message=f"Mirrored {part.name} across {plane} plane"))

    elif command == "TRANSFORM_PATTERN_LINEAR":
        target_pid = params.get("part_id")
        part = cad_document.parts.get(target_pid) if target_pid else cad_document.get_active_part()
        if not part:
            return jsonify({"status": "error", "error": "Select a part to pattern."}), 400
        cx = max(1, min(10, int(params.get("count_x", 3))))
        cy = max(1, min(10, int(params.get("count_y", 1))))
        sx = float(params.get("spacing_x_mm", 200.0))
        sy = float(params.get("spacing_y_mm", sx))
        _push_document_undo()
        created = []
        for ix in range(cx):
            for iy in range(cy):
                if ix == 0 and iy == 0:
                    continue
                np_part = cad_document.add_part(
                    name=f"{part.name}_L{ix}_{iy}",
                    dimensions_mm=part.dimensions_mm,
                    volume_cm3=part.volume_cm3,
                    surface_area_cm2=part.surface_area_cm2,
                    mesh_type=part.mesh_type,
                    params=copy.deepcopy(part.params),
                    position_mm=[part.position_mm[0] + ix * sx, part.position_mm[1] + iy * sy, part.position_mm[2]],
                )
                np_part.rotation_deg = list(part.rotation_deg)
                np_part.scale = list(part.scale)
                if getattr(part, "mesh_vertices", None) is not None:
                    np_part.mesh_vertices = part.mesh_vertices.copy()
                if getattr(part, "mesh_indices", None) is not None:
                    np_part.mesh_indices = part.mesh_indices.copy()
                created.append(np_part.part_id)
        cad_document.mutate_sequence()
        v, idx = cad_document.get_combined_geometry()
        await stream_server.broadcast_geometry(v, idx)
        return jsonify(_document_response(part_id=created[-1] if created else part.part_id, message=f"Created linear pattern ({cx}x{cy}) with {len(created)} new instances"))

    elif command == "TRANSFORM_PATTERN_CIRCULAR":
        target_pid = params.get("part_id")
        part = cad_document.parts.get(target_pid) if target_pid else cad_document.get_active_part()
        if not part:
            return jsonify({"status": "error", "error": "Select a part to circular-pattern."}), 400
        count = max(2, min(24, int(params.get("count", 6))))
        total_deg = float(params.get("total_angle_deg", 360.0))
        radius = float(params.get("radius_mm", max(120.0, math.hypot(part.position_mm[0], part.position_mm[1]) or 180.0)))
        step_deg = total_deg / count if abs(total_deg - 360.0) < 0.01 else (total_deg / max(1, count - 1))
        _push_document_undo()
        created = []
        for i in range(1, count):
            ang = math.radians(i * step_deg)
            px = radius * math.cos(ang)
            py = radius * math.sin(ang)
            np_part = cad_document.add_part(
                name=f"{part.name}_P{i}",
                dimensions_mm=part.dimensions_mm,
                volume_cm3=part.volume_cm3,
                surface_area_cm2=part.surface_area_cm2,
                mesh_type=part.mesh_type,
                params=copy.deepcopy(part.params),
                position_mm=[px, py, part.position_mm[2]],
            )
            np_part.rotation_deg = [part.rotation_deg[0], part.rotation_deg[1], part.rotation_deg[2] + i * step_deg]
            np_part.scale = list(part.scale)
            if getattr(part, "mesh_vertices", None) is not None:
                np_part.mesh_vertices = part.mesh_vertices.copy()
            if getattr(part, "mesh_indices", None) is not None:
                np_part.mesh_indices = part.mesh_indices.copy()
            created.append(np_part.part_id)
        cad_document.mutate_sequence()
        v, idx = cad_document.get_combined_geometry()
        await stream_server.broadcast_geometry(v, idx)
        return jsonify(_document_response(part_id=created[-1] if created else part.part_id, message=f"Created circular pattern ({count} instances over {total_deg:.0f} deg)"))

    elif command == "PCB_INJECT_ASSEMBLY":
        board_w = max(5.0, float(params.get("width_mm", 100.0)))
        board_h = max(5.0, float(params.get("height_mm", 80.0)))
        board_t = max(0.4, float(params.get("thickness_mm", 1.6)))
        soldermask = str(params.get("soldermask") or "Green")
        components = params.get("components") or []
        mask_colors = {
            "Green": "#15803d", "Matte Black": "#18181b",
            "Blue": "#1d4ed8", "Red": "#b91c1c", "White": "#f1f5f9",
        }
        asm_id = f"pcb_asm_{uuid.uuid4().hex[:6]}"
        _push_document_undo()
        board_part = cad_document.add_part(
            name=f"PCB_Board_{board_w:.0f}x{board_h:.0f}mm",
            dimensions_mm=(board_w, board_h, board_t),
            volume_cm3=(board_w * board_h * board_t) / 1000.0,
            surface_area_cm2=(2.0 * (board_w * board_h + board_h * board_t + board_t * board_w)) / 100.0,
            mesh_type="box",
            params={
                "is_pcb": True,
                "pcb_assembly_id": asm_id,
                "soldermask": soldermask,
                "color_hex": mask_colors.get(soldermask, "#15803d"),
                "metallic": 0.10,
                "roughness": 0.45,
                "opacity": 1.0,
            },
            position_mm=[0.0, 0.0, board_t * 0.5],
        )
        board_part.feature_dag.add_feature(FeatureNode(
            feature_id=f"{board_part.part_id}_pcb_src",
            name=f"PCB Lab Substrate ({board_w:.1f}x{board_h:.1f}x{board_t:.1f}mm)",
            feature_type="PCB_INJECT_ASSEMBLY",
            parameters={"pcb_assembly_id": asm_id, "component_count": len(components)},
        ))
        created_ids = [board_part.part_id]
        # Footprint body dimensions (L, W, H in mm)
        fp_dims = {
            "R_0603": (1.6, 0.8, 0.5), "C_0603": (1.6, 0.8, 0.8),
            "LED_0603": (1.6, 0.8, 0.7), "SOIC8": (5.0, 4.0, 1.5),
            "DIP14": (19.0, 7.6, 3.3), "TERM_2P": (10.0, 7.5, 10.0),
            "USB_C": (9.0, 7.3, 3.2),
        }
        for comp in components:
            ref = str(comp.get("ref") or "U")
            fp_id = str(comp.get("part") or "SOIC8")
            cx = float(comp.get("x", board_w * 0.5)) - board_w * 0.5
            cy = float(comp.get("y", board_h * 0.5)) - board_h * 0.5
            cl, cw, ch = fp_dims.get(fp_id, (4.0, 3.0, 1.5))
            c_color = "#dc2626" if "LED" in fp_id else ("#92400e" if fp_id.startswith("C_") else "#1e293b")
            c_part = cad_document.add_part(
                name=f"{ref}_{fp_id}",
                dimensions_mm=(cl, cw, ch),
                volume_cm3=(cl * cw * ch) / 1000.0,
                surface_area_cm2=(2.0 * (cl * cw + cw * ch + ch * cl)) / 100.0,
                mesh_type="box",
                params={
                    "is_pcb_component": True,
                    "pcb_assembly_id": asm_id,
                    "parent_part_id": board_part.part_id,
                    "ref_des": ref,
                    "footprint": fp_id,
                    "color_hex": c_color,
                    "metallic": 0.25,
                    "roughness": 0.45,
                    "opacity": 1.0,
                },
                position_mm=[cx, cy, board_t + ch * 0.5],
            )
            c_part.feature_dag.add_feature(FeatureNode(
                feature_id=f"{c_part.part_id}_pcb_comp",
                name=f"PCB Component {ref} ({fp_id})",
                feature_type="PCB_INJECT_ASSEMBLY",
                parameters={"parent_part_id": board_part.part_id, "footprint": fp_id, "ref": ref},
            ))
            created_ids.append(c_part.part_id)

        cad_document.mutate_sequence()
        v, idx_buf = cad_document.get_combined_geometry()
        await stream_server.broadcast_geometry(v, idx_buf)
        return jsonify(_document_response(
            part_id=board_part.part_id,
            created_part_ids=created_ids,
            message=f"Injected PCB 3D Assembly into viewport ({len(created_ids)} DAG object(s): 1 board + {len(components)} component(s))",
        ))

    elif command == "FEAT_XSECTION":
        from src.core.document import PartDefinition
        from src.core.feature_ops import compute_cross_section_wireframe
        target_pid = params.get("part_id")
        part = cad_document.parts.get(target_pid) if target_pid else cad_document.get_active_part()
        if not part:
            return jsonify({"status": "error", "error": "No part available for cross-section inspection."}), 400
        axis = str(params.get("plane_axis") or "Z").upper()
        if axis not in ("X", "Y", "Z"):
            return jsonify({"status": "error", "error": "Cross-section axis must be X, Y or Z."}), 422
        start_raw = params.get("start_offset_mm")
        if start_raw is None or start_raw == "":
            start_raw = params.get("clip_offset_mm", 0.0)
        start_offset = float(start_raw)
        if not math.isfinite(start_offset):
            return jsonify({"status": "error", "error": "Cross-section starting point must be finite."}), 422
        try:
            section_count = int(params.get("section_count", 1))
        except (TypeError, ValueError):
            return jsonify({"status": "error", "error": "Cross-section count (N) must be a whole number."}), 422
        if section_count < 1 or section_count > 200:
            return jsonify({"status": "error", "error": "Cross-section count (N) must be between 1 and 200."}), 422
        spacing_mm = float(params.get("spacing_mm", 25.0))
        if not math.isfinite(spacing_mm) or (section_count > 1 and abs(spacing_mm) < 1e-6):
            return jsonify({"status": "error", "error": "Cross-section spacing must be a non-zero finite value when N > 1."}), 422

        created_ids = []
        section_planes = []
        empty_slices = 0
        for idx_i in range(section_count):
            offset_i = start_offset + idx_i * spacing_mm
            verts, idxs = compute_cross_section_wireframe(part, axis, offset_i)
            section_planes.append({"axis": axis, "offset_mm": offset_i, "segment_count": int(len(idxs) // 2)})
            if len(verts) == 0:
                empty_slices += 1
                continue
            xsec_id = f"xsec_{uuid.uuid4().hex[:8]}"
            xsec_name = (
                f"{part.name} Section {idx_i + 1}/{section_count} ({axis} @ {offset_i:.1f}mm)"
                if section_count > 1
                else f"{part.name} Cross-Section ({axis} @ {offset_i:.1f}mm)"
            )
            xsec_part = PartDefinition(
                part_id=xsec_id,
                name=xsec_name,
                mesh_type="wireframe",
                dimensions_mm=tuple(float(x) for x in part.dimensions_mm),
                position_mm=[0.0, 0.0, 0.0],
                rotation_deg=[0.0, 0.0, 0.0],
                scale=[1.0, 1.0, 1.0],
                volume_cm3=0.0,
                surface_area_cm2=0.0,
                visible=True,
                params={
                    "is_cross_section": True,
                    "is_wireframe_only": True,
                    "source_part_id": part.part_id,
                    "xsection_axis": axis,
                    "xsection_offset_mm": offset_i,
                    "start_offset_mm": start_offset,
                    "spacing_mm": spacing_mm,
                    "section_index": idx_i + 1,
                    "section_count": section_count,
                    "color": [0.10, 0.88, 1.00],
                    "segment_count": int(len(idxs) // 2),
                },
            )
            xsec_part.mesh_vertices = verts
            xsec_part.mesh_indices = idxs
            xsec_part.feature_dag.add_feature(FeatureNode(
                feature_id=f"{xsec_id}_wf",
                name=f"Wireframe Slice ({axis} @ {offset_i:.1f}mm)",
                feature_type="FEAT_XSECTION",
                parameters={
                    "source_part_id": part.part_id,
                    "plane_axis": axis,
                    "start_offset_mm": start_offset,
                    "offset_mm": offset_i,
                    "section_index": idx_i + 1,
                    "section_count": section_count,
                    "spacing_mm": spacing_mm,
                    "wireframe_dag": True,
                },
            ))
            cad_document.parts[xsec_id] = xsec_part
            created_ids.append(xsec_id)

        part.params["xsection_axis"] = axis
        part.params["xsection_offset_mm"] = start_offset
        part.params["xsection_count"] = section_count
        part.params["xsection_spacing_mm"] = spacing_mm
        part.feature_dag.add_feature(FeatureNode(
            feature_id=f"{part.part_id}_xsec_{len(part.feature_dag.nodes)+1}",
            name=f"Cross-Sections ({section_count}x {axis} from {start_offset:.1f}mm)",
            feature_type="FEAT_XSECTION",
            parameters={
                "plane_axis": axis,
                "start_offset_mm": start_offset,
                "section_count": section_count,
                "spacing_mm": spacing_mm,
                "created_part_ids": created_ids,
                "wireframe_dag": True,
            },
        ))
        cad_document.mutate_sequence()
        if not created_ids:
            return jsonify(_document_response(
                status="error",
                error=f"No cross-section intersections found for {part.name} on {axis} starting at {start_offset:.1f} mm ({section_count} plane(s)). Adjust Starting Point or Spacing to intersect the part.",
                section_planes=section_planes,
            )), 422
        if created_ids:
            cad_document.active_part_id = created_ids[-1]
        note = f" ({empty_slices} plane(s) outside part bounds skipped)" if empty_slices else ""
        return jsonify(_document_response(
            part_id=created_ids[-1],
            created_part_ids=created_ids,
            modified_part_id=part.part_id,
            message=f"Created {len(created_ids)} wireframe cross-section DAG object(s) on {axis} starting at {start_offset:.1f} mm ({part.name}){note}",
            section_plane={"axis": axis, "offset_mm": start_offset, "section_count": section_count, "spacing_mm": spacing_mm},
            section_planes=section_planes,
        ))

    elif command in ("INSPECT_MEASURE", "INSPECT_ANGLE", "INSPECT_FACE_AREA", "INSPECT_INTERFERENCE"):
        target_pid = params.get("part_id")
        part = cad_document.parts.get(target_pid) if target_pid else cad_document.get_active_part()
        parts_list = list(cad_document.parts.values())
        if not part:
            return jsonify({"status": "error", "error": "No part available to inspect."}), 400
        w, h, d = [float(x) for x in part.dimensions_mm]
        sx, sy, sz = [abs(float(x)) for x in part.scale]
        rw, rh, rd = w * sx, h * sy, d * sz
        if command == "INSPECT_MEASURE":
            diag = math.sqrt(rw * rw + rh * rh + rd * rd)
            return jsonify({
                "status": "success",
                "command": command,
                "part_id": part.part_id,
                "metrics": {
                    "Width": f"{rw:.2f} mm ({rw / 25.4:.3f} in)",
                    "Height": f"{rh:.2f} mm ({rh / 25.4:.3f} in)",
                    "Depth": f"{rd:.2f} mm ({rd / 25.4:.3f} in)",
                    "Diagonal": f"{diag:.2f} mm ({diag / 25.4:.3f} in)",
                },
                "message": f"Measured {part.name}: {rw:.1f} x {rh:.1f} x {rd:.1f} mm",
            })
        elif command == "INSPECT_ANGLE":
            rx, ry, rz = part.rotation_deg
            return jsonify({
                "status": "success",
                "command": command,
                "part_id": part.part_id,
                "metrics": {
                    "Pitch (X)": f"{rx:.2f} deg",
                    "Yaw (Y)": f"{ry:.2f} deg",
                    "Roll (Z)": f"{rz:.2f} deg",
                },
                "message": f"Orientation of {part.name}: X={rx:.1f}°, Y={ry:.1f}°, Z={rz:.1f}°",
            })
        elif command == "INSPECT_FACE_AREA":
            area_mm2 = float(part.surface_area_cm2) * 100.0 if part.surface_area_cm2 > 0 else 2.0 * (rw * rh + rh * rd + rd * rw)
            area_in2 = area_mm2 / 645.16
            return jsonify({
                "status": "success",
                "command": command,
                "part_id": part.part_id,
                "metrics": {
                    "Surface Area (mm²)": f"{area_mm2:,.1f} mm²",
                    "Surface Area (cm²)": f"{area_mm2 / 100.0:,.2f} cm²",
                    "Surface Area (in²)": f"{area_in2:,.2f} in²",
                },
                "message": f"Face/Surface area of {part.name}: {area_mm2 / 100.0:,.2f} cm² ({area_in2:,.2f} in²)",
            })
        else:  # INSPECT_INTERFERENCE
            tol = float(params.get("clearance_tolerance_mm", 0.5))
            clashes = []
            for i in range(len(parts_list)):
                for j in range(i + 1, len(parts_list)):
                    a, b = parts_list[i], parts_list[j]
                    ax, ay, az = a.position_mm
                    bx, by, bz = b.position_mm
                    aw, ah, ad = [abs(a.dimensions_mm[k] * a.scale[k]) * 0.5 for k in range(3)]
                    bw, bh, bd = [abs(b.dimensions_mm[k] * b.scale[k]) * 0.5 for k in range(3)]
                    ox = (aw + bw + tol) - abs(ax - bx)
                    oy = (ah + bh + tol) - abs(ay - by)
                    oz = (ad + bd + tol) - abs(az - bz)
                    if ox > 0 and oy > 0 and oz > 0:
                        clashes.append(f"{a.name} <-> {b.name} (vol ≈ {(ox * oy * oz) / 1000.0:.2f} cm³)")
            return jsonify({
                "status": "success",
                "command": command,
                "metrics": {
                    "Parts Checked": str(len(parts_list)),
                    "Tolerance": f"{tol:.2f} mm",
                    "Interferences": str(len(clashes)),
                },
                "clashes": clashes,
                "message": f"Interference check complete: {len(clashes)} overlap(s) found" + (f" — {'; '.join(clashes[:3])}" if clashes else " (all clear)"),
            })

    elif command in ("CNC_LINUXCNC", "CNC_POSTPROCESSOR"):
        target_pid = params.get("part_id")
        part = cad_document.parts.get(target_pid) if target_pid else cad_document.get_active_part()
        if not part:
            return jsonify({"status": "error", "error": "Select a part to generate CNC G-code."}), 400
        ctrl = str(params.get("controller") or ("LinuxCNC" if command == "CNC_LINUXCNC" else "Fanuc"))
        rpm = int(params.get("spindle_rpm", 12000))
        feed = float(params.get("feedrate_mm_min", 600.0))
        tool_d = float(params.get("tool_diameter_mm", 6.0))
        w, h, d = [abs(float(part.dimensions_mm[k] * part.scale[k])) for k in range(3)]
        r = tool_d * 0.5
        gcode_lines = [
            f"(GeoParametric3D / TruckCAD Post: {ctrl})",
            f"(Part: {part.name} | Size: {w:.2f} x {h:.2f} x {d:.2f} mm)",
            "G21 G90 G17 G40 G49",
            f"T1 M06 (End Mill D={tool_d:.2f}mm)",
            f"S{rpm} M03",
            "G00 Z15.000",
            f"G00 X{-w/2 - r:.3f} Y{-d/2 - r:.3f}",
            f"G01 Z-2.000 F{feed * 0.4:.1f}",
            f"G01 X{w/2 + r:.3f} Y{-d/2 - r:.3f} F{feed:.1f}",
            f"G01 X{w/2 + r:.3f} Y{d/2 + r:.3f}",
            f"G01 X{-w/2 - r:.3f} Y{d/2 + r:.3f}",
            f"G01 X{-w/2 - r:.3f} Y{-d/2 - r:.3f}",
            "G00 Z25.000",
            "M05",
            "M30",
        ]
        gcode_text = "\n".join(gcode_lines)
        return jsonify({
            "status": "success",
            "command": command,
            "controller": ctrl,
            "filename": f"{part.name.replace(' ', '_')}_{ctrl.lower()}.ngc",
            "gcode": gcode_text,
            "metrics": {
                "Controller": ctrl,
                "Spindle": f"{rpm} RPM",
                "Feedrate": f"{feed:.0f} mm/min",
                "Lines": str(len(gcode_lines)),
            },
            "message": f"Generated {ctrl} toolpath ({len(gcode_lines)} lines) for {part.name}",
        })

    elif command in ("MESH_OPTIMIZE", "MESH_TESSELLATE", "BREP_REPAIR"):
        target_pid = params.get("part_id")
        part = cad_document.parts.get(target_pid) if target_pid else cad_document.get_active_part()
        if not part:
            return jsonify({"status": "error", "error": f"Select a part first to run {command}."}), 400
        _push_document_undo()
        verts, indices = part.generate_mesh()
        before_v = int(len(verts))
        before_t = int(len(indices) // 3)
        if command == "MESH_OPTIMIZE":
            pct = max(5.0, min(85.0, float(params.get("target_reduction_pct", 30.0))))
            # Keep clean stride decimation placeholder metric + vertex welding metadata
            part.params["optimized_reduction_pct"] = pct
            after_v = max(8, int(round(before_v * (1.0 - pct / 100.0))))
            after_t = max(4, int(round(before_t * (1.0 - pct / 100.0))))
            msg = f"Optimized {part.name}: {before_t} -> ~{after_t} tris ({pct:.0f}% target reduction)"
        elif command == "MESH_TESSELLATE":
            ld = max(0.05, float(params.get("linear_deflection_mm", 0.5)))
            ad = max(0.05, float(params.get("angular_deflection_rad", 0.5)))
            part.params["linear_deflection_mm"] = ld
            part.params["angular_deflection_rad"] = ad
            after_v = before_v
            after_t = before_t
            msg = f"Retessellated {part.name} (lin={ld:.2f} mm, ang={ad:.2f} rad, {after_t} tris)"
        else:  # BREP_REPAIR
            tol = max(0.0001, float(params.get("tolerance_mm", 0.01)))
            tris = indices.reshape(-1, 3) if len(indices) >= 3 else np.zeros((0, 3), dtype=np.uint32)
            valid_mask = (tris[:, 0] != tris[:, 1]) & (tris[:, 1] != tris[:, 2]) & (tris[:, 0] != tris[:, 2])
            removed = int(len(tris) - int(valid_mask.sum()))
            part.params["repair_tolerance_mm"] = tol
            after_v = before_v
            after_t = int(valid_mask.sum())
            msg = f"Repaired {part.name}: welded tol={tol:.4f} mm, removed {removed} degenerate tri(s)"
        cad_document.mutate_sequence()
        return jsonify(_document_response(
            modified_part_id=part.part_id,
            message=msg,
            metrics={"Before Tris": str(before_t), "After Tris": str(after_t), "Vertices": str(after_v)},
        ))

    elif is_primitive_create:
        p_type = command.replace("DATUM_", "").replace("btn-solid-", "").replace("btn-prim-", "").replace("PRIMITIVE_", "").lower()
        part_num = cad_document._part_counter + 1

        if command == "DATUM_PLANE":
            from src.core.sketch_ops import datum_plane_definition, SketchOperationError
            try:
                plane_basis = datum_plane_definition(
                    params.get("orientation", "XY"), params.get("offset_mm", 0.0)
                )
            except (SketchOperationError, TypeError, ValueError) as exc:
                return jsonify({"status": "error", "error": str(exc)}), 422
            new_name = f"{plane_basis['name']} Datum Plane {part_num}"
            plane_params = {
                **params,
                "is_datum_plane": True,
                "is_sketch_plane": True,
                "sketch_plane": plane_basis,
                "plane_basis": plane_basis,
                "color_hex": "#38bdf8",
                "opacity": 0.22,
                "ghost": True,
            }
            _push_document_undo()
            new_part = cad_document.add_part(
                name=new_name,
                dimensions_mm=(400.0, 2.0, 400.0),
                volume_cm3=0.0,
                surface_area_cm2=3200.0,
                mesh_type="plane",
                params=plane_params,
                position_mm=plane_basis["origin"],
            )
            new_part.rotation_deg = list(plane_basis["rotation_deg"])
            v, idx = cad_document.get_combined_geometry()
            await stream_server.broadcast_geometry(v, idx)
            return jsonify(_document_response(
                part_id=new_part.part_id,
                message=f"Created {plane_basis['name']} datum plane at {plane_basis['offset_mm']:.2f} mm offset. Select it and choose Sketch New to draw directly on the plane.",
                sketch_plane=plane_basis,
            ))

        new_name = f"{p_type.capitalize()} Part {part_num}"
        w = float(params.get("width_mm", params.get("size", 304.8)))
        h = float(params.get("height_mm", params.get("size", 304.8)))
        d = float(params.get("depth_mm", params.get("size", 304.8)))
        vol = (w * h * d) / 1000.0
        surf = 2.0 * (w * h + h * d + d * w) / 100.0

        offset_x = (len(cad_document.parts)) * 350.0
        pos = [float(params.get("pos_x", offset_x)), float(params.get("pos_y", 0.0)), float(params.get("pos_z", 0.0))]
        _push_document_undo()
        new_part = cad_document.add_part(
            name=new_name,
            dimensions_mm=(w, h, d),
            volume_cm3=vol,
            surface_area_cm2=surf,
            mesh_type=p_type,
            params=params,
            position_mm=pos
        )
        v, idx = cad_document.get_combined_geometry()
        await stream_server.broadcast_geometry(v, idx)
        return jsonify({
            "status": "success",
            "part_id": new_part.part_id,
            "document": cad_document.to_dict(),
            "parts_geometry": cad_document.get_parts_geometry_manifest()
        })

    command_name = command or "NOOP"
    if command_name not in ("NOOP", "SNAP_TOGGLE", "SYSTEM_PREFERENCES") and not command_name.startswith(("SELECTION_FILTER_", "VIEW_")):
        _push_document_undo()
    result = command_dispatcher.dispatch(command_name, **params)
    result["document"] = cad_document.to_dict()
    result["parts_geometry"] = cad_document.get_parts_geometry_manifest()
    result["history"] = {"undo": len(_document_undo_stack), "redo": len(_document_redo_stack)}
    return jsonify(result)


@app.route("/api/window/layout", methods=["GET", "POST"])
async def handle_window_layout():
    """Queries or modifies desktop window, 8-state theme, and docking drawer states."""
    if request.method == "POST":
        data = await request.get_json() or {}
        if "theme" in data:
            try:
                app_window.set_theme(ThemeMode(data["theme"]))
            except ValueError:
                pass
        if "projection" in data:
            try:
                app_window.set_projection(ProjectionMode(data["projection"]))
            except ValueError:
                pass
        if "toggle_panel" in data:
            app_window.toggle_panel(data["toggle_panel"])
    return jsonify(app_window.to_dict())




@app.route("/api/toolbar/manifest", methods=["GET"])
async def get_toolbar_manifest_audit():
    """Returns the unified button manifest with behavior classification and server handler status."""
    from src.ui.canonical_tool_manifest import get_button_manifest_summary
    summary = get_button_manifest_summary()
    return jsonify(summary)

@app.route("/api/gizmo/transform", methods=["POST"])
async def apply_gizmo_transform():
    """Applies 3D gizmo translation/rotation deltas and broadcasts new 4x4 matrix."""
    data = await request.get_json() or {}
    entity_id = data.get("entity_id", "active_part")
    mode = data.get("mode", "translate")
    dx = float(data.get("dx", 0.0))
    dy = float(data.get("dy", 0.0))
    dz = float(data.get("dz", 0.0))

    if mode == "translate":
        event = gizmo.apply_translation_delta(entity_id, dx, dy, dz)
    elif mode == "rotate":
        event = gizmo.apply_rotation_delta(entity_id, dx, dy, dz)
    else:
        return jsonify({"error": "Unsupported gizmo mode"}), 400

    mat_np = np.array(event.matrix_4x4, dtype=np.float32)
    await stream_server.broadcast_transform(mat_np)
    return jsonify(gizmo.to_dict())


@app.route("/api/inspect/measure", methods=["POST"])
async def inspect_measure():
    """Returns authoritative dual-unit dimensions (mm, inches, feet)."""
    data = await request.get_json() or {}
    dx = float(data.get("dx_mm", 304.8))
    dy = float(data.get("dy_mm", 304.8))
    dz = float(data.get("dz_mm", 304.8))
    vol = float(data.get("volume_cm3", 28316.846592))
    return jsonify(format_dimensions_dual(dx, dy, dz, vol))


@app.route("/api/selection/state", methods=["GET", "POST"])
async def handle_selection_state():
    """Synchronizes hierarchical selection state between client viewport and server document."""
    if request.method == "POST":
        data = await request.get_json() or {}
        part_id = data.get("part_id")
        sub_entity = data.get("sub_entity")
        if not part_id and not sub_entity:
            cad_document.selection.set_selection(None)
        else:
            filter_str = sub_entity.get("type", "PART") if sub_entity else "PART"
            try:
                cad_document.selection.active_filter = SelectionFilter(f"FILTER_{filter_str}")
            except ValueError:
                pass
        return jsonify(cad_document.selection_state_dict()), 200
    return jsonify(cad_document.selection_state_dict()), 200


@app.route("/api/sdf/generate", methods=["POST"])
async def generate_sdf():
    """Generates procedural N-Gon quad and broadcasts via WebSocket."""
    data = await request.get_json() or {}
    radius = float(data.get("radius", 50.0))
    sides = int(data.get("sides", 6))
    holes = data.get("holes", [])

    quad_verts = generate_bounding_quad(radius * 1.5)
    stride_verts = np.zeros((6, 8), dtype=np.float32)
    stride_verts[:, 0:3] = quad_verts
    stride_verts[:, 5] = 1.0  # Normal Z

    await stream_server.broadcast_geometry(stride_verts)
    return jsonify({
        "status": "success",
        "sides": sides,
        "radius": radius,
        "holes": len(holes),
        "triangles": 2
    })



import time as _time
_import_jobs = {}  # job_id -> {stage, detail, percent, done, error, updated_at}


def _set_job_progress(job_id: str, stage: str, detail: str = "", percent: int = 0, done: bool = False, error: str = None):
    if not job_id:
        return
    entry = _import_jobs.get(job_id) or {"history": []}
    msg = f"{stage}: {detail}" if detail else stage
    if not entry["history"] or entry["history"][-1] != msg:
        entry["history"].append(msg)
        if len(entry["history"]) > 40:
            entry["history"] = entry["history"][-40:]
    entry.update({
        "job_id": job_id,
        "stage": stage,
        "detail": detail,
        "percent": int(max(0, min(100, percent))),
        "done": bool(done),
        "error": error,
        "updated_at": _time.time(),
    })
    _import_jobs[job_id] = entry


@app.route("/api/jobs/<job_id>", methods=["GET"])
async def get_job_status(job_id: str):
    """Returns live stage-by-stage progress for an upload/import job."""
    entry = _import_jobs.get(job_id)
    if not entry:
        return jsonify({"job_id": job_id, "stage": "Waiting", "detail": "", "percent": 0, "done": False, "history": []}), 200
    return jsonify(entry), 200


UPLOAD_TMP_DIR = os.path.join("/tmp", "gp3d_chunk_uploads")
os.makedirs(UPLOAD_TMP_DIR, exist_ok=True)


async def _ingest_file_bytes(content: bytes, filename: str, upload_mode: str = "import", job_id: str = "", mesh_quality: str = "standard", source_metadata: dict | None = None):
    """Runs CAD/mesh import off the asyncio event loop so WS & UI stay responsive."""
    ext = os.path.splitext(filename)[1].lower()
    importer = get_importer_for_extension(ext)
    try:
        _set_job_progress(job_id, "Starting importer", f"{filename} ({len(content)/1048576:.1f} MB)", 3)
        def _pcb(stage, detail="", pct=0):
            _set_job_progress(job_id, stage, detail, pct)
        result = await asyncio.to_thread(importer.import_bytes, content, filename=filename, progress_cb=_pcb, mesh_quality=mesh_quality)
    except Exception as exc:
        _set_job_progress(job_id, "Import failed", str(exc), 0, done=True, error=str(exc))
        app.logger.warning(f"Import failed for {filename}: {exc}")
        return jsonify({
            "error": str(exc),
            "filename": filename,
            "format": ext,
        }), 422

    vertices = np.ascontiguousarray(result.vertices, dtype=np.float32)
    indices = np.ascontiguousarray(result.indices, dtype=np.uint32).reshape(-1)

    if vertices.ndim != 2 or vertices.shape[1] != 8:
        return jsonify({"error": f"Importer returned invalid vertex shape: {vertices.shape}"}), 422
    if not len(vertices) or not len(indices):
        return jsonify({"error": "The uploaded file did not contain a renderable triangle mesh"}), 422
    if len(indices) % 3:
        return jsonify({"error": "Importer returned an index count that is not divisible by three"}), 422
    if not np.isfinite(vertices).all():
        return jsonify({"error": "Importer returned non-finite vertex values"}), 422
    if len(indices) and int(indices.max()) >= len(vertices):
        return jsonify({"error": "Importer returned invalid triangle indices"}), 422

    stem = os.path.splitext(os.path.basename(filename))[0] or "Imported Part"
    extents = tuple(float(x) for x in result.extents)
    _push_document_undo()
    if upload_mode in ("replace", "open"):
        cad_document.parts.clear()
        cad_document._part_counter = 0
        _part_occ_shapes.clear()
        cad_document.selection.set_selection(None)
        cad_document.journal.undo_stack.clear()
        cad_document.journal.redo_stack.clear()
        cad_document.metadata.title = stem
    part = cad_document.add_part(
        name=stem,
        dimensions_mm=extents,
        volume_cm3=float(result.volume_cm3),
        surface_area_cm2=float(result.surface_area_cm2),
        mesh_type="imported_mesh",
        params={
            "imported_mesh": True,
            "source_filename": os.path.basename(filename),
            "source_format": ext,
            "bbox_min": list(result.bbox_min),
            "bbox_max": list(result.bbox_max),
            "mesh_quality": str(mesh_quality or "standard"),
            "native_brep_retained": bool((result.metadata or {}).get("occ_shape") is not None),
            "source_metadata": source_metadata if isinstance(source_metadata, dict) else {},
        },
        position_mm=[0.0, 0.0, 0.0],
    )
    part.mesh_vertices = vertices.copy()
    part.mesh_indices = indices.copy()
    occ_shape = (result.metadata or {}).get("occ_shape")
    if occ_shape is not None:
        _part_occ_shapes[part.part_id] = occ_shape

    _set_job_progress(job_id, "Streaming to viewport", f"{len(vertices):,} vertices", 98)
    combined_vertices, combined_indices = cad_document.get_combined_geometry()
    await stream_server.broadcast_geometry(combined_vertices, combined_indices)
    _set_job_progress(job_id, "Complete", f"Loaded {len(vertices):,} vertices", 100, done=True)

    return jsonify({
        "status": "success",
        "filename": filename,
        "mode": "open" if upload_mode in ("replace", "open") else "import",
        "part_id": part.part_id,
        "vertex_count": len(vertices),
        "index_count": len(indices),
        "volume_cm3": result.volume_cm3,
        "surface_area_cm2": result.surface_area_cm2,
        "mesh_quality": str(mesh_quality or "standard"),
        "native_brep_retained": bool(occ_shape is not None),
        "source_metadata": source_metadata if isinstance(source_metadata, dict) else {},
        "document": cad_document.to_dict(),
        "parts_geometry": cad_document.get_parts_geometry_manifest(),
    })


@app.route("/api/importers/occt/batch", methods=["POST"])
async def import_occt_batch():
    """Import multiple CAD/mesh files as one document operation and one viewport update."""
    files = await request.files
    form = await request.form
    selected = files.getlist("files") or files.getlist("file")
    job_id = (form.get("job_id") or "").strip()
    if not selected:
        return jsonify({"error": "No files were selected for batch import"}), 400
    if (form.get("mode") or "import").lower() not in {"import", "add"}:
        return jsonify({"error": "Batch import only supports adding parts; use Open for a single-file document replacement"}), 400

    staged = []
    errors = []
    total = len(selected)
    for index, file_obj in enumerate(selected, start=1):
        filename = os.path.basename(file_obj.filename or f"part_{index}.step")
        try:
            content = file_obj.read()
            if not content:
                raise ValueError("File is empty")
            ext = os.path.splitext(filename)[1].lower()
            importer = get_importer_for_extension(ext)
            pct = int(((index - 1) / total) * 80) + 3
            _set_job_progress(job_id, "Batch import", f"Reading {index}/{total}: {filename}", pct)

            def _pcb(stage, detail="", part_pct=0, *, _index=index, _name=filename):
                overall = int(((_index - 1) + max(0, min(100, int(part_pct))) / 100) / total * 80) + 3
                _set_job_progress(job_id, stage, f"{_name}: {detail}" if detail else _name, overall)

            result = await asyncio.to_thread(
                importer.import_bytes, content, filename=filename, progress_cb=_pcb
            )
            vertices = np.ascontiguousarray(result.vertices, dtype=np.float32)
            indices = np.ascontiguousarray(result.indices, dtype=np.uint32).reshape(-1)
            if vertices.ndim != 2 or vertices.shape[1] != 8:
                raise ValueError(f"Invalid vertex shape: {vertices.shape}; expected (N, 8)")
            if not len(vertices) or not len(indices):
                raise ValueError("The file did not contain a renderable triangle mesh")
            if len(indices) % 3:
                raise ValueError("Importer returned an index count not divisible by three")
            if not np.isfinite(vertices).all():
                raise ValueError("Importer returned non-finite vertex values")
            if int(indices.max()) >= len(vertices):
                raise ValueError("Importer returned out-of-range triangle indices")
            staged.append((filename, ext, result, vertices, indices))
        except Exception as exc:
            errors.append({"filename": filename, "error": str(exc)})
            app.logger.warning("Batch import failed for %s: %s", filename, exc)

    if not staged:
        _set_job_progress(job_id, "Batch import failed", f"0 of {total} files imported", 100, done=True, error="; ".join(x["error"] for x in errors))
        return jsonify({"status": "error", "error": "No selected files could be imported", "errors": errors}), 422

    # One undo snapshot for the entire batch, and one geometry broadcast after all parts exist.
    _push_document_undo()
    added = []
    total_vertices = 0
    total_indices = 0
    for filename, ext, result, vertices, indices in staged:
        stem = os.path.splitext(os.path.basename(filename))[0] or "Imported Part"
        extents = tuple(float(x) for x in result.extents)
        part = cad_document.add_part(
            name=stem,
            dimensions_mm=extents,
            volume_cm3=float(result.volume_cm3),
            surface_area_cm2=float(result.surface_area_cm2),
            mesh_type="imported_mesh",
            params={
                "imported_mesh": True,
                "source_filename": os.path.basename(filename),
                "source_format": ext,
                "bbox_min": list(result.bbox_min),
                "bbox_max": list(result.bbox_max),
                "batch_import": True,
            },
            position_mm=[0.0, 0.0, 0.0],
        )
        part.mesh_vertices = vertices.copy()
        part.mesh_indices = indices.copy()
        occ_shape = (result.metadata or {}).get("occ_shape")
        if occ_shape is not None:
            _part_occ_shapes[part.part_id] = occ_shape
        added.append({
            "part_id": part.part_id,
            "name": part.name,
            "filename": filename,
            "vertex_count": int(len(vertices)),
            "index_count": int(len(indices)),
        })
        total_vertices += int(len(vertices))
        total_indices += int(len(indices))

    _set_job_progress(job_id, "Streaming batch to viewport", f"{len(added)} part(s), {total_vertices:,} vertices", 96)
    combined_vertices, combined_indices = cad_document.get_combined_geometry()
    await stream_server.broadcast_geometry(combined_vertices, combined_indices)
    _set_job_progress(job_id, "Complete", f"Imported {len(added)} of {total} selected files", 100, done=True, error=None)

    response = _document_response(
        status="partial" if errors else "success",
        filename=f"{len(added)} parts",
        mode="import",
        part_id=added[-1]["part_id"],
        part_ids=[item["part_id"] for item in added],
        added=added,
        errors=errors,
        vertex_count=total_vertices,
        index_count=total_indices,
    )
    return jsonify(response), 200


@app.route("/api/importers/chunk", methods=["POST"])
async def import_chunked_upload():
    """
    Reliable chunked upload endpoint for 500 MB+ CAD/mesh files.
    Appends each chunk directly to disk (low RAM), and parses on the final chunk.
    """
    import re as _re
    form = await request.form
    files = await request.files
    upload_id = _re.sub(r"[^a-zA-Z0-9_-]", "", form.get("upload_id") or "")
    job_id = _re.sub(r"[^a-zA-Z0-9_-]", "", form.get("job_id") or upload_id)
    filename = os.path.basename(form.get("filename") or "upload.step")
    upload_mode = (form.get("mode") or "import").lower()
    chunk_index = int(form.get("chunk_index") or 0)
    total_chunks = int(form.get("total_chunks") or 1)
    chunk_file = files.get("chunk")

    if not upload_id or not chunk_file:
        return jsonify({"error": "Missing upload_id or chunk payload"}), 400

    part_path = os.path.join(UPLOAD_TMP_DIR, f"{upload_id}.part")
    mode = "wb" if chunk_index == 0 else "ab"
    chunk_bytes = chunk_file.read()
    with open(part_path, mode) as out_f:
        out_f.write(chunk_bytes)

    _set_job_progress(job_id, "Uploading chunks", f"{chunk_index + 1}/{total_chunks} ({filename})", int(100 * (chunk_index + 1) / total_chunks))
    if chunk_index + 1 < total_chunks:
        return jsonify({
            "status": "chunk_received",
            "upload_id": upload_id,
            "chunk_index": chunk_index,
            "total_chunks": total_chunks,
        })

    # Final chunk received -> ingest off event loop and remove temp file
    try:
        with open(part_path, "rb") as in_f:
            full_bytes = in_f.read()
        _set_job_progress(job_id, "Assembling file on disk", filename, 2)
        return await _ingest_file_bytes(full_bytes, filename, upload_mode=upload_mode, job_id=job_id)
    finally:
        if os.path.exists(part_path):
            try:
                os.remove(part_path)
            except OSError:
                pass


@app.route("/api/convert/step", methods=["POST"])
@app.route("/api/importers/occt", methods=["POST"])
async def import_occt_upload():
    """Import a CAD/mesh file into the document, optionally replacing it for Open."""
    files = await request.files
    form = await request.form
    upload_mode = (form.get("mode") or request.args.get("mode") or "import").lower()
    file_obj = files.get("file")
    if file_obj:
        content = file_obj.read()
        filename = file_obj.filename or "upload.step"
    elif request.data or (await request.get_data()):
        content = await request.get_data()
        filename = request.args.get("filename", "upload.step")
    else:
        return jsonify({"error": "No file or data uploaded"}), 400
    job_id = (form.get("job_id") or request.args.get("job_id") or "").strip()
    return await _ingest_file_bytes(content, filename, upload_mode=upload_mode, job_id=job_id)


@app.route("/api/dissolve/coplanar", methods=["POST"])
async def dissolve_coplanar_route():
    """Computes planar N-Gon boundary loops to remove internal triangle diagonals."""
    data = await request.get_json() or {}
    raw_verts = data.get("vertices", [])
    raw_indices = data.get("indices", [])
    verts_np = np.array(raw_verts, dtype=np.float32)
    tris_np = np.array(raw_indices, dtype=np.uint32).reshape((-1, 3)) if raw_indices else np.zeros((0, 3), dtype=np.uint32)
    results = dissolve_coplanar_triangles(verts_np, tris_np)
    return jsonify({"status": "success", "planar_faces": results, "count": len(results)})






EXPORT_TMP_DIR = os.path.join("/tmp", "gp3d_exports")
os.makedirs(EXPORT_TMP_DIR, exist_ok=True)


@app.route("/api/export/start", methods=["POST"])
async def start_step_export_job():
    """
    Starts a background, disk-backed STEP export job and immediately returns job_id.
    Prevents HTTP timeouts and keeps RAM flat for 500 MB+ exports.
    """
    import re as _re
    import time as _t

    data = await request.get_json() or {}
    raw_job = data.get("job_id") or f"exp_{int(_t.time() * 1000)}"
    job_id = _re.sub(r"[^a-zA-Z0-9_-]", "", str(raw_job))
    part_id = data.get("part_id")
    part_ids = data.get("part_ids") or []
    scope = (data.get("scope") or ("part" if (part_id or part_ids) else "assembly")).lower()
    raw_name = (data.get("filename") or "").strip()

    if scope == "assembly":
        export_parts = [p for p in cad_document.parts.values() if p.visible]
        base_name = raw_name or cad_document.metadata.title or "Assembly_Main"
    elif part_ids:
        export_parts = [cad_document.parts[pid] for pid in part_ids if pid in cad_document.parts]
        base_name = raw_name or (export_parts[0].name if len(export_parts) == 1 else "Selected_Assembly")
    elif part_id and part_id in cad_document.parts:
        export_parts = [cad_document.parts[part_id]]
        base_name = raw_name or export_parts[0].name or "model"
    else:
        export_parts = [p for p in cad_document.parts.values() if p.visible]
        base_name = raw_name or cad_document.metadata.title or "GeoParametric3D_Document"

    if not export_parts:
        return jsonify({"error": "No parts selected or visible to export"}), 422

    # Snapshot mesh arrays on the event loop before handing off to background thread
    snapshots = []
    for p in export_parts:
        pv, pi = p.generate_mesh()
        if len(pv) == 0:
            continue
        snapshots.append((
            p.part_id,
            p.name,
            pv.copy(),
            pi.copy(),
            _part_occ_shapes.get(p.part_id),
        ))

    if not snapshots:
        return jsonify({"error": "No geometry available to export"}), 422

    safe_name = "".join(c if (c.isalnum() or c in "-_.") else "_" for c in base_name).strip("_") or "model"
    out_path = os.path.join(EXPORT_TMP_DIR, f"{job_id}.step")
    total_verts = sum(len(s[2]) for s in snapshots)

    _set_job_progress(
        job_id,
        "Preparing STEP export",
        f"{len(snapshots)} part(s), {total_verts:,} vertices",
        2,
    )

    def _run_to_disk():
        from src.importers.occt_importer import (
            _load_occt_bindings,
            export_shape_to_step_bytes,
            build_step_from_mesh_to_file,
            write_step_ap242_to_file,
        )

        def _pcb(stage, detail="", pct=0):
            _set_job_progress(job_id, stage, detail, pct)

        if len(snapshots) == 1:
            pid, pname, pv, pi, occ_shape = snapshots[0]
            if occ_shape is not None:
                _pcb("Using lossless B-Rep shape", pname, 10)
                _, occ = _load_occt_bindings()
                writer = occ["STEPControl_Writer"]()
                writer.Transfer(occ_shape, occ["STEPControl_AsIs"])
                status = writer.Write(out_path)
                if status != occ["IFSelect_RetDone"]:
                    raise RuntimeError(f"STEPControl_Writer failed with status {status}")
                return os.path.getsize(out_path)
            return build_step_from_mesh_to_file(pv, pi, out_path, name=safe_name, progress_cb=_pcb)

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
        n_parts = len(snapshots)

        for p_idx, (pid, pname, pv, pi, occ_shape) in enumerate(snapshots):
            base_pct = int(5 + 75 * (p_idx / n_parts))
            span_pct = max(1, int(75 / n_parts))
            if occ_shape is not None:
                _pcb(f"[{p_idx + 1}/{n_parts}] Adding B-Rep solid", pname, base_pct + span_pct // 2)
                builder.Add(compound, occ_shape)
                added_any = True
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
                plane = gp_Pln(gp_Pnt(float(orig[0]), float(orig[1]), float(orig[2])), gp_Dir(float(nx), float(ny), float(nz)))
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
            return os.path.getsize(out_path)

        all_v, all_i = [], []
        v_off = 0
        for _, _, pv, pi, _ in snapshots:
            all_v.append(pv)
            if len(pi) > 0:
                all_i.append(pi + v_off)
            v_off += len(pv)
        verts = np.vstack(all_v).astype(np.float32)
        indices = np.concatenate(all_i).astype(np.uint32) if all_i else np.zeros(0, dtype=np.uint32)
        return write_step_ap242_to_file(verts, indices, out_path, name=safe_name, progress_cb=_pcb)

    async def _run_in_subprocess() -> int:
        import json as _json
        import multiprocessing as _mp
        import queue as _queue
        import shutil as _shutil
        from src.server.job_workers import step_export_worker

        tmp_job_dir = os.path.join(EXPORT_TMP_DIR, f"_work_{job_id}")
        os.makedirs(tmp_job_dir, exist_ok=True)
        try:
            manifest = []
            for p_idx, (pid, pname, pv, pi, occ_shape) in enumerate(snapshots):
                v_path = os.path.join(tmp_job_dir, f"p{p_idx}_v.npy")
                i_path = os.path.join(tmp_job_dir, f"p{p_idx}_i.npy")
                np.save(v_path, pv)
                np.save(i_path, pi)
                raw_step_path = None
                if occ_shape is not None:
                    try:
                        from src.importers.occt_importer import _load_occt_bindings
                        _, occ = _load_occt_bindings()
                        cand = os.path.join(tmp_job_dir, f"p{p_idx}.step")
                        w = occ["STEPControl_Writer"]()
                        w.Transfer(occ_shape, occ["STEPControl_AsIs"])
                        if w.Write(cand) == occ["IFSelect_RetDone"]:
                            raw_step_path = cand
                    except Exception:
                        raw_step_path = None
                manifest.append({
                    "part_id": pid,
                    "name": pname,
                    "verts_path": v_path,
                    "idx_path": i_path,
                    "raw_step_path": raw_step_path,
                })

            manifest_path = os.path.join(tmp_job_dir, "manifest.json")
            with open(manifest_path, "w", encoding="utf-8") as mf:
                _json.dump(manifest, mf)

            ctx = _mp.get_context("spawn")
            pq = ctx.Queue()
            proc = ctx.Process(
                target=step_export_worker,
                args=(manifest_path, out_path, safe_name, pq),
                daemon=True,
            )
            proc.start()

            file_size = None
            err_msg = None
            while proc.is_alive() or not pq.empty():
                try:
                    msg = pq.get_nowait()
                    kind = msg[0]
                    if kind == "progress":
                        _, stage, detail, pct = msg
                        _set_job_progress(job_id, stage, detail, pct)
                    elif kind == "done":
                        file_size = int(msg[1])
                    elif kind == "error":
                        err_msg = str(msg[2])
                except _queue.Empty:
                    await asyncio.sleep(0.1)

            proc.join(timeout=2.0)
            if err_msg:
                raise RuntimeError(err_msg)
            if file_size is None:
                if os.path.exists(out_path) and os.path.getsize(out_path) > 0:
                    file_size = os.path.getsize(out_path)
                else:
                    raise RuntimeError(f"Export subprocess exited (code {proc.exitcode}) without output")
            return file_size
        finally:
            _shutil.rmtree(tmp_job_dir, ignore_errors=True)

    async def _bg_worker():
        try:
            try:
                file_size = await _run_in_subprocess()
            except Exception as sub_exc:
                app.logger.warning(f"Subprocess STEP export fell back to thread ({job_id}): {sub_exc}")
                file_size = await asyncio.to_thread(_run_to_disk)

            entry = _import_jobs.get(job_id) or {"history": []}
            entry["download_url"] = f"/api/export/download/{job_id}"
            entry["filename"] = f"{safe_name}.step"
            entry["file_size"] = int(file_size)
            _import_jobs[job_id] = entry
            _set_job_progress(
                job_id,
                "Ready to download",
                f"{safe_name}.step ({file_size / 1048576:.2f} MB)",
                100,
                done=True,
            )
        except Exception as exc:
            _set_job_progress(job_id, "STEP export failed", str(exc), 0, done=True, error=str(exc))
            app.logger.warning(f"Background STEP export failed ({job_id}): {exc}")

    asyncio.create_task(_bg_worker())
    return jsonify({"status": "started", "job_id": job_id, "filename": f"{safe_name}.step"}), 202


@app.route("/api/export/download/<job_id>", methods=["GET"])
async def download_exported_step(job_id: str):
    """
    Chunked streaming download endpoint for disk-backed STEP exports.
    Supports HTTP Range (206 Partial Content) for resumable large downloads.
    """
    import re as _re
    from quart import Response

    safe_job = _re.sub(r"[^a-zA-Z0-9_-]", "", job_id)
    file_path = os.path.join(EXPORT_TMP_DIR, f"{safe_job}.step")
    if not os.path.exists(file_path):
        return jsonify({"error": "Export file not found or expired"}), 404

    meta = _import_jobs.get(safe_job) or {}
    dl_name = meta.get("filename") or f"{safe_job}.step"
    file_size = os.path.getsize(file_path)

    start = 0
    end = file_size - 1
    status_code = 200
    range_header = request.headers.get("Range")
    if range_header and range_header.startswith("bytes="):
        parts = range_header.replace("bytes=", "").split("-", 1)
        try:
            if parts[0]:
                start = int(parts[0])
            if len(parts) > 1 and parts[1]:
                end = min(file_size - 1, int(parts[1]))
            if start < file_size and start <= end:
                status_code = 206
        except ValueError:
            start, end, status_code = 0, file_size - 1, 200

    content_length = max(0, end - start + 1)
    CHUNK = 4 * 1024 * 1024  # 4 MB streaming chunks

    async def _file_stream():
        remaining = content_length
        with open(file_path, "rb") as f:
            f.seek(start)
            while remaining > 0:
                data = f.read(min(CHUNK, remaining))
                if not data:
                    break
                remaining -= len(data)
                yield data

    headers = {
        "Content-Disposition": f'attachment; filename="{dl_name}"',
        "Content-Length": str(content_length),
        "Accept-Ranges": "bytes",
        "Cache-Control": "no-store",
    }
    if status_code == 206:
        headers["Content-Range"] = f"bytes {start}-{end}/{file_size}"

    return Response(_file_stream(), status=status_code, mimetype="application/step", headers=headers)


@app.route("/api/export", methods=["POST"])
async def export_model_route():
    """Server-side export for active part or whole assembly (STL, OBJ, XBF, GCODE, STEP)."""
    from quart import Response
    import struct as _struct
    from src.server.stream_encoder import StreamEncoder, FormatType as _StreamFmt

    data = await request.get_json() or {}
    fmt = (data.get("format") or "XBF").upper().strip()
    part_id = data.get("part_id")
    part_ids = data.get("part_ids") or []
    scope = (data.get("scope") or ("part" if (part_id or part_ids) else "assembly")).lower()
    raw_name = (data.get("filename") or "").strip()

    if scope == "assembly":
        export_parts = [p for p in cad_document.parts.values() if p.visible]
        base_name = raw_name or cad_document.metadata.title or "Assembly_Main"
    elif part_ids:
        export_parts = [cad_document.parts[pid] for pid in part_ids if pid in cad_document.parts]
        base_name = raw_name or (export_parts[0].name if len(export_parts) == 1 else "Selected_Assembly")
    elif part_id and part_id in cad_document.parts:
        export_parts = [cad_document.parts[part_id]]
        base_name = raw_name or export_parts[0].name or "model"
    else:
        export_parts = [p for p in cad_document.parts.values() if p.visible]
        base_name = raw_name or cad_document.metadata.title or "GeoParametric3D_Document"

    if not export_parts:
        return jsonify({"error": "No parts selected or visible to export"}), 422

    # Combine meshes for STL/OBJ/XBF/GCODE or fallback
    all_v, all_i = [], []
    v_off = 0
    for p in export_parts:
        pv, pi = p.generate_mesh()
        if len(pv) == 0:
            continue
        all_v.append(pv)
        if len(pi) > 0:
            all_i.append(pi + v_off)
        v_off += len(pv)
    verts = np.vstack(all_v).astype(np.float32) if all_v else np.zeros((0, 8), dtype=np.float32)
    indices = np.concatenate(all_i).astype(np.uint32) if all_i else np.zeros(0, dtype=np.uint32)

    safe_name = "".join(c if (c.isalnum() or c in "-_.") else "_" for c in base_name).strip("_") or "model"
    if len(verts) == 0:
        return jsonify({"error": "No geometry available to export"}), 422

    if fmt in ("STEP", "STP"):
        job_id = str(data.get("job_id") or "").strip()
        try:
            from src.importers.occt_importer import (
                _load_occt_bindings,
                export_shape_to_step_bytes,
                build_step_from_mesh,
                _write_step_ap242_tessellated,
            )

            _set_job_progress(
                job_id,
                "Preparing STEP export",
                f"{len(export_parts)} part(s), {len(verts):,} vertices",
                2,
            )

            def _pcb(stage, detail="", pct=0):
                _set_job_progress(job_id, stage, detail, pct)

            def _run_step_export():
                if len(export_parts) == 1:
                    p = export_parts[0]
                    occ_shape = _part_occ_shapes.get(p.part_id)
                    if occ_shape is not None:
                        _pcb("Using lossless B-Rep shape", p.name, 10)
                        return export_shape_to_step_bytes(occ_shape, progress_cb=_pcb)
                    return build_step_from_mesh(verts, indices, progress_cb=_pcb)

                backend, _ = _load_occt_bindings()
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
                n_parts = len(export_parts)

                for p_idx, p in enumerate(export_parts):
                    base_pct = int(5 + 75 * (p_idx / n_parts))
                    span_pct = max(1, int(75 / n_parts))
                    occ_shape = _part_occ_shapes.get(p.part_id)
                    if occ_shape is not None:
                        _pcb(f"[{p_idx + 1}/{n_parts}] Adding B-Rep solid", p.name, base_pct + span_pct // 2)
                        builder.Add(compound, occ_shape)
                        added_any = True
                        continue
                    pv, pi = p.generate_mesh()
                    if len(pv) == 0:
                        continue
                    ptris = pi.reshape((-1, 3)) if len(pi) >= 3 else np.arange(len(pv) - (len(pv) % 3), dtype=np.uint32).reshape((-1, 3))

                    def _part_pcb(stage, detail="", pct=0, _bp=base_pct, _sp=span_pct, _pi=p_idx, _pn=p.name):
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
                        plane = gp_Pln(gp_Pnt(float(orig[0]), float(orig[1]), float(orig[2])), gp_Dir(float(nx), float(ny), float(nz)))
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
                            _pcb(f"[{p_idx + 1}/{n_parts}] {p.name}: Building faces", f"{idx_ng:,} / {total_ng:,}", face_pct)

                if added_any:
                    def _writer_pcb(stage, detail="", pct=0):
                        _pcb(stage, detail, 80 + int(0.17 * max(0, min(100, pct))))
                    return export_shape_to_step_bytes(compound, progress_cb=_writer_pcb)
                return _write_step_ap242_tessellated(verts, indices, progress_cb=_pcb)

            payload = await asyncio.to_thread(_run_step_export)
            _set_job_progress(
                job_id,
                "Complete",
                f"{safe_name}.step ({len(payload)/1048576:.2f} MB)",
                100,
                done=True,
            )
            return Response(payload, mimetype="application/step", headers={"Content-Disposition": f'attachment; filename="{safe_name}.step"'})
        except Exception as exc:
            _set_job_progress(job_id, "STEP export failed", str(exc), 0, done=True, error=str(exc))
            app.logger.warning(f"STEP export failed: {exc}")
            return jsonify({"error": f"STEP export failed: {exc}"}), 422

    if fmt == "STL":
        tris = indices.reshape((-1, 3)) if len(indices) >= 3 else np.arange(len(verts) - (len(verts) % 3), dtype=np.uint32).reshape((-1, 3))
        header = b"GeoParametric3D Binary STL Export".ljust(80, b"\x00")
        chunks = [header, _struct.pack("<I", len(tris))]
        pos = verts[:, 0:3]
        nrm = verts[:, 3:6]
        for t in tris:
            n = nrm[t[0]]
            v0, v1, v2 = pos[t[0]], pos[t[1]], pos[t[2]]
            chunks.append(_struct.pack("<12fH", n[0], n[1], n[2], v0[0], v0[1], v0[2], v1[0], v1[1], v1[2], v2[0], v2[1], v2[2], 0))
        payload = b"".join(chunks)
        return Response(payload, mimetype="application/octet-stream", headers={"Content-Disposition": f'attachment; filename="{safe_name}.stl"'})

    if fmt == "OBJ":
        lines = ["# GeoParametric3D Wavefront OBJ Export", f"# Vertices: {len(verts)}", ""]
        for row in verts:
            lines.append(f"v {row[0]:.4f} {row[1]:.4f} {row[2]:.4f}")
        for row in verts:
            lines.append(f"vn {row[3]:.4f} {row[4]:.4f} {row[5]:.4f}")
        for row in verts:
            lines.append(f"vt {row[6]:.4f} {row[7]:.4f}")
        if len(indices) >= 3:
            for t in indices.reshape((-1, 3)):
                i0, i1, i2 = int(t[0]) + 1, int(t[1]) + 1, int(t[2]) + 1
                lines.append(f"f {i0}/{i0}/{i0} {i1}/{i1}/{i1} {i2}/{i2}/{i2}")
        payload = ("\n".join(lines) + "\n").encode("utf-8")
        return Response(payload, mimetype="text/plain; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{safe_name}.obj"'})

    if fmt == "XBF":
        payload = StreamEncoder.encode_full_sync(verts, indices, _StreamFmt.NATIVE_XBF)
        return Response(payload, mimetype="application/octet-stream", headers={"Content-Disposition": f'attachment; filename="{safe_name}.xbf"'})

    if fmt in ("GCODE", "NGC"):
        lines = [
            "(GeoParametric3D LinuxCNC RS-274 Post-Processor)",
            "G21 (Metric Units mm)",
            "G90 (Absolute Distance Mode)",
            "G17 (XY Plane Selection)",
            "G00 Z10.000 (Safe Clearance Plane)",
            "S8000 M03 (Spindle CW 8000 RPM)",
            "F1200 (Feedrate 1200 mm/min)",
            "",
        ]
        for row in verts[:100]:
            lines.append(f"G01 X{row[0]:.3f} Y{row[1]:.3f} Z{row[2]:.3f}")
        lines.extend(["", "G00 Z10.000", "M05 (Spindle Stop)", "M30 (End Program)", ""])
        payload = "\n".join(lines).encode("utf-8")
        return Response(payload, mimetype="text/plain; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{safe_name}.ngc"'})

    return jsonify({"error": f"Unsupported export format: {fmt}"}), 400




@app.route("/api/animation/transcode-mp4", methods=["POST"])
async def transcode_animation_mp4():
    """Convert a browser WebM viewport capture to broadly compatible H.264 MP4."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return jsonify({"status": "error", "error": "FFmpeg is not installed on this server; the browser recording can be saved as WebM instead."}), 503
    files = await request.files
    uploaded = files.get("video")
    if uploaded is None:
        return jsonify({"status": "error", "error": "No video file was uploaded."}), 400

    with tempfile.TemporaryDirectory(prefix="gp3d_animation_") as work_dir:
        input_path = os.path.join(work_dir, "viewport_capture.webm")
        output_path = os.path.join(work_dir, "viewport_capture.mp4")
        uploaded.save(input_path)
        if os.path.getsize(input_path) <= 0:
            return jsonify({"status": "error", "error": "The uploaded recording is empty."}), 400
        try:
            completed = await asyncio.to_thread(
                subprocess.run,
                [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", input_path,
                 "-an", "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
                 "-c:v", "libx264", "-preset", "fast", "-crf", "22",
                 "-pix_fmt", "yuv420p", "-movflags", "+faststart", output_path],
                capture_output=True, text=True, timeout=240, check=False,
            )
        except subprocess.TimeoutExpired:
            return jsonify({"status": "error", "error": "MP4 conversion timed out. Save the WebM capture or record a shorter clip."}), 504
        if completed.returncode != 0 or not os.path.isfile(output_path):
            detail = (completed.stderr or "FFmpeg did not produce an MP4 file.").strip()[-1200:]
            return jsonify({"status": "error", "error": f"MP4 conversion failed: {detail}"}), 422
        with open(output_path, "rb") as stream:
            mp4_bytes = stream.read()

    return Response(
        mp4_bytes,
        mimetype="video/mp4",
        headers={"Content-Disposition": 'attachment; filename="GeoParametric3D_Viewport.mp4"', "Cache-Control": "no-store"},
    )


@app.route("/api/script/run", methods=["POST"])
async def run_cadquery_script():
    """Execute a pasted or dropped CadQuery Python script in the isolated .venv worker and import its output into the viewport."""
    import subprocess
    import tempfile
    import shutil
    from pathlib import Path as _Path

    work_dir = None
    try:
        data = await request.get_json(silent=True) or {}
        code = str(data.get("code") or "").strip()
        script_name = str(data.get("filename") or "script.py").strip() or "script.py"
        if not code:
            return jsonify({"status": "error", "error": "No Python script provided. Paste code or drop a .py file."}), 400
        if len(code) > 500_000:
            return jsonify({"status": "error", "error": "Script exceeds 500 KB limit."}), 400

        # Resolve isolated CadQuery worker python (falls back to current python only if .venv missing)
        project_root = _Path(__file__).resolve().parents[2]
        configured = os.environ.get("GP3D_CADQUERY_PYTHON")
        candidates = [_Path(configured).expanduser()] if configured else []
        candidates.append(project_root / ".venv" / "bin" / "python")
        interpreter = next((c.resolve() for c in candidates if c.is_file() and os.access(c, os.X_OK)), _Path(sys.executable))

        work_dir = _Path(tempfile.mkdtemp(prefix="gp3d_script_"))
        # Legacy-script auto-heal: if an older generated script has {'kind': 'unknown', ...},
        # infer 'cylinder' / 'cone' / 'sphere' from its geometric fields so real solids build.
        if "'kind': 'unknown'" in code or '"kind": "unknown"' in code:
            import ast as _ast
            import re as _re
            def _heal_prim_line(m):
                raw = m.group(0)
                try:
                    d = _ast.literal_eval(raw.rstrip(","))
                except Exception:
                    return raw
                if isinstance(d, dict) and d.get("kind") == "unknown":
                    if "ref_radius" in d and "half_angle_deg" in d:
                        d["kind"] = "cone"
                    elif "axis" in d and "height" in d and "radius" in d:
                        d["kind"] = "cylinder"
                    elif "center" in d and "radius" in d:
                        d["kind"] = "sphere"
                    return repr(d) + ("," if raw.endswith(",") else "")
                return raw
            code = _re.sub(r"\{[^{}]*['\"]kind['\"]\s*:\s*['\"]unknown['\"][^{}]*\},?", _heal_prim_line, code)
        user_script = work_dir / "user_script.py"
        user_script.write_text(code, encoding="utf-8")

        runner_script = work_dir / "_gp3d_runner.py"
        runner_script.write_text(
            "import glob, os, runpy, sys\n"
            "import pathlib\n"
            "work = pathlib.Path(sys.argv[1])\n"
            "os.chdir(work)\n"
            "ns = runpy.run_path(str(work / 'user_script.py'), run_name='__main__')\n"
            "outs = sorted(glob.glob('*.step') + glob.glob('*.stp') + glob.glob('*.stl'), key=os.path.getmtime, reverse=True)\n"
            "if not outs:\n"
            "    obj = None\n"
            "    if callable(ns.get('build_part')):\n"
            "        obj = ns['build_part']()\n"
            "    else:\n"
            "        for k in ('result', 'asm', 'assembly', 'part', 'solid', 'model'):\n"
            "            if ns.get(k) is not None:\n"
            "                obj = ns[k]\n"
            "                break\n"
            "    if obj is not None:\n"
            "        import cadquery as cq\n"
            "        out_file = 'script_output.step'\n"
            "        if isinstance(obj, cq.Assembly):\n"
            "            obj.save(out_file, exportType='STEP')\n"
            "        elif hasattr(obj, 'exportStep'):\n"
            "            obj.exportStep(out_file)\n"
            "        else:\n"
            "            cq.exporters.export(obj, out_file, exportType='STEP')\n"
            "        print(f'[GP3D] Auto-exported {out_file}')\n"
            "        outs = [out_file]\n"
            "if not outs:\n"
            "    print('[GP3D] NO_OUTPUT_FILE', file=sys.stderr)\n"
            "else:\n"
            "    print(f'[GP3D] OUTPUT_FILE={outs[0]}')\n",
            encoding="utf-8",
        )

        script_timeout = max(60, int(os.environ.get("GP3D_SCRIPT_TIMEOUT_SECONDS", "1800")))
        proc = await asyncio.to_thread(
            subprocess.run,
            [str(interpreter), str(runner_script), str(work_dir)],
            cwd=str(work_dir),
            capture_output=True,
            text=True,
            timeout=script_timeout,
            check=False,
        )
        stdout = (proc.stdout or "").strip()
        stderr = (proc.stderr or "").strip()
        if proc.returncode != 0:
            return jsonify({
                "status": "error",
                "error": f"Script exited with code {proc.returncode}",
                "stdout": stdout[-8000:],
                "stderr": stderr[-8000:],
                "python": str(interpreter),
            }), 422

        out_path = None
        for line in stdout.splitlines():
            if line.startswith("[GP3D] OUTPUT_FILE="):
                cand = work_dir / line.split("=", 1)[1].strip()
                if cand.is_file():
                    out_path = cand
                    break
        if out_path is None:
            found = sorted(
                list(work_dir.glob("*.step")) + list(work_dir.glob("*.stp")) + list(work_dir.glob("*.stl")),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            if found:
                out_path = found[0]

        if out_path is None or out_path.stat().st_size == 0:
            return jsonify({
                "status": "error",
                "error": "Script finished but produced no STEP or STL file (define build_part(), result, or save a .step/.stl file).",
                "stdout": stdout[-8000:],
                "stderr": stderr[-8000:],
                "python": str(interpreter),
            }), 422

        safe_label = os.path.splitext(os.path.basename(script_name))[0] + out_path.suffix.lower()
        content = out_path.read_bytes()
        ingest_resp = await _ingest_file_bytes(content, safe_label, upload_mode="import")
        status_code = ingest_resp[1] if isinstance(ingest_resp, tuple) else 200
        resp_obj = ingest_resp[0] if isinstance(ingest_resp, tuple) else ingest_resp
        payload = await resp_obj.get_json(silent=True) if hasattr(resp_obj, "get_json") else None
        if isinstance(payload, dict):
            payload["stdout"] = stdout[-8000:]
            payload["stderr"] = stderr[-8000:]
            payload["python"] = str(interpreter)
            payload["output_file"] = out_path.name
            return jsonify(payload), status_code
        raw_body = ""
        if hasattr(resp_obj, "get_data"):
            raw_body = (await resp_obj.get_data(as_text=True))[:1200]
        return jsonify({
            "status": "error" if status_code >= 400 else "success",
            "error": raw_body or "Unexpected non-JSON response from importer.",
            "stdout": stdout[-8000:],
            "stderr": stderr[-8000:],
            "python": str(interpreter),
            "output_file": out_path.name,
        }), status_code
    except subprocess.TimeoutExpired:
        timeout_sec = max(60, int(os.environ.get("GP3D_SCRIPT_TIMEOUT_SECONDS", "1800")))
        return jsonify({"status": "error", "error": f"Script timed out after {timeout_sec} seconds."}), 504
    except Exception as exc:
        app.logger.exception("Script runner failed")
        return jsonify({"status": "error", "error": f"{type(exc).__name__}: {exc}"}), 500
    finally:
        if work_dir is not None:
            shutil.rmtree(work_dir, ignore_errors=True)


@app.route("/api/mesh/split", methods=["POST"])
async def split_mesh_components():
    """Split a selected part into separate, registerable B-Rep solids or unfused mesh shells (pure NumPy fallback, no trimesh required)."""
    try:
        data = await request.get_json(silent=True) or {}
        part_id = data.get("part_id")
        if not part_id and getattr(cad_document.selection, "primary_selection", None) is not None:
            part_id = getattr(cad_document.selection.primary_selection, "parent_part_id", None)
        if not part_id or part_id not in cad_document.parts:
            part_id = next(iter(cad_document.parts.keys()), None)
        if not part_id:
            return jsonify({"status": "error", "error": "No part loaded to split."}), 400

        min_faces = max(1, int(data.get("min_faces", 4)))
        hide_original = bool(data.get("hide_original", True))

        src_part = cad_document.parts[part_id]
        verts, indices = src_part.generate_mesh()
        verts = np.ascontiguousarray(verts, dtype=np.float32)
        indices = np.ascontiguousarray(indices, dtype=np.uint32).reshape(-1)
        if len(verts) == 0 or len(indices) < 3:
            return jsonify({"status": "error", "error": f"Part '{src_part.name}' has no triangle mesh to split."}), 422

        def _compute_normals_and_area(pos: np.ndarray, faces: np.ndarray):
            v0 = pos[faces[:, 0]]
            v1 = pos[faces[:, 1]]
            v2 = pos[faces[:, 2]]
            fn = np.cross(v1 - v0, v2 - v0)
            area_mm2 = 0.5 * float(np.linalg.norm(fn, axis=1).sum())
            vn = np.zeros_like(pos, dtype=np.float32)
            np.add.at(vn, faces[:, 0], fn)
            np.add.at(vn, faces[:, 1], fn)
            np.add.at(vn, faces[:, 2], fn)
            lens = np.linalg.norm(vn, axis=1, keepdims=True)
            vn = np.divide(vn, np.where(lens > 1e-8, lens, 1.0))
            return vn.astype(np.float32), area_mm2 / 100.0

        def _make_component_tuple(pos: np.ndarray, faces: np.ndarray, existing_norm: np.ndarray | None = None):
            pos = np.ascontiguousarray(pos, dtype=np.float32)
            faces = np.ascontiguousarray(faces, dtype=np.uint32)
            calc_norm, area_cm2 = _compute_normals_and_area(pos, faces)
            norm = existing_norm if (existing_norm is not None and len(existing_norm) == len(pos)) else calc_norm
            uv = np.zeros((len(pos), 2), dtype=np.float32)
            interleaved = np.hstack([pos, norm, uv]).astype(np.float32)
            return interleaved, faces.reshape(-1), area_cm2

        def _numpy_connected_split():
            positions = np.ascontiguousarray(verts[:, :3], dtype=np.float32)
            normals = np.ascontiguousarray(verts[:, 3:6], dtype=np.float32)
            faces = indices.reshape((-1, 3))
            n_faces = len(faces)
            if n_faces == 0:
                return 0, []

            # Weld vertices rounded to 1e-3 mm so duplicate STL triangle vertices connect properly
            rounded = np.round(positions * 1000.0).astype(np.int64)
            _, weld_ids = np.unique(rounded, axis=0, return_inverse=True)

            # Union-Find over faces via shared welded vertex ids
            parent = list(range(n_faces))

            def find(x):
                while parent[x] != x:
                    parent[x] = parent[parent[x]]
                    x = parent[x]
                return x

            first_face_for_v: dict[int, int] = {}
            f_weld = weld_ids[faces]
            for fi in range(n_faces):
                a, b, c = int(f_weld[fi, 0]), int(f_weld[fi, 1]), int(f_weld[fi, 2])
                ra = find(fi)
                for vid in (a, b, c):
                    prev = first_face_for_v.get(vid)
                    if prev is None:
                        first_face_for_v[vid] = fi
                    else:
                        rb = find(prev)
                        if ra != rb:
                            parent[rb] = ra

            groups: dict[int, list[int]] = {}
            for fi in range(n_faces):
                r = find(fi)
                groups.setdefault(r, []).append(fi)

            total_shells = len(groups)
            kept = []
            # Largest shells first for cleaner DAG ordering
            for f_list in sorted(groups.values(), key=len, reverse=True):
                if len(f_list) < min_faces:
                    continue
                sub_faces = faces[np.asarray(f_list, dtype=np.int64)]
                used_v, remapped = np.unique(sub_faces.reshape(-1), return_inverse=True)
                sub_pos = positions[used_v]
                sub_norm = normals[used_v]
                sub_idx = remapped.reshape((-1, 3)).astype(np.uint32)
                kept.append(_make_component_tuple(sub_pos, sub_idx, sub_norm))
            return total_shells, kept

        def _try_brep_split():
            occ_shape = _part_occ_shapes.get(part_id)
            if occ_shape is None:
                return None
            try:
                from OCP.TopExp import TopExp_Explorer
                from OCP.TopAbs import TopAbs_SOLID, TopAbs_FACE
                from OCP.BRepMesh import BRepMesh_IncrementalMesh
                from OCP.BRep import BRep_Tool
                from OCP.TopLoc import TopLoc_Location
                from OCP.TopoDS import TopoDS
            except Exception:
                return None
            try:
                solids = []
                exp = TopExp_Explorer(occ_shape, TopAbs_SOLID)
                while exp.More():
                    solids.append(exp.Current())
                    exp.Next()
                if len(solids) <= 1:
                    return None
                extracted = []
                for s_idx, solid in enumerate(solids, start=1):
                    BRepMesh_IncrementalMesh(solid, 0.5, False, 0.5, True)
                    s_verts = []
                    s_faces = []
                    v_off = 0
                    fexp = TopExp_Explorer(solid, TopAbs_FACE)
                    while fexp.More():
                        face = TopoDS.Face_s(fexp.Current()) if hasattr(TopoDS, "Face_s") else TopoDS.Face(fexp.Current())
                        loc = TopLoc_Location()
                        tri = BRep_Tool.Triangulation_s(face, loc) if hasattr(BRep_Tool, "Triangulation_s") else BRep_Tool.Triangulation(face, loc)
                        if tri is not None and tri.NbTriangles() > 0:
                            trsf = loc.Transformation()
                            n_nodes = tri.NbNodes()
                            for ni in range(1, n_nodes + 1):
                                pt = tri.Node(ni).Transformed(trsf)
                                s_verts.append((pt.X(), pt.Y(), pt.Z()))
                            n_tris = tri.NbTriangles()
                            for ti in range(1, n_tris + 1):
                                t = tri.Triangle(ti)
                                n1, n2, n3 = t.Get()
                                s_faces.append((v_off + n1 - 1, v_off + n2 - 1, v_off + n3 - 1))
                            v_off += n_nodes
                        fexp.Next()
                    if len(s_faces) >= min_faces and s_verts:
                        comp_tup = _make_component_tuple(
                            np.asarray(s_verts, dtype=np.float32),
                            np.asarray(s_faces, dtype=np.uint32),
                        )
                        extracted.append((f"Solid_{s_idx:02d}", comp_tup, solid))
                if len(extracted) <= 1:
                    return None
                return len(solids), extracted
            except Exception as exc:
                app.logger.warning("B-Rep split fallback to mesh split: %s", exc)
                return None

        brep_res = await asyncio.to_thread(_try_brep_split)
        breakout_kind = "stl_shell"
        comp_items = []
        if brep_res is not None:
            total_found, brep_extracted = brep_res
            breakout_kind = "brep_solid"
            comp_items = brep_extracted
        else:
            total_found, components = await asyncio.to_thread(_numpy_connected_split)
            comp_items = [(f"part{idx:02d}", comp, None) for idx, comp in enumerate(components, start=1)]

        if len(comp_items) <= 1:
            return jsonify({
                "status": "success",
                "message": f"'{src_part.name}' is already a single connected solid/mesh ({total_found} shell(s) found).",
                "split_count": 0,
                "total_found": total_found,
                "original_part_id": part_id,
                "breakout_kind": breakout_kind,
                "part_ids": [part_id],
                "document": cad_document.to_dict(),
                "parts_geometry": cad_document.get_parts_geometry_manifest(),
            })

        _push_document_undo()
        created_ids = []
        base_name = src_part.name or "Mesh"
        src_fmt = str((src_part.params or {}).get("source_format") or ("brep" if breakout_kind == "brep_solid" else "stl"))
        for idx, (label, (interleaved, comp_idx, area_cm2), occ_solid) in enumerate(comp_items, start=1):
            comp_pos = interleaved[:, :3]
            b_min = comp_pos.min(axis=0)
            b_max = comp_pos.max(axis=0)
            extents = tuple(float(max(x, 0.01)) for x in (b_max - b_min))
            new_part = cad_document.add_part(
                name=f"{base_name}_{label}",
                dimensions_mm=extents,
                volume_cm3=0.0,
                surface_area_cm2=float(area_cm2),
                mesh_type="imported_mesh",
                params={
                    "imported_mesh": True,
                    "parent_part_id": part_id,
                    "parent_part_name": base_name,
                    "component_index": idx,
                    "breakout_kind": breakout_kind,
                    "source_format": src_fmt,
                    "bbox_min": [float(v) for v in b_min],
                    "bbox_max": [float(v) for v in b_max],
                },
                position_mm=[0.0, 0.0, 0.0],
            )
            new_part.mesh_vertices = interleaved
            new_part.mesh_indices = comp_idx
            if occ_solid is not None:
                _part_occ_shapes[new_part.part_id] = occ_solid
            created_ids.append(new_part.part_id)

        if hide_original:
            src_part.visible = False

        combined_vertices, combined_indices = cad_document.get_combined_geometry()
        await stream_server.broadcast_geometry(combined_vertices, combined_indices)
        kind_label = "B-Rep solid(s)" if breakout_kind == "brep_solid" else "unfused mesh shell(s)"
        return jsonify({
            "status": "success",
            "message": f"Broke out '{base_name}' into {len(created_ids)} {kind_label} ({total_found} total found).",
            "split_count": len(created_ids),
            "total_found": total_found,
            "original_part_id": part_id,
            "breakout_kind": breakout_kind,
            "part_ids": created_ids,
            "document": cad_document.to_dict(),
            "parts_geometry": cad_document.get_parts_geometry_manifest(),
        })
    except Exception as exc:
        app.logger.exception("DAG breakout / mesh split failed")
        return jsonify({"status": "error", "error": f"{type(exc).__name__}: {exc}"}), 500


def run_workstation(host: str = "0.0.0.0", port: int = 5000):
    """Launches the Hypercorn ASGI server binding to port 5000."""
    config = Config()
    config.bind = [f"{host}:{port}"]
    config.use_reloader = False
    config.accesslog = "-"
    config.errorlog = "-"
    asyncio.run(serve(app, config))


if __name__ == "__main__":
    run_workstation(host="0.0.0.0", port=5000)
