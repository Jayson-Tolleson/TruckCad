import unittest

import numpy as np

from src.core.document import (
    CADDocument,
    FeatureNode,
    ShapeType,
    TopologyReference,
)


class DocumentDuplicateTests(unittest.TestCase):
    def test_duplicate_creates_independent_part_mesh_topology_and_dag(self):
        document = CADDocument()
        source = document.parts["part_001"]
        source.position_mm = [10.0, 20.0, 30.0]
        source.rotation_deg = [12.0, 23.0, 34.0]
        source.scale = [1.1, 0.9, 1.2]
        source.material = "Aluminum 6061-T6"
        source.params["custom_marker"] = {"value": 42}
        source.mesh_vertices = np.array([
            [-1, -1, 0, 0, 0, 1, 0, 0],
            [1, -1, 0, 0, 0, 1, 1, 0],
            [0, 1, 0, 0, 0, 1, 0.5, 1],
        ], dtype=np.float32)
        source.mesh_indices = np.array([0, 1, 2], dtype=np.uint32)

        root_feature_id = next(iter(source.feature_dag.nodes))
        source.feature_dag.add_feature(FeatureNode(
            feature_id="feat_source_filleted",
            name="Fillet",
            feature_type="FEATURE_FILLET",
            parameters={"radius_mm": 4.0},
            dependencies=[root_feature_id],
        ))
        old_face_uid = TopologyReference.generate_uid(
            source.part_id, ShapeType.FACE, 0, "test_face"
        )
        source.topology_map[old_face_uid] = TopologyReference(
            entity_uid=old_face_uid,
            parent_part_id=source.part_id,
            shape_type=ShapeType.FACE,
            historical_ancestry=[source.part_id],
            geometric_context={"area_mm2": 100.0},
        )

        duplicated = document.duplicate_part(source.part_id, [50.0, 0.0, 0.0])

        self.assertNotEqual(duplicated.part_id, source.part_id)
        self.assertEqual(duplicated.position_mm, [60.0, 20.0, 30.0])
        self.assertEqual(duplicated.rotation_deg, source.rotation_deg)
        self.assertEqual(duplicated.scale, source.scale)
        self.assertEqual(duplicated.material, source.material)
        self.assertEqual(duplicated.params["custom_marker"], {"value": 42})
        self.assertEqual(duplicated.params["duplicate_of_part_id"], source.part_id)
        self.assertIsNot(duplicated.mesh_vertices, source.mesh_vertices)
        self.assertIsNot(duplicated.mesh_indices, source.mesh_indices)
        np.testing.assert_array_equal(duplicated.mesh_vertices, source.mesh_vertices)
        np.testing.assert_array_equal(duplicated.mesh_indices, source.mesh_indices)
        source_world, source_indices = source.generate_mesh()
        duplicate_world, duplicate_indices = duplicated.generate_mesh()
        np.testing.assert_array_equal(duplicate_indices, source_indices)
        np.testing.assert_allclose(duplicate_world[:, :3] - source_world[:, :3], np.tile([50.0, 0.0, 0.0], (len(source_world), 1)), atol=1e-5)

        self.assertNotIn(old_face_uid, duplicated.topology_map)
        copied_face = next(ref for ref in duplicated.topology_map.values() if ref.shape_type == ShapeType.FACE)
        self.assertEqual(copied_face.parent_part_id, duplicated.part_id)
        self.assertIn(source.part_id, copied_face.historical_ancestry)

        source_feature_ids = set(source.feature_dag.nodes)
        copied_feature_ids = set(duplicated.feature_dag.nodes)
        self.assertTrue(source_feature_ids.isdisjoint(copied_feature_ids))
        copy_nodes = [node for node in duplicated.feature_dag.nodes.values() if node.feature_type == "FEATURE_COPY"]
        self.assertEqual(len(copy_nodes), 1)
        self.assertEqual(copy_nodes[0].parameters["source_part_id"], source.part_id)
        self.assertIn("feat_source_filleted_copy_" + duplicated.part_id, copied_feature_ids)

        self.assertIsNotNone(document.selection.primary_selection)
        self.assertEqual(document.selection.primary_selection.parent_part_id, duplicated.part_id)

    def test_duplicate_rejects_unknown_source_and_invalid_offset(self):
        document = CADDocument()
        with self.assertRaisesRegex(KeyError, "missing part"):
            document.duplicate_part("does-not-exist")
        with self.assertRaisesRegex(ValueError, "exactly three"):
            document.duplicate_part("part_001", [1.0, 2.0])
        with self.assertRaisesRegex(ValueError, "finite"):
            document.duplicate_part("part_001", [float("nan"), 0.0, 0.0])


if __name__ == "__main__":
    unittest.main()
