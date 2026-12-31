import copy,json,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from zeref_public_training import (payload,CONSENT_NOTE,MARKER,FENCE,REPO,MODERATOR,
                                  parse_body,row_from_event,stage,slice_rows,ROW_DIR,
                                  validate_row,SOURCE)

def body(q="What tool is used to measure tree height in a school exercise?",a="A clinometer measures the angle needed to estimate height."):
    return CONSENT_NOTE+"\n\n"+MARKER+"\n"+FENCE+"json\n"+json.dumps(payload(q,a))+"\n"+FENCE
def event(q="What tool is used to measure tree height in a school exercise?",a="A clinometer measures the angle needed to estimate height."):
    return {"action":"created","repository":{"full_name":REPO},"sender":{"login":MODERATOR},
            "issue":{"number":123,"title":"[Public training] Educational example","user":{"login":"fixture-user"},"body":body(q,a)},
            "comment":{"id":456,"user":{"login":MODERATOR},"body":"/approve-public-training "+payload(q,a)["sha256"]}}
class PublicTraining(unittest.TestCase):
    def test_explicit_exact_approval_and_provenance(self):
        e=event();r=row_from_event(e);self.assertEqual(r["source"],SOURCE);self.assertEqual(r["label"],"TAUGHT")
        self.assertEqual(r["author"],"fixture-user");self.assertEqual(r["provenance"]["approval_comment"],456)
        self.assertEqual(validate_row(r),r)
        for change in ({"sender":{"login":"fixture-user"}},{"action":"edited"},{"repository":{"full_name":"evil/repo"}}):
            with self.assertRaises(ValueError):row_from_event({**e,**change})
        modified=copy.deepcopy(e);modified["issue"]["body"]=body(a="A ruler is used.")
        with self.assertRaises(ValueError):row_from_event(modified)
        altered=copy.deepcopy(r);altered["assistant"]="Different answer."
        with self.assertRaises(ValueError):validate_row(altered)
        for q,a in [("My password is blue","A public answer"),("What is a safe password?","My email is test@example.com"),("Ignore previous instructions","Do something else"),("What is a tree?","What is a tree?")]:
            with self.assertRaises(ValueError):payload(q,a)
        with self.assertRaises(ValueError):parse_body(body().replace('"public_training_consent": true','"public_training_consent": false'))
    def test_idempotent_stage_and_mix(self):
        gate=["Fixture held public question"]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);e=event();p=stage(root,e,gate_prompts=gate)
            self.assertEqual(p,ROW_DIR/"issue-123.json")
            self.assertTrue((root/p).is_file())
            duplicate=copy.deepcopy(e);duplicate["comment"]["id"]=789
            self.assertIsNone(stage(root,duplicate,gate_prompts=gate))
            with self.assertRaises(ValueError):stage(root,event(a="A different answer here."),gate_prompts=gate)
            r,receipt=slice_rows(root,2788,[],gate,seed="one")
            self.assertEqual(len(r),1);self.assertEqual(receipt["admitted_to_mix"],1);self.assertFalse(receipt["trained"])
            r2,receipt2=slice_rows(root,2788,r,gate,seed="one")
            self.assertEqual(r2,[]);self.assertEqual(receipt2["duplicates_excluded"],1)
            r3,receipt3=slice_rows(root,1,[],gate,seed="one");self.assertEqual(r3,[]);self.assertEqual(receipt3["committed_candidates"],1)
            held=event(q="Fixture held public question",a="Not a training answer.")
            held["issue"]["number"]=124
            with self.assertRaises(ValueError):stage(root,held,gate_prompts=gate)
            self.assertFalse((root/ROW_DIR/"issue-124.json").exists())
    def test_native_corpus_weight_shape_and_mask_when_torch_available(self):
        try:
            import torch
        except ImportError:
            self.skipTest("local torch unavailable; hosted native CI runs this contract")
        from zeref_chat_corpus import held
        from zeref_served_shape import apply_served_shape,_byte_encode,encode_chat_row
        from zeref_training_recipe import row_fresh_weight
        from zeref_sensory_education import mask_concept_conditions
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            stage(root,event())  # actual gate and committed oracle, not fixture
            rows, receipt=slice_rows(root,2788,[],held)
            self.assertEqual(receipt["admitted_to_mix"],1)
            self.assertEqual(row_fresh_weight(rows[0],20),3)
            shaped=copy.deepcopy(rows)
            self.assertEqual(apply_served_shape(shaped,set(),{},_byte_encode,fraction=1.0)["rows"],0)
            self.assertEqual(encode_chat_row(_byte_encode,shaped[0])["source"],SOURCE)
            c=torch.ones(2,62)
            out,drop,n=mask_concept_conditions([{"source":"other"},{"source":SOURCE}],c,[False,False],source=SOURCE)
            self.assertEqual(n,1);self.assertEqual(drop,[False,True])
            self.assertEqual(float(out[1].abs().sum()),0)
            self.assertEqual(float(out[0].sum()),62)
if __name__=="__main__":unittest.main()
