import json
import os
import pathlib
import tempfile
import unittest

import bundle
import validate

TESTS = b'[{"measure": "gain_db", "expect": -6.0, "within": 0.01}]'


class Validate(unittest.TestCase):
    def test_hash_vector_shared_with_arc_and_the_library(self):
        self.assertEqual(bundle.content_hash({"a.jsfx": b"desc:x\n", "tests.json": b"[]"}),
                         "b62d21e67d1b8d2203b92a86995f4ef9742a1b61d8b564fad68a0de7766fce06")

    def write(self, root, jsfx=b"desc:x\n", version="1.0.0"):
        d = pathlib.Path(root, "plugins", "air-lift", version)
        d.mkdir(parents=True)
        files = {"air-lift.jsfx": jsfx, "tests.json": TESTS}
        manifest = {"id": "air-lift", "version": "1.0.0", "kind": "jsfx", "summary": "Adds air", "jobs": ["air"],
                    "licence": "MIT+arc", "sha256": bundle.content_hash({"air-lift.jsfx": b"desc:x\n", "tests.json": TESTS})}
        for name, data in dict(files, **{"plugin.json": json.dumps(manifest).encode(), "results.json": b"{}"}).items():
            (d / name).write_bytes(data)
        return d

    def test_a_good_directory_passes_and_a_tampered_one_fails(self):
        with tempfile.TemporaryDirectory() as root:
            validate.check_dir(self.write(root))
        with tempfile.TemporaryDirectory() as root, self.assertRaises(bundle.Invalid):
            validate.check_dir(self.write(root, jsfx=b"desc:y\n"))
        with tempfile.TemporaryDirectory() as root, self.assertRaises(bundle.Invalid):
            validate.check_dir(self.write(root, version="2.0.0"))


if __name__ == "__main__":
    unittest.main()
