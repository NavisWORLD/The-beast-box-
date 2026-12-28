"""Adversarial report and pin contracts for current policy; no live claims."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from beastbox.zeref_measurement_policy import (
    MEASURE_2026_12_27, TECHNICAL_KEYS, BEHAVIOR_KEYS, NLL_KEYS, CANONICAL_ROOT,
    technical_round_gate, technical_passed, round_report_passed, approval_matches_report,
    corrective_education, current_pin_policy_passed,
)
from scripts.zeref_promotion_rule import decide, decision_from_files
from scripts.zeref_resume_parent import _gate_accepted, select_training_parent
from beastbox.rawrphos_local import _promotion_rule_passed

PARENT="a"*64
DATA="b"*64
MODEL_BYTES=b"synthetic checkpoint fixture, not a real model"
CANDIDATE=hashlib.sha256(MODEL_BYTES).hexdigest()


def report_and_approval():
    behavior={k:False for k in BEHAVIOR_KEYS}
    m={k:4.0 for k in NLL_KEYS}
    m.update(warmth_delta=-.5,parent_warmth=.5,candidate_warmth=0.)
    mix_sha="8"*64
    screen={"schema":"zeref-educational-heldout-screen/v1","mix_sha256":mix_sha,
            "oracle_sha256":"6"*64,"oracle_source_sha256":"5"*64,"oracle_file_sha256":"4"*64,
            "gate_sha256":"7"*64,"gate_hash_count":100,"oracle_hash_count":5827,
            "input_rows":10,"kept_rows":10,"excluded_rows":0,
            "heldout_collisions_after":0,"gate_collisions_after":0,"invalid_rows":0}
    g=technical_round_gate(measurements=m,behavior=behavior,parent_hash=PARENT,
        verified_parent_hash=PARENT,candidate_hash=CANDIDATE,verified_candidate_hash=CANDIDATE,
        dataset_hash=DATA,verified_dataset_hash=DATA,prior_dataset_hash="c"*64,
        native_heldout_disjoint=True,finite_state=True,rollback_required=False,
        rollback_receipts=[],selected_steps=7,applied_steps=9,attempted_steps=10,no_new_qpu=True,
        chat_mix_screen=screen,chat_mix_sha=mix_sha)
    r={"schema":"beastbox-zeref-resumable-training-cycle-006","qbeast_id":"bb-deada969",
        "round_policy":MEASURE_2026_12_27,"canonical_lineage_root_sha256":CANONICAL_ROOT,
        "parent_checkpoint_sha256":PARENT,"candidate_checkpoint_sha256":CANDIDATE,
        "dataset_sha256":DATA,"production_promoted":False,"new_ibm_qpu_jobs":0,
        "accepted_as_next_training_parent":True,"technical_gate":g,"behavioral_gate":behavior,
        "gate":behavior.copy(),"technical_measurements":m,"rollback_required":False,
        "growth_rollback_receipts":[],"corrective_education":corrective_education(behavior),
        "chat_mix_heldout_screen":screen,
        "candidate_training_steps":56944,"parent_training_steps":56624,"approved_cycle_number_if_accepted":121,
        "recipe":{"chat_mix_sha256":mix_sha,"gate_bar":"public_pin","gate_bar_checkpoint_sha256":PARENT,"chat_before_nll":4.,"chat_after_nll":4.,"chat_b_before_nll":4.,
                  "chat_b_after_nll":4.,"chat_gate_public14k_ref_nll":4.}}
    for key in ("heldout_before_nll","heldout_after_nll","retention_before_nll","retention_after_nll"):
        r[key]=m[key]
    a={"schema":"zeref-native-approved-cycle-v1","approved":True,"qbeast_id":"bb-deada969",
       "production_promoted":False,"checkpoint_sha256":CANDIDATE,"parent_checkpoint_sha256":PARENT,
       "dataset_sha256":DATA,"canonical_lineage_root_sha256":CANONICAL_ROOT,"approved_cycle_count":121,
       "round_policy":MEASURE_2026_12_27,"technical_gate":g.copy()}
    return r,a


def evaluation():
    good={"prompt":"fixture","reply":"Hello","ok":True,"action_leak":False}
    bad={"prompt":"fixture","reply":"ACTION: RIGHT","ok":False,"action_leak":True}
    return {"schema":"rawrphos-chat-eval-v2","prompts_ref":1,"prompts_chat":1,
            "decoding":{"same_for_baseline_and_candidate":True},
            "baseline":{"ref_nll":3.0,"ok_replies":1,"action_leaks":0,
                         "warmth_report_only":1.0,"replies":[good]},
            "candidate":{"ref_nll":5.0,"ok_replies":0,"action_leaks":1,
                         "warmth_report_only":0.0,"replies":[bad]},
            "gate":{"ref_nll_not_worse":False,"ok_replies_not_fewer":False,
                    "no_more_game_action_leaks":False},"chat_not_worse":False}


class CurrentPolicy(unittest.TestCase):
    def test_all_behavior_misses_measured_not_blocking(self):
        r,a=report_and_approval()
        self.assertTrue(technical_passed(r["technical_gate"]))
        self.assertTrue(round_report_passed(r))
        self.assertTrue(_gate_accepted(r))
        self.assertTrue(approval_matches_report(a,r,CANDIDATE,56944))
        d=decide(evaluation(),4.,report=r,approval=a,model_sha=CANDIDATE,step=56944)
        self.assertTrue(d["promote"])
        self.assertFalse(d["nll_within_tolerance"])
        self.assertEqual(d["candidate_action_leaks"],1)
        self.assertEqual(set(d["corrective_education"]),{"nll_within_tolerance","no_game_action_leaks","chat_not_worse_vs_14000"})
        self.assertEqual(len(r["corrective_education"]),len(BEHAVIOR_KEYS))

    def test_technical_failure_missing_nonfinite_and_tampered_proof_block(self):
        for key in TECHNICAL_KEYS:
            r,a=report_and_approval()
            r["technical_gate"].pop(key)
            self.assertFalse(round_report_passed(r),key)
            self.assertFalse(decide(evaluation(),4.,report=r,approval=a,model_sha=CANDIDATE,step=56944)["promote"])
        r,a=report_and_approval()
        r["technical_measurements"]["chat_a_after_nll"]=float("inf")
        self.assertFalse(round_report_passed(r))
        r,a=report_and_approval();r["chat_mix_heldout_screen"]["heldout_collisions_after"]=62
        self.assertFalse(round_report_passed(r))
        r,a=report_and_approval();r["chat_mix_heldout_screen"]["mix_sha256"]="1"*64
        self.assertFalse(round_report_passed(r))
        r,a=report_and_approval();r["rollback_required"]=True
        self.assertFalse(round_report_passed(r))
        r,a=report_and_approval();a["checkpoint_sha256"]="f"*64
        self.assertFalse(approval_matches_report(a,r,CANDIDATE,56944))
        r,a=report_and_approval();ev=evaluation();ev["candidate"]["action_leaks"]=0
        self.assertFalse(decide(ev,4.,report=r,approval=a,model_sha=CANDIDATE,step=56944)["promote"])

    def test_file_verification_and_recovery_never_promote(self):
        r,a=report_and_approval()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); ck=root/"accepted-checkpoint";ck.mkdir()
            (ck/"metadata.json").write_text(json.dumps({"checkpoint_sha256":CANDIDATE,
                "training_steps":56944,"parent_checkpoint_sha256":PARENT,"dataset_sha256":DATA,
                "canonical_lineage_root_sha256":CANONICAL_ROOT,"qbeast_id":"bb-deada969",
                "approved_cycle_count":121}))
            (ck/"model.safetensors").write_bytes(MODEL_BYTES)
            rep=root/"report.json";rep.write_text(json.dumps(r))
            ev=root/"chat-eval.json";ev.write_text(json.dumps(evaluation()))
            ap=root/"approval.json";ap.write_text(json.dumps(a))
            decision=decision_from_files({"checkpoint_sha256":PARENT},rep,ev,ck,ap)
            self.assertTrue(decision["promote"])
            self.assertEqual(decision["report_sha256"],hashlib.sha256(rep.read_bytes()).hexdigest())
            self.assertFalse(decision_from_files({"checkpoint_sha256":"3"*64},rep,ev,ck,ap)["promote"])
            self.assertFalse(decision_from_files({"checkpoint_sha256":PARENT},rep,ev,ck,ap,report_only=True)["promote"])
            (ck/"model.safetensors").write_bytes(b"tampered")
            self.assertFalse(decision_from_files({"checkpoint_sha256":PARENT},rep,ev,ck,ap)["promote"])

    def test_resume_behavior_worse_with_verified_receipt_but_not_tampered(self):
        rec={"tag":"zeref-006-cycle-121-"+CANDIDATE[:12],"cycle":121,"list_index":0,
             "checkpoint_sha256":CANDIDATE,"parent_checkpoint_sha256":PARENT,
             "metadata_parent_sha256":PARENT,"approval_checkpoint_sha256":CANDIDATE,
             "approval_parent_sha256":PARENT,"accepted":True,"gate_accepted":True,
             "tarball_sha256":"d"*64,"recorded_tarball_sha256":"d"*64,"model_sha256":CANDIDATE,
             "round_policy":MEASURE_2026_12_27,"technical_report_verified":True,
             "chat_a_nll":5.0,"chat_b_nll":6.0}
        self.assertEqual(select_training_parent([rec],PARENT,{"chat_a":3.,"chat_b":3.}),rec)
        rec["technical_report_verified"]=False
        self.assertIsNone(select_training_parent([rec],PARENT,{"chat_a":3.,"chat_b":3.}))

    def test_new_policy_pin_does_not_fall_back_to_old_behavior_predicate(self):
        r,a=report_and_approval()
        d=decide(evaluation(),4.,report=r,approval=a,model_sha=CANDIDATE,step=56944)
        d.update(report_sha256="d"*64,approval_sha256="e"*64,chat_eval_sha256="f"*64,
                 pin_checkpoint_sha256=PARENT,pin_measurement_verified=True)
        promo={"promotion_rule":MEASURE_2026_12_27,"promotion_decision":d,
               "candidate_sha256":CANDIDATE,"candidate_ref_nll":5.,"baseline_ref_nll":3.,
               "candidate_leaks":1,"chat_not_worse":False,"chat_eval_sha256":"f"*64,
               "release_asset_sha256":"0"*64,
               "rollback":{"checkpoint_sha256":PARENT,"training_steps":56624,
                   "previous_pin_sha256":"1"*64,"release_asset_sha256":"2"*64,
                   "release_tag":"zeref-006-cycle-120-"+PARENT[:12]}}
        self.assertTrue(current_pin_policy_passed(promo))
        self.assertTrue(_promotion_rule_passed(promo))
        bad=copy.deepcopy(promo);bad["chat_not_worse"]=True;bad["promotion_decision"]["technical_gate"]={}
        self.assertFalse(_promotion_rule_passed(bad))

    def test_direct_pin_helper_requires_actual_new_release_and_rolls_back(self):
        from scripts import zeref_promote_pin as p
        import io
        import tarfile
        r,a=report_and_approval();r["workflow_run_id"]="123"
        current={"schema":"rawrphos-public-pin-v1","model_id":"rawrphos-native",
                 "training_steps":56624,"checkpoint_sha256":PARENT,"gate_v2":{"historical":True},
                 "promotion":{"release_tag":"zeref-006-cycle-120-"+PARENT[:12],
                    "release_asset_sha256":"9"*64,"candidate_sha256":PARENT,
                    "baseline_sha256":"4"*64,"behavioral_measurements":{k:True for k in BEHAVIOR_KEYS},
                    "corrective_education":[],"ledger_accounting":{"S_lived":0,
                     "S_taught_lessons":0,"S_taught_self_study":0,"R_pin":56624}}}
        meta={"checkpoint_sha256":CANDIDATE,"training_steps":56944,
              "parent_checkpoint_sha256":PARENT,"dataset_sha256":DATA,
              "canonical_lineage_root_sha256":CANONICAL_ROOT,"qbeast_id":"bb-deada969",
              "approved_cycle_count":121}
        tag="zeref-006-cycle-121-"+CANDIDATE[:12]
        def make_tar(report):
            buf=io.BytesIO()
            with tarfile.open(fileobj=buf,mode="w:gz") as tar:
                files={"accepted-checkpoint/model.safetensors":MODEL_BYTES,
                       "accepted-checkpoint/metadata.json":json.dumps(meta).encode(),
                       "report.json":json.dumps(report).encode(),
                       "approval.json":json.dumps(a).encode(),
                       "chat-eval.json":json.dumps(evaluation()).encode()}
                for name,content in files.items():
                    info=tarfile.TarInfo(name);info.size=len(content);tar.addfile(info,io.BytesIO(content))
            raw=buf.getvalue();asset=hashlib.sha256(raw).hexdigest()
            return lambda url: (asset+"  "+tag+".tar.gz\n").encode() if url.endswith(".sha256") else raw
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);pin=root/p.PIN_REL;pin.parent.mkdir(parents=True)
            pin.write_text(json.dumps(current))
            for rel in p.BRAIN_RELS:
                f=root/rel;f.parent.mkdir(parents=True,exist_ok=True)
                f.write_text(f'export const RAWRPHOS_PUBLIC_PIN = Object.freeze({{ step: 56624, checkpoint_sha256: "{PARENT}" }});')
            from scripts.zeref_ledger_guard import DIALOGUE_REL,SELF_STUDY_REL,TALK_LESSONS_REL
            for path in (root/DIALOGUE_REL,root/SELF_STUDY_REL,root/TALK_LESSONS_REL):
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_text('{"label":"TAUGHT"}\n')
            before=pin.read_bytes()
            legacy=copy.deepcopy(r);legacy.pop("round_policy")
            with self.assertRaisesRegex(p.PromotePinError,"legacy report refused"):
                p.promote(tag,root,fetch=make_tar(legacy))
            self.assertEqual(before,pin.read_bytes())
            bad=copy.deepcopy(r);bad["technical_gate"]["rollback_verified"]=False
            with self.assertRaises(p.PromotePinError):
                p.promote(tag,root,fetch=make_tar(bad))
            self.assertEqual(before,pin.read_bytes())
            result=p.promote(tag,root,fetch=make_tar(r))
            self.assertEqual(result["checkpoint_sha256"],CANDIDATE)
            updated=json.loads(pin.read_bytes())
            self.assertTrue(current_pin_policy_passed(updated["promotion"]))
            self.assertEqual(updated["promotion"]["behavioral_measurements"],r["behavioral_gate"])
            self.assertEqual(updated["promotion"]["corrective_education"],r["corrective_education"])
            self.assertEqual(updated["promotion"]["rollback"]["checkpoint_sha256"],PARENT)
            self.assertEqual(updated["gate_v2"],current["gate_v2"])
            p.files_agree(root)
            updated["promotion"].pop("promotion_rule")
            updated["promotion"]["chat_not_worse"]=True
            pin.write_text(json.dumps(updated))
            # Cycle 121 was trained and promoted before this policy merged;
            # its existing legacy pin is grandfathered, cycle 122 is not.
            p.files_agree(root)
            updated["promotion"]["release_tag"]="zeref-006-cycle-122-"+CANDIDATE[:12]
            pin.write_text(json.dumps(updated))
            with self.assertRaisesRegex(p.PromotePinError,"post-cycle-121"):
                p.files_agree(root)
            from beastbox.rawrphos_local import _promotion_rule_passed
            self.assertFalse(_promotion_rule_passed(updated["promotion"]))


    def test_actual_educational_verifier_dependency_and_known_public_collision(self):
        from scripts.zeref_educational_screen import verify_mix_rows,load_oracle
        from beastbox.zeref_measurement_policy import chat_mix_screen_complete
        root=Path(__file__).resolve().parents[1]
        oracle=load_oracle(root/"evidence/zeref-self-study/heldout-hashes.json")
        self.assertGreaterEqual(oracle["oracle_hash_count"],5827)
        source=root/"evidence/zeref-knowledge-003/dialogue.jsonl"
        rows=[json.loads(line) for line in source.read_text().splitlines() if line.strip()]
        self.assertTrue(rows)
        with self.assertRaises(ValueError):
            verify_mix_rows(rows,oracle=oracle,gate_prompts=["synthetic gate prompt"])
        clean=[{"mode":"chat","source":"synthetic-contract","user":"Quasifirmament test sample 01942.",
                "assistant":"A synthetic test."}]
        receipt=verify_mix_rows(clean,oracle=oracle,gate_prompts=["synthetic gate prompt"])
        digest=hashlib.sha256(json.dumps(clean).encode()).hexdigest()
        receipt["mix_sha256"]=digest
        self.assertTrue(chat_mix_screen_complete(receipt,digest))
        with self.assertRaises(ValueError):
            verify_mix_rows([{"mode":"chat","source":"synthetic-contract","user":"Synthetic gate prompt!",
                              "assistant":"No."}],oracle=oracle,gate_prompts=["synthetic gate prompt"])
