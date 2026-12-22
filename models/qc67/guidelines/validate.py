#!/usr/bin/env python3
"""Validator and drift checker for the Rawrphos beast kit guideline registry.

Connecting logic, in code:

- Hugging Face kit (phera-ra/Rawrphos, same head as phera-ra/QC67_cosmo) is
  the canonical info and guidelines source.
- GitHub is the canonical implementation and receipts source.
- registry.json cites each guideline to a kit file and section at the pinned
  revision, with the file sha256 when pins.json carries one, a claim, an
  honest bound, a provenance label, a status, and the GitHub consumer.
- This module validates the registry against models/qc67/pins.json offline,
  and can run a network drift check: both HF repo heads must still equal the
  pinned revision, and every pinned kit file hash must still match the kit
  RELEASE_MANIFEST.json at the pinned revision in both repos.

Fail closed rules:

- Any mismatch, missing manifest entry, moved head, or unreachable HF after
  bounded retries exits nonzero with a receipt saying so.
- Nothing here ever writes pins.json or registry.json. A head move is an
  owner-approved pull request, never a silent overwrite.
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
REGISTRY_PATH = os.path.join(HERE, "registry.json")
PINS_PATH = os.path.join(HERE, "..", "pins.json")
STATUSES = ("implemented", "partial", "null", "dead")
LABELS = ("MEASURED", "DERIVED", "SIMULATED", "RECORDED", "CARRIED",
          "UNLABELLED", "MIXED_SPLIT")
HASH_ORIGINS = ("pins", "manifest", "unpinned")
HEX40 = re.compile(r"^[0-9a-f]{40}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
GUIDELINE_ID = re.compile(r"^RK-G[0-9]{2,}$")
EM_DASH = "\u2014"
# Explicit orphan kit entries (models/qc67/orphans.json): present and hashed
# in the kit manifest at the pinned revision, deliberately not pinned in
# pins.json and not consumed in GitHub. The drift receipt records each
# manifest hash so the orphan status is receipted, and a missing manifest
# entry fails closed like a pinned mismatch.
ORPHAN_KIT_ENTRIES = (
    "cosmos_born.pt",
    "spark_cst.pt",
    "phos_weights.pt",
    "cosmos-cst.gguf",
    "cosmos_born.meta.json",
    "architecture/phos_grow.py",
)
# Manifest hashes at the pinned revision, mirrored in
# models/qc67/orphans.json. Recording a hash documents the orphan; it does
# not pin it in pins.json or consume it anywhere.
ORPHAN_EXPECTED_SHA256 = {
    "cosmos_born.pt":
        "bfb49099ef6be5584175ca9ef5ffe0e5509b5fc9be3a2c9ff3cbef2f16153906",
    "spark_cst.pt":
        "aa0cb13c1e67d459db280a53b6407dfc2b5b5f3fd6f640bc43686b70d799acd1",
    "phos_weights.pt":
        "483f4b0170addfdc53718471401ec7f380daa944e995d30b551af420f8b0dd35",
    "cosmos-cst.gguf":
        "b833817230817921de8ed1aa52d92829f32a3ed222aedbba1d3237364596e1c6",
    "cosmos_born.meta.json":
        "3a232b739a4f5482fc328cbd5896119b2bd456cb9a59409a44a247dc36bd1f21",
    "architecture/phos_grow.py":
        "a98cf0d3cb749953a52e0507e3ea1db0d4ccb152df29b90a19df26990b53e264",
}
HF_API = "https://huggingface.co/api/models/"
HF_RESOLVE = "https://huggingface.co/{repo}/resolve/{revision}/{path}"


def load_json(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def validate_registry(registry, pins):
    """Return a list of error strings. Empty list means valid."""
    errors = []

    def err(msg):
        errors.append(msg)

    if registry.get("schema") != "rawrphos-kit-guideline-registry-v1":
        err("schema must be rawrphos-kit-guideline-registry-v1")
    if registry.get("hf_guideline_repository") != pins.get("hf_alias_repository"):
        err("hf_guideline_repository must equal pins hf_alias_repository "
            "(phera-ra/Rawrphos)")
    if registry.get("hf_canonical_pin_repository") != pins.get("hf_repository"):
        err("hf_canonical_pin_repository must equal pins hf_repository "
            "(phera-ra/QC67_cosmo)")
    revision = registry.get("hf_revision", "")
    if not HEX40.match(revision or ""):
        err("hf_revision must be a 40 char lowercase hex commit")
    if revision != pins.get("hf_revision"):
        err("hf_revision must equal pins hf_revision; a head move needs an "
            "owner-approved pull request updating pins and registry together")

    pin_files = pins.get("files", {})
    guidelines = registry.get("guidelines")
    if not isinstance(guidelines, list) or not guidelines:
        err("guidelines must be a non-empty list")
        return errors

    seen_ids = set()
    counts = {status: 0 for status in STATUSES}
    for entry in guidelines:
        gid = entry.get("id", "<missing id>")
        if not GUIDELINE_ID.match(gid or ""):
            err("%s: id must match RK-G<digits>" % gid)
        if gid in seen_ids:
            err("%s: duplicate id" % gid)
        seen_ids.add(gid)
        for field in ("title", "claim", "bound", "consumer_github"):
            value = entry.get(field)
            if not isinstance(value, str) or not value.strip():
                err("%s: %s must be a non-empty string" % (gid, field))
            elif EM_DASH in value:
                err("%s: %s contains an em dash" % (gid, field))
        if entry.get("status") not in STATUSES:
            err("%s: status must be one of %s" % (gid, STATUSES))
        else:
            counts[entry["status"]] += 1
        if entry.get("label") not in LABELS:
            err("%s: label must be one of %s" % (gid, LABELS))
        source = entry.get("source") or {}
        src_file = source.get("file")
        if not isinstance(src_file, str) or not src_file.strip():
            err("%s: source.file must be a non-empty string" % gid)
        if not isinstance(source.get("section"), str) or not source["section"].strip():
            err("%s: source.section must cite the kit section" % gid)
        sha = source.get("sha256")
        origin = source.get("hash_origin")
        if origin not in HASH_ORIGINS:
            err("%s: source.hash_origin must be one of %s" % (gid, HASH_ORIGINS))
        if sha is not None and not HEX64.match(sha or ""):
            err("%s: source.sha256 must be 64 char lowercase hex or null" % gid)
        if sha is None and origin != "unpinned":
            err("%s: null sha256 requires hash_origin unpinned" % gid)
        if src_file in pin_files:
            if sha != pin_files[src_file]:
                err("%s: source.sha256 must equal pins hash for %s"
                    % (gid, src_file))
            if origin != "pins":
                err("%s: pinned source file requires hash_origin pins" % gid)
        if origin == "pins" and src_file not in pin_files:
            err("%s: hash_origin pins but %s is not in pins.json"
                % (gid, src_file))

    summary = registry.get("summary") or {}
    if summary.get("total") != len(guidelines):
        err("summary.total %r does not equal guideline count %d"
            % (summary.get("total"), len(guidelines)))
    if summary.get("by_status") != counts:
        err("summary.by_status %r does not equal computed counts %r"
            % (summary.get("by_status"), counts))
    return errors


def extract_manifest_hashes(node, out=None, parent_key=None):
    """Collect path -> sha256 pairs from a kit manifest of unknown nesting.

    Handles the shapes a release manifest realistically uses: a mapping of
    path to hex string, a mapping of path to an object carrying sha256, and
    lists of objects carrying a path-like key plus a sha256-like key.
    """
    if out is None:
        out = {}
    if isinstance(node, dict):
        path_value = None
        for key in ("path", "file", "name", "filename", "relative_path"):
            if isinstance(node.get(key), str):
                path_value = node[key]
                break
        hash_value = None
        for key in ("sha256", "sha-256", "hash", "digest", "checksum"):
            value = node.get(key)
            if isinstance(value, str) and HEX64.match(value.lower()):
                hash_value = value.lower()
                break
        if path_value and hash_value:
            out[path_value] = hash_value
        elif hash_value and parent_key and ("/" in parent_key
                                            or "." in parent_key):
            # Nested shape: {"weights": {"phos.pt": {"sha256": ...}}}
            out.setdefault(parent_key, hash_value)
        for key, value in node.items():
            if isinstance(value, str) and HEX64.match(value.lower()):
                if "/" in key or "." in key:
                    out.setdefault(key, value.lower())
            else:
                extract_manifest_hashes(value, out, parent_key=key)
    elif isinstance(node, list):
        for item in node:
            extract_manifest_hashes(item, out)
    return out


def orphan_manifest_hashes(manifest_hashes):
    """Record manifest hashes for the explicit orphan kit entries.

    Matches by exact path first, then unique basename, same rule as pinned
    files. A missing or ambiguous entry records None and match False, so
    the drift check fails closed instead of silently dropping an orphan.
    """
    results = []
    for entry in ORPHAN_KIT_ENTRIES:
        observed = manifest_hashes.get(entry)
        matched_by = "path"
        if observed is None:
            base = entry.rsplit("/", 1)[-1]
            candidates = [value for key, value in manifest_hashes.items()
                          if key.rsplit("/", 1)[-1] == base]
            if len(candidates) == 1:
                observed = candidates[0]
                matched_by = "unique_basename"
            else:
                matched_by = "absent"
        results.append({
            "entry": entry,
            "status": "ORPHAN_NOT_CONSUMED",
            "expected_sha256": ORPHAN_EXPECTED_SHA256[entry],
            "observed_sha256": observed,
            "matched_by": matched_by,
            "match": observed == ORPHAN_EXPECTED_SHA256[entry],
        })
    return results


def pinned_kit_files(pins):
    """Pinned files that belong to the HF kit (not the original_54d repo)."""
    return {path: sha for path, sha in pins.get("files", {}).items()
            if not path.startswith("original_54d/")}


def compare_manifest(pins, manifest_hashes):
    """Compare pinned kit hashes against one manifest hash map.

    Returns a list of per-file result dicts. A file absent from the manifest
    is a mismatch (fail closed), with a unique-basename fallback recorded.
    """
    results = []
    for path, expected in sorted(pinned_kit_files(pins).items()):
        observed = manifest_hashes.get(path)
        matched_by = "path"
        if observed is None:
            base = path.rsplit("/", 1)[-1]
            candidates = [value for key, value in manifest_hashes.items()
                          if key.rsplit("/", 1)[-1] == base]
            if len(candidates) == 1:
                observed = candidates[0]
                matched_by = "unique_basename"
            else:
                matched_by = "absent"
        results.append({
            "path": path,
            "expected_sha256": expected,
            "observed_sha256": observed,
            "matched_by": matched_by,
            "match": observed == expected,
        })
    return results


def fetch_json(url, attempts=3, backoff=(5, 15), timeout=30, opener=None):
    """GET JSON with bounded retries on 429, 5xx, and network errors.

    Returns (data, attempts_used). Raises RuntimeError after the bound.
    """
    open_fn = opener or urllib.request.urlopen
    last_error = None
    for attempt in range(1, attempts + 1):
        try:
            request = urllib.request.Request(
                url, headers={"Accept": "application/json",
                              "User-Agent": "beast-box-kit-drift-check"})
            with open_fn(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8")), attempt
        except urllib.error.HTTPError as exc:
            last_error = "HTTP %s for %s" % (exc.code, url)
            if exc.code != 429 and exc.code < 500:
                break
        except Exception as exc:  # network, timeout, bad JSON: retry bounded
            last_error = "%s for %s" % (exc, url)
        if attempt < attempts:
            time.sleep(backoff[min(attempt - 1, len(backoff) - 1)])
    raise RuntimeError("unreachable after %d attempts: %s"
                       % (attempts, last_error))


def drift_check(registry, pins, fetch=fetch_json):
    """Network drift check. Returns (receipt_dict, ok_bool). Read-only."""
    revision = pins["hf_revision"]
    repos = [registry["hf_guideline_repository"],
             registry["hf_canonical_pin_repository"]]
    receipt = {
        "schema": "rawrphos-kit-drift-receipt-v1",
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "pinned_revision": revision,
        "repos": {},
        "status": "fail",
        "notes": [],
    }
    ok = True
    for repo in repos:
        entry = {"head_sha": None, "head_matches_pin": False,
                 "manifest_files": [], "orphan_manifest_hashes": [],
                 "attempts": {}}
        receipt["repos"][repo] = entry
        try:
            info, used = fetch(HF_API + repo)
            entry["attempts"]["model_info"] = used
            entry["head_sha"] = info.get("sha")
            entry["head_matches_pin"] = entry["head_sha"] == revision
            if not entry["head_matches_pin"]:
                ok = False
                receipt["notes"].append(
                    "%s head %s does not equal pinned revision %s; head "
                    "moves need owner approval, pins not overwritten"
                    % (repo, entry["head_sha"], revision))
            manifest_url = HF_RESOLVE.format(
                repo=repo, revision=revision, path="RELEASE_MANIFEST.json")
            manifest, used = fetch(manifest_url)
            entry["attempts"]["manifest"] = used
            manifest_hashes = extract_manifest_hashes(manifest)
            results = compare_manifest(pins, manifest_hashes)
            entry["manifest_files"] = results
            orphans = orphan_manifest_hashes(manifest_hashes)
            entry["orphan_manifest_hashes"] = orphans
            for orphan in orphans:
                if not orphan["match"]:
                    ok = False
                    receipt["notes"].append(
                        "%s orphan manifest entry missing or hash "
                        "mismatch for %s (%s); orphan status must stay "
                        "receipted"
                        % (repo, orphan["entry"], orphan["matched_by"]))
            for result in results:
                if not result["match"]:
                    ok = False
                    receipt["notes"].append(
                        "%s manifest mismatch for %s: expected %s observed %s "
                        "(%s)" % (repo, result["path"],
                                  result["expected_sha256"],
                                  result["observed_sha256"],
                                  result["matched_by"]))
        except Exception as exc:
            ok = False
            entry["error"] = str(exc)
            receipt["notes"].append(
                "%s unreachable or unreadable, failing closed: %s"
                % (repo, exc))
    receipt["status"] = "pass" if ok else "fail"
    return receipt, ok


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", default=REGISTRY_PATH)
    parser.add_argument("--pins", default=PINS_PATH)
    parser.add_argument("--drift", action="store_true",
                        help="also run the network drift check against HF")
    parser.add_argument("--receipt", default=None,
                        help="write a JSON receipt to this path")
    args = parser.parse_args(argv)

    registry = load_json(args.registry)
    pins = load_json(args.pins)
    errors = validate_registry(registry, pins)
    receipt = {
        "schema": "rawrphos-kit-drift-receipt-v1",
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "registry": os.path.basename(args.registry),
        "guideline_count": len(registry.get("guidelines", [])),
        "validation_errors": errors,
        "status": "pass" if not errors else "fail",
    }
    ok = not errors
    for error in errors:
        print("INVALID: " + error)
    if ok:
        print("registry valid: %d guidelines, statuses %s"
              % (len(registry["guidelines"]),
                 registry["summary"]["by_status"]))
    if args.drift:
        drift_receipt, drift_ok = drift_check(registry, pins)
        receipt.update(drift_receipt)
        receipt["validation_errors"] = errors
        receipt["guideline_count"] = len(registry.get("guidelines", []))
        ok = ok and drift_ok
        receipt["status"] = "pass" if ok else "fail"
        for note in drift_receipt["notes"]:
            print("DRIFT: " + note)
        print("drift check: " + receipt["status"])
    if args.receipt:
        with open(args.receipt, "w", encoding="utf-8") as fh:
            json.dump(receipt, fh, indent=2, sort_keys=True)
            fh.write("\n")
        print("receipt written: " + args.receipt)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
