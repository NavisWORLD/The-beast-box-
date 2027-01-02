"""Read-only local audit. Never stage, upload or implicitly approve a lesson.

Run on the owner device with an independently approved chain head and an
existing reviewed public row from the trusted checkout. A device receipt
does not attest a provider, grant rights or establish native recollection.
"""
import argparse
import json
from pathlib import Path

from zeref_memory_bundle_integrity import DECODER, HEX, verify_owner_bundle
import zeref_public_training as public


def require(condition):
    if not condition:
        raise ValueError("missing or ambiguous teacher commit evidence")


def positive(n):
    return type(n) is int and n > 0


def digest(s):
    return isinstance(s, str) and HEX.fullmatch(s) is not None


def audit(text, head, turn_hash, row, report=None):
    public.validate_teacher_row(row)
    events = verify_owner_bundle(text, approved_head=head)
    by_hash = {e["hash"]: e for e in events}
    require(turn_hash in by_hash)
    native = by_hash[turn_hash]
    m = native["metadata"]
    p = row["provenance"]
    require(native["type"] == "zeref_turn" and m.get("source") == "zeref_pinned_brain"
            and m.get("trainingStatus") == "experience_record"
            and m.get("teacherEvidenceSchema") == "zeref-local-teacher-commit/v1"
            and m.get("teacherSurface") in ("talk", "call")
            and positive(m.get("checkpointStep")) and digest(m.get("checkpointSha256"))
            and m.get("cloudTeacherPromptKept") is True
            and m.get("cloudTeacherSensorPrivate") is False
            and m.get("adaptiveReadbackVerified") is True
            and positive(m.get("teacherDurableWrites")) and m["teacherDurableWrites"] == 1
            and positive(m.get("teacherGraphUpdates")) and digest(m.get("teacherStateSha256"))
            and m.get("teacherContentSha256") == p["content_sha256"])
    ref = m.get("cloudTeacherCandidateHash")
    require(digest(ref) and ref in by_hash)
    for key in ("cloudTeacherCandidateHash", "teacherStateSha256"):
        require(sum(e["metadata"].get(key) == m[key] for e in events) == 1)
    teacher = by_hash[ref]
    require(teacher["type"] == "guest_teacher_turn" and teacher["sequence"] < native["sequence"]
            and teacher["metadata"].get("source") == "cloud_turn_teacher"
            and teacher["metadata"].get("trainingStatus") == "candidate_not_trained")
    c = DECODER.decode(teacher["content"])
    n = DECODER.decode(native["content"])
    require(isinstance(c, dict) and isinstance(n, dict)
            and c.get("scope") == "local device only"
            and c.get("label") == public.TEACHER_LABEL
            and c.get("trainingStatus") == "candidate_not_trained"
            and c.get("teacherRequestScope") in ("current-public-only", "current-public-tutor")
            and c.get("virtualGeometry") is None and not c.get("sensorContextPrivate")
            and c.get("providerId") == p["teacher_provider"] and c.get("modelId") == p["teacher_model"]
            and c.get("prompt") == row["user"] == n.get("prompt")
            and c.get("response") == row["assistant"]
            and isinstance(n.get("response"), str) and n["response"].strip())
    result = dict(surface=m["teacherSurface"], content_sha256=p["content_sha256"],
                  admission_sha256=row["admission_sha256"], checkpoint=m["checkpointSha256"],
                  graph_updates=m["teacherGraphUpdates"], durable_writes=1,
                  applied_draws=None, kept_draws=None, native_recall_proven=False)
    if report is not None:
        exposure = report["study_training"]["lesson_exposure"]
        entry = exposure["rows"].get(row["admission_sha256"])
        if entry is not None:
            require(entry["source"] == row["source"] and entry["origin"] == row["source_url"]
                    and type(entry["applied_draws"]) is int and type(entry["kept_draws"]) is int
                    and 0 <= entry["kept_draws"] <= entry["applied_draws"]
                    and digest(report.get("candidate_checkpoint_sha256")))
            result.update(applied_draws=entry["applied_draws"], kept_draws=entry["kept_draws"],
                          report_candidate=report["candidate_checkpoint_sha256"])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("approved_head")
    parser.add_argument("native_turn_hash")
    parser.add_argument("issue", type=int)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    row = public.read_file(root/public.ROW_DIR/f"issue-{args.issue}.json")
    print(json.dumps(audit(args.bundle.read_text(encoding="utf-8"), args.approved_head,
                           args.native_turn_hash, row, DECODER.decode(args.report.read_text())
                           if args.report else None)))
