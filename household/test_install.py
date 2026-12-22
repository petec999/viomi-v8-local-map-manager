"""Test fingerprint checks in a temporary tree."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from check_install import sha256, verify


class Reference(unittest.TestCase):
    def test_compare(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            hashes = {"app.py": sha256(b"example").hexdigest()}
            app = root / "app.py"
            with self.assertRaises(ValueError):
                verify(root, hashes)
            app.write_bytes(b"example")
            self.assertEqual(verify(root, hashes), 1)
            app.write_bytes(b"diff")
            with self.assertRaises(ValueError):
                verify(root, hashes)
            app.rename(root / "real")
            app.symlink_to(root / "real")
            with self.assertRaisesRegex(ValueError, "Symlink"):
                verify(root, hashes)
            pending = root / "viomi-map-manager/floor-control/pending.json"
            pending.parent.mkdir(parents=True)
            pending.touch()
            with self.assertRaisesRegex(ValueError, "pending"):
                verify(root, hashes)


if __name__ == "__main__":
    unittest.main()
