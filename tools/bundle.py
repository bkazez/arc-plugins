import base64
import binascii
import hashlib
import json
import re

ID = re.compile(r"[a-z0-9-]{3,48}")
FILENAME = re.compile(r"[A-Za-z0-9._-]+")
SEMVER = re.compile(
    r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-((?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?"
    r"(?:\+([0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?")
KINDS = ("jsfx", "chain")
LICENCE = "MIT+arc"
JOB = re.compile(r"[a-z0-9-]{2,32}")
PRINTABLE = re.compile(r"[\x20-\x7e]{1,120}")
MAX_JOBS = 8
MAX_BYTES = 256 * 1024
MANIFEST = "plugin.json"
TESTS = "tests.json"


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


def semver(version):
    """(major, minor, patch, prerelease) or None."""
    m = SEMVER.fullmatch(version) if isinstance(version, str) else None
    return (int(m[1]), int(m[2]), int(m[3]), m[4] or "") if m else None


def is_id(plugin_id):
    return isinstance(plugin_id, str) and ID.fullmatch(plugin_id) is not None


# A .jsfx must be one self-contained file that touches nothing outside itself.
FORBIDDEN_JSFX = re.compile(
    r"^\s*(import|filename:)|\bfile_(open|mem|string)\s*\(", re.MULTILINE)


def check_manifest(m):
    if not isinstance(m, dict):
        raise Invalid("manifest must be an object")
    if not is_id(m.get("id")):
        raise Invalid("id must be 3-48 characters of [a-z0-9-]")
    if semver(m.get("version")) is None:
        raise Invalid("version must be semver")
    if m.get("kind") not in KINDS:
        raise Invalid('kind must be "jsfx" or "chain"')
    summary = m.get("summary")
    if not isinstance(summary, str) or not PRINTABLE.fullmatch(summary) or not summary.strip():
        raise Invalid("summary must be 1-120 characters of printable ASCII")
    jobs = m.get("jobs")
    if not isinstance(jobs, list) or not 1 <= len(jobs) <= MAX_JOBS:
        raise Invalid(f"jobs must be an array of 1-{MAX_JOBS}")
    for job in jobs:
        if not isinstance(job, str) or not JOB.fullmatch(job):
            raise Invalid("each job must be 2-32 characters of [a-z0-9-]")
    if m.get("licence") != LICENCE:
        raise Invalid(f'licence must be "{LICENCE}"')
    if "arc" in m and not isinstance(m["arc"], str):
        raise Invalid("arc must be a version string")
    if not isinstance(m.get("sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", m["sha256"]):
        raise Invalid("sha256 must be 64 lowercase hex digits")
    if m["kind"] == "chain" and not m.get("chain"):
        raise Invalid("a chain plugin carries its chain in plugin.json")


def decode_files(encoded):
    if not isinstance(encoded, dict):
        raise Invalid("files must be an object of name: base64")
    files = {}
    for name, b64 in encoded.items():
        if not FILENAME.fullmatch(name) or name in (".", ".."):
            raise Invalid(f"filename {name!r} is not [A-Za-z0-9._-]")
        if not isinstance(b64, str):
            raise Invalid(f"{name} is not base64")
        try:
            files[name] = base64.b64decode(b64, validate=True)
        except (binascii.Error, ValueError):
            raise Invalid(f"{name} is not base64")
    return files


def manifest_bytes(manifest):
    return (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode()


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
    if TESTS not in files:
        raise Invalid("tests.json is missing")
    source = f"{manifest['id']}.jsfx"
    allowed = {MANIFEST, TESTS} | ({source} if manifest["kind"] == "jsfx" else set())
    extra = sorted(set(files) - allowed)
    if extra:
        raise Invalid(f"a {manifest['kind']} bundle holds only {', '.join(sorted(allowed))}; not {', '.join(extra)}")
    try:
        json.loads(files[TESTS])
    except ValueError:
        raise Invalid("tests.json is not JSON")
    if manifest["kind"] == "jsfx":
        if source not in files:
            raise Invalid(f"a jsfx plugin needs {source}")
        bad = FORBIDDEN_JSFX.search(files[source].decode("utf-8", "replace"))
        if bad:
            raise Invalid(f"{source} may not use {bad[0].strip()!r}: a library plugin is one self-contained file")
    if sum(len(d) for d in files.values()) > MAX_BYTES:
        raise Invalid(f"bundle is over {MAX_BYTES // 1024} KB")
    actual = content_hash(files)
    if actual != manifest["sha256"]:
        raise Invalid(f"sha256 mismatch: content hashes to {actual}")
    return files
