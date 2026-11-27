"""Check every plugin directory a pull request adds: python3 tools/validate.py BASE_REF"""
import json
import pathlib
import subprocess
import sys

import bundle

RESULTS = "results.json"


def check_dir(path):
    plugin_id, version = path.parts[-2], path.parts[-1]
    files = {f.name: f.read_bytes() for f in path.iterdir()}
    if RESULTS not in files:
        raise bundle.Invalid("results.json is missing")
    json.loads(files.pop(RESULTS))
    if bundle.MANIFEST not in files:
        raise bundle.Invalid("plugin.json is missing")
    manifest = json.loads(files[bundle.MANIFEST])
    bundle.check(manifest, files)
    if (manifest["id"], manifest["version"]) != (plugin_id, version):
        raise bundle.Invalid(f"plugin.json says {manifest['id']} {manifest['version']}")


def main(base):
    changed = subprocess.run(["git", "diff", "--name-status", f"{base}...HEAD"],
                             capture_output=True, text=True, check=True).stdout.splitlines()
    dirs, failures = set(), []
    for line in changed:
        status, name = line.split("\t", 1)
        parts = pathlib.PurePosixPath(name).parts
        if len(parts) != 4 or parts[0] != "plugins":
            failures.append(f"{name}: a submission changes only plugins/<id>/<version>/<file>")
        elif status != "A":
            failures.append(f"{name}: published files never change; submit a new version")
        else:
            dirs.add(pathlib.Path(*parts[:3]))
    for d in sorted(dirs):
        try:
            check_dir(d)
            print(f"ok {d}")
        except (bundle.Invalid, ValueError) as e:
            failures.append(f"{d}: {e}")
    for f in failures:
        print(f"FAIL {f}")
    sys.exit(1 if failures or not dirs else 0)


if __name__ == "__main__":
    main(sys.argv[1])
