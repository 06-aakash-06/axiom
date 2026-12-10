import json
import unittest
from types import SimpleNamespace

from src.axiom.semantic_tools import SemanticTools


class CompactSemanticWorkspaceTests(unittest.TestCase):
    def test_short_handles_retain_full_bindings_outside_model_view(self):
        tools = SemanticTools(
            SimpleNamespace(projection_id="projection:fixture"), "run:fixture",
            compact_workspace=True,
        )
        full_term_id = "term:private-native-identity"
        full_evidence_id = "evidence:private-capture-digest"
        view = tools.model_view({
            "term_id": full_term_id,
            "dataset": "kerala_des",
            "namespace": "private-namespace",
            "native_code": "private-native-code",
            "capture_id": "private-capture",
            "series_id": "private-series",
            "descriptor_digest": "private-descriptor-digest",
            "label": "Tomato (Kg.)",
            "measure": "price",
            "unit": "INR/kg",
            "attributes": [
                ["measurements", "[\"price\"]"],
                ["units", "[\"INR/kg\"]"],
                ["internal_admin_field", "omit"],
            ],
            "evidence_id": full_evidence_id,
            "locator": "private-source-locator",
            "digest": "private-evidence-digest",
        })
        serialized = json.dumps(view)
        self.assertEqual(view["publisher"], "Kerala DES state prices")
        self.assertEqual(view["term_handle"], "T0")
        self.assertEqual(view["evidence_handle"], "E0")
        self.assertEqual(view["attributes"], {
            "measurements": ["price"], "units": ["INR/kg"],
        })
        for private_value in (
            full_term_id, full_evidence_id, "private-native-code", "private-capture",
            "private-series", "private-descriptor-digest", "private-source-locator",
        ):
            self.assertNotIn(private_value, serialized)
        self.assertEqual(tools.resolve_term_handle("T0"), full_term_id)
        self.assertEqual(tools._reverse["evidence"]["E0"], full_evidence_id)

    def test_full_identity_view_remains_compatible_by_default(self):
        tools = SemanticTools(SimpleNamespace(projection_id="projection:fixture"), "run:fixture")
        view = tools.model_view({"term_id": "term:fixture", "native_code": "native-17"})
        self.assertEqual(view, {"term_handle": "T0", "native_code": "native-17"})


if __name__ == "__main__":
    unittest.main()
