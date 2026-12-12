import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts.phase10.reviewer_preflight import _check_bundle_manifest


class TrustedReviewerManifestTests(unittest.TestCase):
    def _fixture(self, root):
        (root / "data/raw").mkdir(parents=True)
        (root / "data/processed").mkdir(parents=True)
        files = (root / "data/raw/capture.json", root / "data/processed/store.sqlite")
        for path, content in zip(files, (b"raw capture", b"processed database")):
            path.write_bytes(content)
        manifest = root / "owner.sha256"
        entries = [f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.relative_to(root).as_posix()}"
                   for path in files]
        manifest.write_text("\n".join(entries) + "\n", encoding="utf-8")
        digest = hashlib.sha256(manifest.read_bytes()).hexdigest()
        return manifest, digest

    def test_verifies_owner_digest_hashes_and_exact_data_tree_coverage(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest, digest = self._fixture(root)
            with patch("scripts.phase10.reviewer_preflight.ROOT", root):
                result = _check_bundle_manifest(manifest, digest)
            self.assertEqual(result["status"], "pass")
            self.assertTrue(result["exact_required_file_coverage"])

    def test_rejects_locally_changed_manifest_without_matching_trust_digest(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest, _ = self._fixture(root)
            with patch("scripts.phase10.reviewer_preflight.ROOT", root):
                result = _check_bundle_manifest(manifest, "0" * 64)
            self.assertEqual(result["status"], "blocked")

    def test_rejects_missing_or_unlisted_data_entries(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest, digest = self._fixture(root)
            lines = manifest.read_text(encoding="utf-8").splitlines()
            manifest.write_text(lines[0] + "\n", encoding="utf-8")
            changed_digest = hashlib.sha256(manifest.read_bytes()).hexdigest()
            with patch("scripts.phase10.reviewer_preflight.ROOT", root):
                duplicate = _check_bundle_manifest(manifest, changed_digest)
            self.assertEqual(duplicate["status"], "fail")
            self.assertFalse(duplicate["exact_required_file_coverage"])

            manifest.write_text("\n".join(lines + [lines[0]]) + "\n", encoding="utf-8")
            changed_digest = hashlib.sha256(manifest.read_bytes()).hexdigest()
            with patch("scripts.phase10.reviewer_preflight.ROOT", root):
                duplicated_path = _check_bundle_manifest(manifest, changed_digest)
            self.assertEqual(duplicated_path["status"], "fail")
            self.assertFalse(duplicated_path["exact_required_file_coverage"])

            extra = root / "extra.txt"
            extra.write_text("unlisted", encoding="utf-8")
            content = manifest.read_text(encoding="utf-8")
            content += f"{hashlib.sha256(extra.read_bytes()).hexdigest()}  extra.txt\n"
            manifest.write_text(content, encoding="utf-8")
            changed_digest = hashlib.sha256(manifest.read_bytes()).hexdigest()
            with patch("scripts.phase10.reviewer_preflight.ROOT", root):
                unlisted = _check_bundle_manifest(manifest, changed_digest)
            self.assertEqual(unlisted["status"], "fail")
            self.assertFalse(unlisted["exact_required_file_coverage"])


if __name__ == "__main__":
    unittest.main()
