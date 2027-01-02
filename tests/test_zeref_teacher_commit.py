import json
import pytest
from test_zeref_live_learning import _bundle
from test_zeref_public_training import event
import zeref_public_training as pub
from zeref_teacher_commit import audit


def sample():
    q, a = "What helps a sail move a boat in a school exercise?", "Moving air pushes against the sail."
    provider, model = "cloudflare-workers-ai", "@cf/google/gemma-4-26b-a4b-it"
    v = pub.teacher_payload(q, a, provider, model)
    ev = event()
    ev["issue"]["body"] = pub.TEACHER_CONSENT_NOTE+"\n\n"+pub.MARKER+"\n"+pub.FENCE+"json\n"+json.dumps(v)+"\n"+pub.FENCE
    ev["comment"]["body"] = "/approve-public-training "+v["sha256"]
    row = pub.row_from_event(ev)
    teacher = ("guest_teacher_turn", dict(prompt=q, response=a, providerId=provider, modelId=model,
               label=pub.TEACHER_LABEL, trainingStatus="candidate_not_trained", scope="local device only",
               teacherRequestScope="current-public-tutor"), dict(source="cloud_turn_teacher", trainingStatus="candidate_not_trained"))
    native = ("zeref_turn", dict(prompt=q, response=" The wind."),
              dict(source="zeref_pinned_brain", trainingStatus="experience_record", checkpointStep=62704,
                   checkpointSha256="a"*64, cloudTeacherCandidateHash=_bundle([teacher])[1],
                   cloudTeacherPromptKept=True, cloudTeacherSensorPrivate=False, adaptiveReadbackVerified=True,
                   teacherEvidenceSchema="zeref-local-teacher-commit/v1", teacherSurface="call",
                   teacherContentSha256=v["sha256"], teacherDurableWrites=1, teacherGraphUpdates=19,
                   teacherStateSha256="c"*64))
    return teacher, native, row


def test_existing_consent_and_no_disclosure():
    t, n, r = sample()
    text, h = _bundle([t,n])
    x = audit(text, h, h, r)
    assert x["kept_draws"] is None and not x["native_recall_proven"]
    assert "wind" not in json.dumps(x) and r["assistant"] not in json.dumps(x)
    entry = dict(source=r["source"], origin=r["source_url"], applied_draws=2, kept_draws=0)
    report = dict(study_training=dict(lesson_exposure=dict(rows={r["admission_sha256"]: entry})),
                  candidate_checkpoint_sha256="d"*64)
    assert audit(text,h,h,r,report)["kept_draws"] == 0
    entry["kept_draws"] = 3
    with pytest.raises(ValueError):
        audit(text,h,h,r,report)
    with pytest.raises(ValueError):
        audit(text,"0"*64,h,r)
    with pytest.raises(ValueError):
        audit(*_bundle([t,n,n]),h,r)
    r["provenance"]["rights_attested"] = False
    with pytest.raises(ValueError):
        audit(text,h,h,r)


@pytest.mark.parametrize("pos,field,bad", [
    (0,"teacherRequestScope","public-followup"),(0,"modelId","other"),(0,"virtualGeometry",{}),
    (0,"response","unapproved"),(1,"source","local_guest_model"),(1,"teacherDurableWrites",2),
    (1,"teacherGraphUpdates",0),(1,"adaptiveReadbackVerified",False),(1,"cloudTeacherSensorPrivate",True),
    (1,"cloudTeacherPromptKept",False),(1,"teacherContentSha256","e"*64)])
def test_invalid_even_on_rehashed_chain(pos,field,bad):
    t, n, r = sample()
    (t[1],n[2])[pos][field] = bad
    n[2]["cloudTeacherCandidateHash"] = _bundle([t])[1]
    text,h = _bundle([t,n])
    with pytest.raises(ValueError):
        audit(text,h,h,r)
