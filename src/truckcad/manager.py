from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Dict, Iterable, Optional

PROJECT_FORMAT = "truckcad"
SCHEMA_VERSION = 1
CATEGORIES = {
    "Full_Assembly": {"label": "Full Assembly", "prefix": "ASM"},
    "Tires_Wheels": {"label": "Tires & Wheels", "prefix": "TW"},
    "Suspension": {"label": "Suspension", "prefix": "SUS"},
    "Drivetrain": {"label": "Drivetrain", "prefix": "DRV"},
    "Chassis": {"label": "Chassis", "prefix": "CHS"},
    "Body": {"label": "Body", "prefix": "BDY"},
    "Motor_System": {"label": "Motor System", "prefix": "MTR"},
    "Electrical": {"label": "Electrical", "prefix": "ELC"},
    "Interior": {"label": "Interior", "prefix": "INT"},
}
SUPPORTED_SOURCE_EXTENSIONS = {
    ".step", ".stp", ".stl", ".obj", ".3mf", ".glb", ".gltf", ".ply",
    ".igs", ".iges", ".brep", ".fcstd", ".wrl", ".vrml", ".dae",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def slugify(value: str, fallback: str = "TruckCAD_Project") -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "_", str(value or "").strip())
    value = value.strip("._-")
    return value[:72] or fallback


def safe_filename(value: str) -> str:
    name = Path(str(value or "part")).name
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")
    return (name or "part")[:160]


def _json_write(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=False), encoding="utf-8")
    os.replace(tmp, path)


def new_manifest(name: str) -> Dict[str, Any]:
    now = utc_now()
    return {
        "format": PROJECT_FORMAT,
        "schema_version": SCHEMA_VERSION,
        "project_id": slugify(name),
        "project_name": str(name).strip() or "Untitled Truck",
        "created_at": now,
        "modified_at": now,
        "units": {"length": "mm", "mass": "kg", "angle": "deg"},
        "vehicle": {
            "name": str(name).strip() or "Untitled Truck",
            "description": "Parametric vehicle engineering project",
            "coordinate_system": "vehicle_global_mm",
            "origin_definition": "To be established from chassis datums",
        },
        "categories": list(CATEGORIES.keys()),
        "parts": [],
        "assemblies": [
            {"assembly_id": "VEHICLE-ROOT", "name": "Complete Truck", "category": "Vehicle", "children": ["Full_Assembly", "Tires_Wheels", "Suspension", "Drivetrain", "Chassis", "Body", "Motor_System", "Electrical", "Interior"]},
            {"assembly_id": "Full_Assembly", "name": "Full Assembly", "category": "Full_Assembly", "children": []},
            {"assembly_id": "Tires_Wheels", "name": "Tires & Wheels", "category": "Tires_Wheels", "children": []},
            {"assembly_id": "Suspension", "name": "Suspension", "category": "Suspension", "children": []},
            {"assembly_id": "Drivetrain", "name": "Drivetrain", "category": "Drivetrain", "children": ["HM290", "NP205"]},
            {"assembly_id": "HM290", "name": "HM290 Transmission", "category": "Drivetrain", "parent": "Drivetrain", "children": []},
            {"assembly_id": "NP205", "name": "NP205 Transfer Case", "category": "Drivetrain", "parent": "Drivetrain", "children": []},
            {"assembly_id": "Chassis", "name": "Chassis", "category": "Chassis", "children": []},
            {"assembly_id": "Body", "name": "Body", "category": "Body", "children": []},
            {"assembly_id": "Motor_System", "name": "Motor System", "category": "Motor_System", "children": []},
            {"assembly_id": "Electrical", "name": "Electrical", "category": "Electrical", "children": []},
            {"assembly_id": "Interior", "name": "Interior", "category": "Interior", "children": []}
        ],
        "builds": [],
        "project_notes": [
            "Original source files are immutable inputs.",
            "CadQuery source is authoritative for parametric parts.",
            "STEP and display meshes are generated deliverables, not source-of-truth geometry.",
            "All placement coordinates are millimetres unless explicitly declared otherwise.",
        ],
    }


class TruckCADError(RuntimeError):
    pass


