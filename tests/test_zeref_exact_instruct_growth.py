import copy,json,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import torch
from zeref_growth_request import plan
from zeref_native_instruct_pack import SOURCE,PATH,validate,rows
from zeref_educational_screen import verify_mix_rows,prompt_hash,_gate_hashes
from zeref_served_shape import encode_chat_row,_byte_encode,apply_served_shape
from zeref_training_recipe import row_fresh_weight
from zeref_sensory_education import mask_concept_conditions

class ExactInstructGrowth(unittest.TestCase):
    def test_growth_guard(self):
        r=json.loads((ROOT/"evidence/zeref-native-scale50-c130/growth-request.json").read_text())
        sha=r["parent_checkpoint_sha256"]
        m={"checkpoint_sha256":sha,"approved_cycle_count":130,"training_steps":59824,"parameter_count":23635866}
        c={"n_layers":46,"d_model":256,"vocab_size":4096,"body_dim":42,"cond_extra_dim":8,"hebbian_dim":32,"hebbian":True,"cond54_direct":True,"state_mode":"tri"}
        pin={"checkpoint_sha256":sha}
        self.assertEqual(plan(r,m,c,pin,sha)["add_hidden"],1117)
        for bad in ({**c,"n_layers":48},{**c,"ffn_hidden":1531}):
            with self.assertRaises(ValueError):plan(r,m,bad,pin,sha)
        with self.assertRaises(ValueError):plan(r,m,c,{"checkpoint_sha256":"f"*64},sha)
        with self.assertRaises(ValueError):plan(r,{**m,"parameter_count":49994832},c,pin,sha)
        with self.assertRaises(ValueError):plan(r,m,c,pin,"0"*64)
    def test_workflow_growth_event_is_bounded(self):
        w=(ROOT/".github/workflows/zeref-continuous-learning-006.yml").read_text()
        self.assertIn("paths: ['evidence/zeref-native-scale50-c130/growth-request.json', 'evidence/zeref-learning-resume-c133/request.json']",w)
        self.assertIn("Guard one reviewed overdue learning restart",w)
        self.assertIn("scripts/zeref_learning_resume_request.py",w)
        self.assertIn('echo "add_hidden=0" >> "$GITHUB_OUTPUT"',w)
        self.assertIn("if: github.event_name == 'push'",w)
        self.assertIn('test -n "$ZEREF_VERIFIED_REQUEST_WIDTH"',w)
        self.assertIn('export ZEREF_GROW_WIDTH="$ZEREF_VERIFIED_REQUEST_WIDTH"',w)
        self.assertIn('export ZEREF_GROW_LAYERS=0',w)
        self.assertIn("ZEREF_GROW_WIDTH: ${{ inputs.grow_width || '0' }}",w)
    def test_exact_rows_survive_existing_admission(self):
        from zeref_chat_corpus import extra_slice,held
        actual=validate(ROOT);self.assertEqual(len(actual),48)
        admitted=extra_slice(PATH,.02,1,2788,held)
        self.assertEqual(len(admitted),48)
        self.assertEqual({(r["user"],r["assistant"]) for r in admitted},{(r["user"],r["assistant"]) for r in actual})
        self.assertTrue(all(r["admission_sha256"] and row_fresh_weight(r,20)==3 for r in admitted))
        self.assertEqual(verify_mix_rows(admitted,gate_prompts=held)["excluded_rows"],0)
        deny=json.loads((ROOT/Path(PATH).with_name("heldout-hashes.json")).read_text())
        self.assertTrue(set(deny["hashes"])<=_gate_hashes(held))
        self.assertFalse(set(deny["hashes"])&{prompt_hash(r["user"]) for r in admitted})
        shaped=copy.deepcopy(admitted)
        info=apply_served_shape(shaped,set(),{},_byte_encode,fraction=1.0)
        self.assertEqual(info["rows"],0)
        for r in shaped:
            e=encode_chat_row(_byte_encode,r)
            self.assertIsNotNone(e)
            self.assertEqual(e["source"],SOURCE)
            self.assertFalse(e["served_shape"])
            self.assertEqual([t for t in e["target"] if t!=-100],_byte_encode(" "+r["assistant"],add_eos=True))
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"example.jsonl"
            p.write_text(json.dumps({"user":"Explain the imaginary Rinfel box.","assistant":"Tiny","source":"test-only","mode":"chat"})+"\n")
            self.assertEqual(extra_slice(str(p),.02,1,2788,held),[])
    def test_creative_rows_survive_existing_admission(self):
        from zeref_chat_corpus import extra_slice,held
        from zeref_instruction_practice import SOURCE as creative, PACK, validate as validate_creative
        actual=validate_creative(ROOT)
        admitted=extra_slice(PACK+"/dialogue.jsonl",.01,1,2788,held)
        self.assertEqual(len(admitted),8)
        self.assertEqual({(r["user"],r["assistant"]) for r in admitted},{(r["user"],r["assistant"]) for r in actual})
        self.assertTrue(all(r["admission_sha256"] and row_fresh_weight(r,20)==3 for r in admitted))
        self.assertEqual(verify_mix_rows(admitted,gate_prompts=held)["excluded_rows"],0)
        self.assertIn(prompt_hash("Tell me a joke"),_gate_hashes(held))
        shaped=copy.deepcopy(admitted)
        self.assertEqual(apply_served_shape(shaped,set(),{},_byte_encode,fraction=1.0)["rows"],0)
        for r in shaped:
            e=encode_chat_row(_byte_encode,r)
            self.assertIsNotNone(e)
            self.assertEqual(e["source"],creative)
            self.assertEqual([t for t in e["target"] if t!=-100],_byte_encode(" "+r["assistant"],add_eos=True))
        cond=torch.ones(2,62)
        out,drop,n=mask_concept_conditions([{"source":"other"},{"source":creative}],cond,[False]*2,source=creative)
        self.assertEqual(n,1);self.assertEqual(drop,[False,True])
        self.assertEqual(float(out[1].abs().sum()),0)
        self.assertTrue(torch.equal(out[0],cond[0]))
    def test_absent_condition(self):
        x=torch.ones(3,62);out,drop,n=mask_concept_conditions([{"source":"other"},{"source":SOURCE},{"source":"zeref-sensory-education-001"}],x,[False]*3,source=SOURCE)
        self.assertEqual(n,1);self.assertEqual(drop,[False,True,False])
        self.assertTrue(torch.equal(out[0],x[0]));self.assertTrue(torch.equal(out[2],x[2]));self.assertEqual(float(out[1].abs().sum()),0)
        with self.assertRaises(ValueError):mask_concept_conditions([{"source":SOURCE,"recorded_cond62":[0]*62}],torch.ones(1,62),[False],source=SOURCE)
if __name__=="__main__":unittest.main()
