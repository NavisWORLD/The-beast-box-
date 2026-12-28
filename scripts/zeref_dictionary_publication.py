"""Recover a preserved dictionary ingest candidate without refetching words.

An unmerged candidate from the same source cursor is never silently replaced.
This is a PR handoff, not semantic audit, admission, merge, or promotion.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import urllib.parse
from pathlib import Path

PREFIX = "zeref/dictionary-ingest-"
WORKFLOW = ".github/workflows/zeref-dictionary-ingest.yml"
SHELF = "evidence/zeref-dictionary-shelf/"
CURSOR = [SHELF + name for name in (
    "entries.jsonl", "skipped-no-fit.jsonl", "whole-set-wordlist.txt",
    "audited-continuation.jsonl", "audited-continuation-journal.jsonl")]
SOURCE = CURSOR + [SHELF + "manifest.json", "scripts/zeref_dictionary_shelf.py",
                   "scripts/zeref_talk_teacher.py", "scripts/zeref_educational_screen.py",
                   "evidence/zeref-self-study/heldout-hashes.json",
                   "site/weights/tokenizer.json"]
HEX = re.compile(r"[0-9a-f]{40}")


def command(*args: str) -> str:
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout


def git_text(commit, path, call=command, optional=False):
    names = call("git", "ls-tree", "--name-only", commit, "--", path).splitlines()
    if not names and optional:
        return ""
    if names != [path]:
        raise ValueError(f"candidate source path missing: {path}")
    return call("git", "show", f"{commit}:{path}")


def changed(parent, current, paths=None, call=command):
    return set(call("git", "diff", "--name-only", parent, current,
                    "--", *(paths or [])).splitlines())


def jsonl(raw):
    return [json.loads(line) for line in raw.splitlines() if line.strip()]


def validate_preserved_candidate(head, parent, run_id, source, call=command):
    """Validate original run identity and additive data receipt, not semantics."""
    from zeref_dictionary_shelf import validate_entry, DEFAULT_INGEST_CAP
    from zeref_talk_teacher import prompt_is_heldout
    if not (source.get("id") == run_id and source.get("path") == WORKFLOW
            and source.get("head_branch") == "main" and source.get("head_sha") == parent
            and source.get("status") == "completed"
            and source.get("conclusion") in ("success", "failure")):
        raise ValueError("preserved dictionary run provenance mismatch")
    receipt_path = SHELF + f"receipts/dictionary-ingest-{run_id}.json"
    touched = changed(parent, head, call=call)
    allowed = {receipt_path, SHELF + "manifest.json", *(p for p in CURSOR
               if p != SHELF + "whole-set-wordlist.txt")}
    if receipt_path not in touched or not touched <= allowed:
        raise ValueError("candidate changes outside bounded dictionary evidence")
    before = git_text(parent, SHELF + "entries.jsonl", call)
    after = git_text(head, SHELF + "entries.jsonl", call)
    skip_before = git_text(parent, SHELF + "skipped-no-fit.jsonl", call, True)
    skip_after = git_text(head, SHELF + "skipped-no-fit.jsonl", call, True)
    journal_before = git_text(parent, SHELF + "audited-continuation-journal.jsonl", call, True)
    journal_after = git_text(head, SHELF + "audited-continuation-journal.jsonl", call, True)
    if not (after.startswith(before) and skip_after.startswith(skip_before)
            and journal_after.startswith(journal_before)):
        raise ValueError("candidate deletes or changes immutable dictionary records")
    added = jsonl(after[len(before):]); skipped = jsonl(skip_after[len(skip_before):])
    total = jsonl(after)
    if not all(validate_entry(e) and (e["source"] != "wiktionary" or
               e["source_url"] == "https://en.wiktionary.org/wiki/" + urllib.parse.quote(e["word"]))
               for e in added):
        raise ValueError("invalid added source/license/definition")
    oracle = json.loads(git_text(parent, "evidence/zeref-self-study/heldout-hashes.json", call))
    hashes = oracle.get("hashes")
    if (not isinstance(hashes, list) or not hashes
            or any(not isinstance(h, str) or not re.fullmatch(r"[0-9a-f]{64}", h) for h in hashes)
            or len(set(hashes)) != oracle.get("oracle_unique_normalized")
            or len(hashes) != len(set(hashes))):
        raise ValueError("preserved input oracle malformed")
    denied = set(hashes)
    if any(prompt_is_heldout(f"What does {e['word']} mean?", denied) for e in added):
        raise ValueError("preserved candidate contains heldout definition prompt")
    if len({e['word'] for e in total}) != len(total):
        raise ValueError("duplicate dictionary headword")
    receipt = json.loads(git_text(head, receipt_path, call))
    manifest = json.loads(git_text(head, SHELF + "manifest.json", call))
    journal_added = jsonl(journal_after[len(journal_before):])
    if not (0 <= len(added) <= DEFAULT_INGEST_CAP
            and receipt.get("ingested") == len(added)
            and receipt.get("no_fit") == [r.get("word") for r in skipped]
            and receipt.get("counts", {}).get("entries") == len(total)
            and manifest.get("entries") == len(total)
            and manifest.get("coverage") == receipt.get("coverage_after")
            and manifest.get("tranche") == receipt.get("tranche")
            and (added or skipped or journal_added)):
        raise ValueError("preserved dictionary receipt/corpus count mismatch or no-op")
    return {"added": len(added), "skipped": len(skipped),
            "consumed_journal_rows": len(journal_added), "entries": len(total),
            "receipt": receipt_path, "semantic_audit_required": True}


def classify(repo: str, current: str, call=command) -> dict:
    # Include recently closed PR heads even when an owner deletes the source
    # branch. The preserved ref scan covers all extant run-scoped branches.
    prs = json.loads(call("gh", "pr", "list", "--repo", repo, "--state", "all",
                          "--limit", "500", "--json", "number,state,headRefName,headRefOid,mergedAt"))
    dictionary_prs = [p for p in prs if p.get("headRefName", "").startswith(PREFIX)]
    open_prs = [p for p in dictionary_prs if p.get("state") == "OPEN"]
    by_branch = {}
    for pr in dictionary_prs:
        by_branch.setdefault(pr["headRefName"], pr)
    if open_prs:
        return {"mode": "wait_open", "reason": "dictionary audit PR already open",
                "pr_numbers": [p["number"] for p in open_prs]}
    refs = call("git", "ls-remote", "--heads", "origin", "refs/heads/" + PREFIX + "*")
    found = {}
    for line in refs.splitlines():
        head, ref = line.split("\t", 1)
        branch = ref.removeprefix("refs/heads/")
        if not HEX.fullmatch(head) or not branch.startswith(PREFIX):
            raise ValueError("invalid dictionary candidate ref")
        found[branch] = (head, ref)
    for branch, pr in by_branch.items():
        if pr.get("state") == "CLOSED" and not pr.get("mergedAt") and branch not in found:
            found[branch] = (pr["headRefOid"], f"refs/pull/{pr['number']}/head")
    verified = []
    for branch, (head, ref) in sorted(found.items(), reverse=True):
        pr = by_branch.get(branch)
        # Exact closed/merged record: do not recycle the branch.
        if pr and (pr.get("state") == "MERGED" or pr.get("mergedAt")):
            continue
        if not HEX.fullmatch(head):
            raise ValueError("invalid preserved dictionary head")
        call("git", "fetch", "--depth=2", "--no-tags", "origin", ref)
        if call("git", "rev-parse", "FETCH_HEAD").strip() != head:
            raise ValueError("preserved dictionary ref moved during verification")
        parent = call("git", "rev-parse", head + "^").strip()
        match = re.fullmatch(re.escape(PREFIX) + r"(\d+)", branch)
        source = None
        cursor_parent = parent
        if match:
            run_id = int(match.group(1))
            source = json.loads(call("gh", "api", f"repos/{repo}/actions/runs/{run_id}"))
            # Audit edits may have added commits after the original raw
            # candidate push. The original run main commit, not the final
            # audit commit parent, identifies the input cursor and veto.
            if not (source.get("id") == run_id and source.get("path") == WORKFLOW
                    and source.get("head_branch") == "main"
                    and HEX.fullmatch(str(source.get("head_sha") or ""))):
                return {"mode": "owner_review", "branch": branch, "head": head,
                        "reason": "preserved run provenance cannot identify input cursor"}
            cursor_parent = source["head_sha"]
        elif pr and pr.get("state") == "CLOSED":
            first = json.loads(call("gh", "api", f"repos/{repo}/pulls/{pr['number']}/commits?per_page=1"))
            if not first or len(first[0].get("parents", [])) != 1:
                return {"mode": "owner_review", "branch": branch, "head": head,
                        "reason": "closed owner PR input cursor cannot be determined"}
            cursor_parent = first[0]["parents"][0]["sha"]
        if cursor_parent != parent:
            if not HEX.fullmatch(cursor_parent):
                raise ValueError("preserved input cursor SHA invalid")
            call("git", "fetch", "--depth=1", "--no-tags", "origin", cursor_parent)
            if call("git", "rev-parse", "FETCH_HEAD").strip() != cursor_parent:
                raise ValueError("preserved cursor ref moved during verification")
        if changed(cursor_parent, current, CURSOR, call):
            continue  # A newer accepted shelf cursor supersedes this data.
        if pr and pr.get("state") == "CLOSED":
            return {"mode": "owner_veto", "branch": branch, "head": head,
                    "pr_number": pr["number"], "reason": "owner closed candidate at same shelf cursor"}
        if (not match or cursor_parent != parent
                or changed(parent, current, SOURCE, call)):
            return {"mode": "owner_review", "branch": branch, "head": head,
                    "reason": "preserved candidate requires source/provenance review; no duplicate fetch"}
        try:
            counts = validate_preserved_candidate(head, parent, run_id, source, call)
        except ValueError as exc:
            return {"mode": "owner_review", "branch": branch, "head": head,
                    "reason": str(exc)}
        verified.append({"mode": "reuse", "branch": branch, "head": head,
                         "run_id": run_id, "parent": parent, **counts})
    if verified:
        # One exact reviewed handoff, no second paid/network fetch. Existing
        # duplicates remain untouched, newest original run is deterministic.
        return max(verified, key=lambda r: r["run_id"])
    return {"mode": "new", "reason": "no open, vetoed or preserved current dictionary tranche"}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args(argv)
    current = command("git", "rev-parse", "HEAD").strip()
    result = classify(args.repo, current)
    print("ZEREF_DICTIONARY_PUBLICATION " + json.dumps(result, sort_keys=True))
    with args.output.open("a") as out:
        for key in ("mode", "branch", "head", "run_id"):
            out.write(f"{key}={result.get(key, '')}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
