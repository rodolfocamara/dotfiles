"""Testes isolados, sem rede, credenciais ou alterações no home."""
import contextlib
import hashlib
import io
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

from packaging.version import Version

ROOT = Path(__file__).resolve().parents[1]
module = runpy.run_path(str(ROOT / "dot_local/bin/executable_pc-update-extras"))
cli = module["cli"]
replace = module["replace"]
OLD = Version("3.1.0")
NEW = Version("3.2.0")


class UpdateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.path = root / "cosign"
        self.path.write_bytes(b"old")
        self.output = io.StringIO()
        self.enterContext(contextlib.redirect_stdout(self.output))
        self.enterContext(patch.dict(cli.__globals__, BIN=root, STATE=root / "state",
                                     version=lambda *_: OLD, release=lambda _: NEW))
        self.enterContext(patch("platform.machine", return_value="x86_64"))

    def test_dry_run(self):
        cli("cosign", False, [])
        self.assertIn("plan", self.output.getvalue())
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_hold_and_major(self):
        cli("cosign", True, ["cosign"])
        with patch.dict(cli.__globals__, release=lambda _: Version("4.0.0")):
            cli("cosign", True, [])
        self.assertEqual(self.output.getvalue().count("pending"), 2)
        self.assertEqual(self.path.read_bytes(), b"old")

    def test_digest_and_version(self):
        url = "https://github.com/sigstore/cosign/releases/download/v3.2.0/cosign-linux-amd64"
        asset = dict(name="cosign-linux-amd64", browser_download_url=url, digest="invalid")
        data = dict(tag_name="v3.2.0", draft=False, prerelease=False, assets=[asset])
        with patch.dict(cli.__globals__, api=lambda _: data, get=lambda _: io.BytesIO(b"new")):
            with self.assertRaises(ValueError):
                replace(self.path, OLD, NEW, True)
            asset["digest"] = "sha256:" + hashlib.sha256(b"new").hexdigest()
            with self.assertRaises(ValueError):
                replace(self.path, OLD, NEW, True)
            self.assertEqual(self.path.read_bytes(), b"old")
            with patch.dict(cli.__globals__, version=lambda *_: NEW):
                replace(self.path, OLD, NEW, True)
            self.assertEqual(self.path.read_bytes(), b"new")
            backups = self.path.parent.glob("state/backups/*/cosign")
            self.assertEqual(next(backups).read_bytes(), b"old")


if __name__ == "__main__":
    unittest.main()
