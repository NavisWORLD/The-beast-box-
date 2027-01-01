import hashlib,json,unittest
from pathlib import Path
import torch
from scripts.zeref_chat_corpus import extra_slice,held,EXTRA
from scripts.zeref_teacher_instruction_binding_pack import validate,SOURCE,PACK,denied,rows,EXAMPLES
from scripts.zeref_educational_screen import _gate_hashes
from scripts.zeref_served_shape import encode_chat_row,apply_served_shape
from scripts.zeref_training_recipe import row_fresh_weight
from scripts.zeref_lesson_dose import link
from scripts.zeref_sensory_education import mask_concept_conditions
ROOT=Path(__file__).resolve().parents[1]
class TeacherInstructionBindingPack(unittest.TestCase):
 def test_admission_shape_binding_and_dose(self):
  raw=validate(ROOT,held);self.assertEqual(len(raw),24)
  path=PACK+"/dialogue.jsonl";self.assertIn((path,.02,1),EXTRA)
  admitted=extra_slice(path,.02,1,2788,held);self.assertEqual(len(admitted),24)
  for a,b in zip(raw,admitted):
   self.assertEqual(a["messages"],b["messages"]);self.assertEqual(a["assistant"],b["assistant"])
   self.assertEqual(b["admission_sha256"],hashlib.sha256(json.dumps(a,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest())
   entry={};link(b,entry);self.assertEqual(entry["lesson_id"],b["admission_sha256"]);self.assertEqual(row_fresh_weight(b,20),3.)
   self.assertFalse(a["measurement_claim"])
  for i in range(0,12,2):
   a,b=admitted[i:i+2];self.assertNotEqual(a["user"],b["user"]);self.assertEqual(a["messages"][0],b["messages"][0]);self.assertNotEqual(a["assistant"],b["assistant"])
  for i in range(12,18,2):
   a,b=admitted[i:i+2];self.assertEqual(a["user"],b["user"]);self.assertNotEqual(a["messages"][0],b["messages"][0]);self.assertNotEqual(a["assistant"],b["assistant"])
  x=torch.ones((2,62));y,mask,count=mask_concept_conditions([admitted[0],{"source":"other"}],x,[False,False],source=SOURCE)
  self.assertEqual(count,1);self.assertEqual(mask,[True,False]);self.assertTrue(torch.equal(y[0],torch.zeros(62)) and torch.equal(y[1],x[1]));self.assertTrue(torch.equal(x,torch.ones((2,62))))
 def test_no_truncation_and_heldout(self):
  def encode(text,add_bos=False,add_eos=False):return ([1] if add_bos else [])+[ord(c)+3 for c in text]+([2] if add_eos else [])
  rr=rows()
  for r in rr:
   e=encode_chat_row(encode,r,limit=900);self.assertIsNotNone(e);self.assertEqual(e["messages"],r["messages"]);self.assertEqual(e["source"],SOURCE)
   self.assertIsNone(encode_chat_row(encode,r,limit=8))
  self.assertTrue(set(denied()["hashes"])<=_gate_hashes(held))
  import copy
  before=copy.deepcopy(rr);apply_served_shape(rr,set(),{"state_bank":[]},encode);self.assertEqual(rr,before)
if __name__=="__main__":unittest.main()