class TruckCADManager:
    """Disk-backed TruckCAD project manager; no dependency on the viewport runtime."""

    def __init__(self, root: Optional[str | Path] = None):
        configured = root or os.environ.get("GP3D_TRUCKCAD_ROOT")
        self.root = Path(configured or Path(__file__).resolve().parents[2] / "instance" / "truckcad_projects").expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.active_file = self.root / "active_project.json"

    def _project_dir(self, project_id: str) -> Path:
        pid = slugify(project_id, "")
        if not pid or pid != project_id:
            raise TruckCADError("Invalid project identifier")
        path = (self.root / pid).resolve()
        if self.root not in path.parents:
            raise TruckCADError("Project path escapes TruckCAD root")
        return path

    def _load_manifest(self, project_id: str) -> Dict[str, Any]:
        path = self._project_dir(project_id) / "manifest.json"
        if not path.is_file():
            raise TruckCADError(f"TruckCAD project not found: {project_id}")
        data = json.loads(path.read_text(encoding="utf-8"))
        self._validate_manifest(data)
        return data

    @staticmethod
    def _validate_manifest(data: Dict[str, Any]) -> None:
        if data.get("format") != PROJECT_FORMAT:
            raise TruckCADError("This is not a TruckCAD project")
        version = int(data.get("schema_version", 0))
        if version != SCHEMA_VERSION:
            raise TruckCADError(f"Unsupported TruckCAD schema version: {version}")
        if not isinstance(data.get("parts"), list):
            raise TruckCADError("TruckCAD manifest parts must be a list")

    def create_project(self, name: str, project_id: Optional[str] = None) -> Dict[str, Any]:
        display_name = str(name or "Untitled Truck").strip()[:120] or "Untitled Truck"
        pid = slugify(project_id or display_name)
        project_dir = self._project_dir(pid)
        if project_dir.exists() and (project_dir / "manifest.json").exists():
            raise TruckCADError(f"Project already exists: {pid}")
        project_dir.mkdir(parents=True, exist_ok=True)
        for rel in (
            "source_parts", "cadquery", "assemblies", "generated/STEP", "generated/GLB",
            "generated/optimized", "generated/geometry_cache", "revisions", "reports/inspection",
            "reports/reconstruction", "reports/validation", "reports/BOM", "config",
        ):
            (project_dir / rel).mkdir(parents=True, exist_ok=True)
        manifest = new_manifest(display_name)
        manifest["project_id"] = pid
        _json_write(project_dir / "manifest.json", manifest)
        self._write_default_configs(project_dir, display_name)
        self.set_active_project(pid)
        return self.get_project(pid)

    @staticmethod
    def _write_default_configs(project_dir: Path, name: str) -> None:
        (project_dir / "config" / "vehicle.yaml").write_text(
            f'project_name: "{name.replace(chr(34), "")}"\nlength_units: mm\nmass_units: kg\ncoordinate_system: vehicle_global_mm\n',
            encoding="utf-8",
        )
        (project_dir / "config" / "coordinates.yaml").write_text(
            "units: mm\norigin: [0.0, 0.0, 0.0]\naxes: {x: longitudinal, y: lateral, z: vertical}\nstatus: provisional\n",
            encoding="utf-8",
        )
        (project_dir / "config" / "materials.yaml").write_text(
            "materials: []\n# Add material specifications as validated engineering data becomes available.\n",
            encoding="utf-8",
        )

    def set_active_project(self, project_id: str) -> None:
        manifest = self._load_manifest(project_id)
        # The directory ID is authoritative. This also protects the active pointer
        # when an imported archive is renamed to avoid colliding with an existing project.
        if manifest.get("project_id") != project_id:
            manifest["project_id"] = project_id
            manifest["modified_at"] = utc_now()
            _json_write(self._project_dir(project_id) / "manifest.json", manifest)
        _json_write(self.active_file, {"project_id": project_id, "updated_at": utc_now()})

    def active_project_id(self) -> Optional[str]:
        if not self.active_file.is_file():
            return None
        try:
            pid = json.loads(self.active_file.read_text(encoding="utf-8")).get("project_id")
            if pid and (self._project_dir(pid) / "manifest.json").is_file():
                return pid
        except Exception:
            return None
        return None

    def get_project(self, project_id: Optional[str] = None) -> Dict[str, Any]:
        pid = project_id or self.active_project_id()
        if not pid:
            return {"active": False, "project": None, "categories": self.category_summary([])}
        manifest = self._load_manifest(pid)
        project_dir = self._project_dir(pid)
        self.set_active_project(pid)
        parts = manifest.get("parts", [])
        by_category = {key: 0 for key in CATEGORIES}
        states: Dict[str, int] = {}
        for part in parts:
            if part.get("category") in by_category:
                by_category[part["category"]] += 1
            state = part.get("state", "RECEIVED")
            states[state] = states.get(state, 0) + 1
        return {
            "active": True,
            "project": manifest,
            "part_count": len(parts),
            "category_counts": by_category,
            "state_counts": states,
            "categories": self.category_summary(parts),
        }

    @staticmethod
    def category_summary(parts: Iterable[Dict[str, Any]]) -> list[Dict[str, Any]]:
        counts = {key: 0 for key in CATEGORIES}
        for part in parts:
            category = part.get("category")
            if category in counts:
                counts[category] += 1
        return [
            {"id": key, "label": meta["label"], "prefix": meta["prefix"], "part_count": counts[key]}
            for key, meta in CATEGORIES.items()
        ]

    def list_projects(self) -> list[Dict[str, Any]]:
        result = []
        for child in sorted(self.root.iterdir()):
            manifest_path = child / "manifest.json"
            if child.is_dir() and manifest_path.is_file():
                try:
                    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                    result.append({
                        "project_id": manifest.get("project_id", child.name),
                        "project_name": manifest.get("project_name", child.name),
                        "modified_at": manifest.get("modified_at"),
                        "part_count": len(manifest.get("parts", [])),
                        "active": manifest.get("project_id") == self.active_project_id(),
                    })
                except Exception:
                    continue
        return result

    def _next_part_id(self, manifest: Dict[str, Any], category: str) -> str:
        prefix = CATEGORIES[category]["prefix"]
        existing = [p.get("part_id", "") for p in manifest.get("parts", [])]
        seq = 1
        while f"{prefix}-{seq:04d}" in existing:
            seq += 1
        return f"{prefix}-{seq:04d}"

    def _attach_part_to_assembly(
        self, manifest: Dict[str, Any], category: str, subcategory: str, part_id: str
    ) -> str:
        """Attach a registered part to its vehicle-system node or named subassembly."""
        assemblies = manifest.setdefault("assemblies", [])
        category_node = next(
            (item for item in assemblies if item.get("assembly_id") == category), None
        )
        if category_node is None:
            category_node = {
                "assembly_id": category,
                "name": CATEGORIES[category]["label"],
                "category": category,
                "children": [],
            }
            assemblies.append(category_node)

        target = category_node
        if subcategory:
            sub_key = slugify(subcategory, "")
            sub_norm = str(subcategory).strip().casefold()
            target = next(
                (
                    item for item in assemblies
                    if item.get("parent") == category
                    and (
                        str(item.get("assembly_id", "")).casefold() == sub_norm
                        or str(item.get("name", "")).strip().casefold() == sub_norm
                        or str(item.get("assembly_id", "")).casefold() == f"{category}_{sub_key}".casefold()
                    )
                ),
                None,
            )
            if target is None:
                base_id = slugify(f"{category}_{sub_key}")
                assembly_id = base_id
                suffix = 2
                existing_ids = {str(item.get("assembly_id")) for item in assemblies}
                while assembly_id in existing_ids:
                    assembly_id = slugify(f"{base_id}_{suffix}")
                    suffix += 1
                target = {
                    "assembly_id": assembly_id,
                    "name": str(subcategory).strip()[:120],
                    "category": category,
                    "parent": category,
                    "children": [],
                }
                assemblies.append(target)
            category_node.setdefault("children", [])
            if target["assembly_id"] not in category_node["children"]:
                category_node["children"].append(target["assembly_id"])

        children = target.setdefault("children", [])
        if part_id not in children:
            children.append(part_id)
        return str(target["assembly_id"])

    def add_source_file(
        self,
        filename: str,
        content: bytes,
        category: str,
        subcategory: str = "",
        project_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        return self.add_source_stream(filename, io.BytesIO(content), category, subcategory, project_id)

    def add_source_stream(
        self,
        filename: str,
        stream,
        category: str,
        subcategory: str = "",
        project_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Copy a source file in bounded chunks and hash it without reading it all into RAM."""
        pid = project_id or self.active_project_id()
        if not pid:
            raise TruckCADError("Create or open a TruckCAD project before importing parts")
        if category not in CATEGORIES:
            raise TruckCADError(f"Unknown TruckCAD category: {category}")
        clean_name = safe_filename(filename)
        ext = Path(clean_name).suffix.lower()
        if ext not in SUPPORTED_SOURCE_EXTENSIONS:
            raise TruckCADError(f"Unsupported source extension: {ext or '(none)'}")
        manifest = self._load_manifest(pid)
        part_id = self._next_part_id(manifest, category)
        sub = slugify(subcategory, "") if subcategory else ""
        rel_dir = Path("source_parts") / category
        if sub:
            rel_dir = rel_dir / sub
        dest_dir = self._project_dir(pid) / rel_dir
        dest_dir.mkdir(parents=True, exist_ok=True)
        rel_file = rel_dir / f"{part_id}_{clean_name}"
        dest = self._project_dir(pid) / rel_file
        if dest.exists():
            raise TruckCADError("Source destination already exists")

        digest = hashlib.sha256()
        total_bytes = 0
        try:
            with dest.open("wb") as output:
                while True:
                    chunk = stream.read(8 * 1024 * 1024)
                    if not chunk:
                        break
                    output.write(chunk)
                    digest.update(chunk)
                    total_bytes += len(chunk)
            if total_bytes <= 0:
                raise TruckCADError("Uploaded source file is empty")
        except Exception:
            try:
                dest.unlink(missing_ok=True)
            except Exception:
                pass
            raise

        now = utc_now()
        record = {
            "part_id": part_id,
            "name": Path(clean_name).stem,
            "category": category,
            "subcategory": sub,
            "assembly_id": None,
            "source_file": rel_file.as_posix(),
            "source_extension": ext,
            "source_bytes": total_bytes,
            "source_sha256": digest.hexdigest(),
            "state": "RECEIVED",
            "revision": "A",
            "created_at": now,
            "modified_at": now,
            "material": None,
            "cadquery_source": None,
            "generated_files": [],
            "inspection": None,
            "revisions": [{"revision": "A", "type": "SOURCE_IMPORT", "file": rel_file.as_posix(), "created_at": now}],
        }
        record["assembly_id"] = self._attach_part_to_assembly(manifest, category, sub, part_id)
        manifest["parts"].append(record)
        manifest["modified_at"] = now
        _json_write(self._project_dir(pid) / "manifest.json", manifest)
        return record

    def get_part(self, part_id: str, project_id: Optional[str] = None) -> Dict[str, Any]:
        pid = project_id or self.active_project_id()
        if not pid:
            raise TruckCADError("No active TruckCAD project")
        manifest = self._load_manifest(pid)
        for part in manifest["parts"]:
            if part.get("part_id") == part_id:
                return part
        raise TruckCADError(f"Part not found: {part_id}")

    def update_part(self, part_id: str, updater, project_id: Optional[str] = None) -> Dict[str, Any]:
        pid = project_id or self.active_project_id()
        if not pid:
            raise TruckCADError("No active TruckCAD project")
        manifest = self._load_manifest(pid)
        for part in manifest["parts"]:
            if part.get("part_id") == part_id:
                updater(part, self._project_dir(pid))
                part["modified_at"] = utc_now()
                manifest["modified_at"] = utc_now()
                _json_write(self._project_dir(pid) / "manifest.json", manifest)
                return part
        raise TruckCADError(f"Part not found: {part_id}")


    def delete_part(self, part_id: str, project_id: Optional[str] = None) -> Dict[str, Any]:
        """Remove a part record from manifest, unlink from assemblies, and delete project-local files."""
        pid = project_id or self.active_project_id()
        if not pid:
            raise TruckCADError("No active TruckCAD project")
        manifest = self._load_manifest(pid)
        base = self._project_dir(pid)
        target = None
        remaining = []
        for part in manifest.get("parts", []):
            if part.get("part_id") == part_id and target is None:
                target = part
            else:
                remaining.append(part)
        if target is None:
            raise TruckCADError(f"Part not found: {part_id}")

        # Collect candidate files strictly inside the project directory.
        rel_paths = []
        if target.get("source_file"):
            rel_paths.append(target["source_file"])
        for gen in target.get("generated_files") or []:
            if isinstance(gen, dict):
                if gen.get("file"):
                    rel_paths.append(gen["file"])
                if gen.get("report"):
                    rel_paths.append(gen["report"])
        for rev in target.get("revisions") or []:
            if isinstance(rev, dict):
                if rev.get("file"):
                    rel_paths.append(rev["file"])
                if rev.get("report"):
                    rel_paths.append(rev["report"])
        rel_paths.append(f"reports/inspection/{part_id}_inspection.json")

        removed_files = []
        seen = set()
        for rel_str in rel_paths:
            if not rel_str or rel_str in seen:
                continue
            seen.add(rel_str)
            try:
                rel = PurePosixPath(str(rel_str))
                if rel.is_absolute() or ".." in rel.parts:
                    continue
                path = (base / Path(*rel.parts)).resolve()
                if base in path.parents and path.is_file():
                    path.unlink()
                    removed_files.append(rel_str)
            except OSError:
                continue

        # Remove part_id from assembly children lists.
        for asm in manifest.get("assemblies") or []:
            children = asm.get("children")
            if isinstance(children, list) and part_id in children:
                asm["children"] = [c for c in children if c != part_id]

        manifest["parts"] = remaining
        manifest["modified_at"] = utc_now()
        _json_write(base / "manifest.json", manifest)
        return {"deleted_part": target, "removed_files": removed_files}

    def source_path(self, part_id: str, project_id: Optional[str] = None) -> Path:
        pid = project_id or self.active_project_id()
        part = self.get_part(part_id, pid)
        base = self._project_dir(pid)
        rel = PurePosixPath(part["source_file"])
        if rel.is_absolute() or ".." in rel.parts:
            raise TruckCADError("Unsafe source path in manifest")
        path = (base / Path(*rel.parts)).resolve()
        if base not in path.parents or not path.is_file():
            raise TruckCADError("Part source file is missing or outside the project")
        return path

    def project_archive(self, project_id: Optional[str] = None) -> Path:
        pid = project_id or self.active_project_id()
        if not pid:
            raise TruckCADError("No active TruckCAD project")
        project_dir = self._project_dir(pid)
        self._load_manifest(pid)
        archive_dir = self.root / "exports"
        archive_dir.mkdir(parents=True, exist_ok=True)
        archive_path = archive_dir / f"{pid}.truckcad"
        temp_path = archive_path.with_suffix(".truckcad.tmp")
        with zipfile.ZipFile(temp_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for path in sorted(project_dir.rglob("*")):
                if path.is_file() and not path.name.endswith(".tmp"):
                    zf.write(path, path.relative_to(project_dir).as_posix())
        os.replace(temp_path, archive_path)
        return archive_path

    def open_archive(self, archive_path: str | Path) -> Dict[str, Any]:
        archive = Path(archive_path)
        if not zipfile.is_zipfile(archive):
            raise TruckCADError("The selected file is not a valid .truckcad archive")
        with zipfile.ZipFile(archive, "r") as zf:
            infos = zf.infolist()
            total_uncompressed = sum(info.file_size for info in infos)
            if len(infos) > 20000 or total_uncompressed > 4 * 1024 * 1024 * 1024:
                raise TruckCADError("TruckCAD archive exceeds safe extraction limits")
            manifest_infos = [i for i in infos if i.filename == "manifest.json"]
            if len(manifest_infos) != 1:
                raise TruckCADError("TruckCAD archive must contain exactly one root manifest.json")
            manifest_data = json.loads(zf.read(manifest_infos[0]).decode("utf-8"))
            self._validate_manifest(manifest_data)
            pid = slugify(str(manifest_data.get("project_id") or manifest_data.get("project_name")))
            dest = self._project_dir(pid)
            if dest.exists():
                pid = f"{pid}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f')}"
                manifest_data["project_id"] = pid
                dest = self._project_dir(pid)
            temp_dest = Path(tempfile.mkdtemp(prefix="truckcad_open_", dir=self.root))
            try:
                for info in infos:
                    raw = PurePosixPath(info.filename)
                    if raw.is_absolute() or ".." in raw.parts or not raw.parts:
                        raise TruckCADError(f"Unsafe archive member path: {info.filename}")
                    if info.is_dir():
                        continue
                    target = (temp_dest / Path(*raw.parts)).resolve()
                    if temp_dest.resolve() not in target.parents:
                        raise TruckCADError("Archive member escapes extraction directory")
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(info, "r") as src, target.open("wb") as dst:
                        shutil.copyfileobj(src, dst)
                staged_manifest = temp_dest / "manifest.json"
                staged_data = json.loads(staged_manifest.read_text(encoding="utf-8"))
                self._validate_manifest(staged_data)
                # Always synchronize the manifest's identity with the destination.
                # In particular, an archive whose project_id already exists gets a
                # collision-safe new directory and must not reactivate the old project.
                staged_data["project_id"] = pid
                staged_data["modified_at"] = utc_now()
                _json_write(staged_manifest, staged_data)
                os.replace(temp_dest, dest)
            except Exception:
                shutil.rmtree(temp_dest, ignore_errors=True)
                raise
        self.set_active_project(pid)
        return self.get_project(pid)

    def project_file_path(self, relative_path: str, project_id: Optional[str] = None) -> Path:
        pid = project_id or self.active_project_id()
        if not pid:
            raise TruckCADError("No active TruckCAD project")
        base = self._project_dir(pid)
        rel = PurePosixPath(relative_path)
        if rel.is_absolute() or ".." in rel.parts:
            raise TruckCADError("Unsafe project-relative path")
        target = (base / Path(*rel.parts)).resolve()
        if base not in target.parents:
            raise TruckCADError("Project path escapes project directory")
        target.parent.mkdir(parents=True, exist_ok=True)
        return target
