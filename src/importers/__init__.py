import os
from typing import Dict, Optional, Type

from src.importers.base import BaseImporter, ImportResult, PlanarLoop
from src.importers.occt_importer import OCCTImporter
from src.importers.trimesh_importer import TrimeshImporter
from src.importers.xbf_importer import XBFImporter

__all__ = [
    "BaseImporter",
    "ImportResult",
    "PlanarLoop",
    "OCCTImporter",
    "TrimeshImporter",
    "XBFImporter",
    "get_importer_for_extension",
    "ingest_cad_file",
]

# Extension mapping registry
_IMPORTER_REGISTRY: Dict[str, Type[BaseImporter]] = {}

for _cls in (OCCTImporter, TrimeshImporter, XBFImporter):
    _instance = _cls()
    for _ext in _instance.supported_extensions():
        _IMPORTER_REGISTRY[_ext.lower()] = _cls


def get_importer_for_extension(ext: str) -> BaseImporter:
    """
    Returns the appropriate BaseImporter instance for a given file extension.
    Defaults to TrimeshImporter if extension is unrecognized.
    """
    clean_ext = ("." + ext.lstrip(".")).lower()
    importer_cls = _IMPORTER_REGISTRY.get(clean_ext, TrimeshImporter)
    return importer_cls()


def ingest_cad_file(file_path: str, **kwargs) -> ImportResult:
    """
    Universal entrypoint to ingest any CAD or polygonal mesh file from disk.
    """
    ext = os.path.splitext(file_path)[1].lower()
    importer = get_importer_for_extension(ext)
    return importer.import_file(file_path, **kwargs)
