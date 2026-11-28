"""What a library plugin may be. arc's client refuses exactly the same bundles."""
import base64
import binascii
import hashlib
import json
import numbers
import re

ID = re.compile(r"[a-z0-9][a-z0-9-]{2,47}")
VERSION = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
FILENAME = re.compile(r"[A-Za-z0-9._-]+")
JOB = re.compile(r"[a-z0-9-]{2,32}")
SUMMARY = re.compile(r"[\x20-\x7e]{1,120}")
LICENCE = "MIT+arc"
MAX_JOBS = 8
MAX_BYTES = 256 * 1024
MAX_WITHIN = 3
MAX_EXPECT = 200
MANIFEST = "plugin.json"
TESTS = "tests.json"

COMMENT = re.compile(r"/\*.*?\*/|//[^\r\n]*", re.DOTALL)
FILE_CALL = re.compile(r"file_[a-z_]*\s*\(", re.IGNORECASE)
OUTSIDE_LINE = re.compile(r"^[ \t]*(import|filename:)", re.IGNORECASE | re.MULTILINE)


class Invalid(ValueError):
    pass


def content_hash(files):
    """sha256 over every file but plugin.json, in byte-wise sorted name order:
    name, "\\n", decimal length, "\\n", bytes."""
    h = hashlib.sha256()
    for name in sorted((n for n in files if n != MANIFEST), key=lambda n: n.encode()):
        data = files[name]
        h.update(name.encode() + b"\n" + str(len(data)).encode() + b"\n" + data)
    return h.hexdigest()


def version_key(version):
    """(major, minor, patch) or None."""
    m = VERSION.fullmatch(version) if isinstance(version, str) else None
    return (int(m[1]), int(m[2]), int(m[3])) if m else None


def is_id(plugin_id):
    return isinstance(plugin_id, str) and ID.fullmatch(plugin_id) is not None


def check_manifest(m):
    if not isinstance(m, dict):
        raise Invalid("manifest must be an object")
    if not is_id(m.get("id")):
        raise Invalid("id must be 3-48 of a-z, 0-9 and -, not starting with -")
    if version_key(m.get("version")) is None:
        raise Invalid("version must be MAJOR.MINOR.PATCH")
    if m.get("kind") != "jsfx":
        raise Invalid('kind must be "jsfx"')
    if not isinstance(m.get("summary"), str) or not SUMMARY.fullmatch(m["summary"]):
        raise Invalid("summary must be 1-120 characters of printable ASCII")
    jobs = m.get("jobs")
    if not isinstance(jobs, list) or not 1 <= len(jobs) <= MAX_JOBS:
        raise Invalid(f"jobs must list 1 to {MAX_JOBS} jobs")
    if not all(isinstance(job, str) and JOB.fullmatch(job) for job in jobs):
        raise Invalid("each job is 2-32 of a-z, 0-9 and -")
    if m.get("licence") != LICENCE:
        raise Invalid(f'licence must be "{LICENCE}"')
    if "arc" in m and not isinstance(m["arc"], str):
        raise Invalid("arc must be a version string")
    if not isinstance(m.get("sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", m["sha256"]):
        raise Invalid("sha256 must be 64 lowercase hex digits")


def decode_files(encoded):
    if not isinstance(encoded, dict):
        raise Invalid("files must be an object of name: base64")
    files = {}
    for name, b64 in encoded.items():
        if not FILENAME.fullmatch(name) or name in (".", ".."):
            raise Invalid(f"filename {name!r} is not [A-Za-z0-9._-]")
        try:
            files[name] = base64.b64decode(b64, validate=True)
        except (binascii.Error, TypeError, ValueError):
            raise Invalid(f"{name} is not base64")
    return files


def manifest_bytes(manifest):
    return (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode()


def check_source(name, data):
    code = COMMENT.sub("", data.decode("utf-8", "replace")).replace("\r\n", "\n").replace("\r", "\n")
    if OUTSIDE_LINE.search(code):
        raise Invalid(f"{name} is one file: no import, no filename:")
    if FILE_CALL.search(code):
        raise Invalid(f"{name} reads no file: no file_ calls")


def is_number(value):
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def check_tests(data):
    try:
        tests = json.loads(data)
    except ValueError:
        raise Invalid("tests.json is not JSON")
    if not isinstance(tests, list) or not tests:
        raise Invalid("tests.json is a list of at least one test")
    for test in tests:
        if not isinstance(test, dict):
            raise Invalid("each test is an object")
        for field, limit in (("within", MAX_WITHIN), ("expect", MAX_EXPECT)):
            if field in test and not (is_number(test[field]) and abs(test[field]) <= limit):
                raise Invalid(f"each test's {field} is a number of at most {limit} either side of 0")


def check(manifest, files):
    """Validate a bundle; files are decoded bytes. Returns files with plugin.json."""
    check_manifest(manifest)
    files = dict(files)
    if MANIFEST in files:
        try:
            same = json.loads(files[MANIFEST]) == manifest
        except ValueError:
            same = False
        if not same:
            raise Invalid("plugin.json differs from manifest")
    else:
        files[MANIFEST] = manifest_bytes(manifest)
    source = f"{manifest['id']}.jsfx"
    want = {MANIFEST, TESTS, source}
    if set(files) != want:
        raise Invalid(f"a jsfx plugin holds exactly {', '.join(sorted(want))}")
    if sum(len(d) for d in files.values()) > MAX_BYTES:
        raise Invalid(f"a bundle is at most {MAX_BYTES // 1024} KB")
    check_tests(files[TESTS])
    check_source(source, files[source])
    actual = content_hash(files)
    if actual != manifest["sha256"]:
        raise Invalid(f"sha256 mismatch: content hashes to {actual}")
    return files
