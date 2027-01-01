import datetime as dt,unittest
from copy import deepcopy
from scripts.zeref_learning_resume_request import validate
class ResumeRequest(unittest.TestCase):
 def test_guard(self):
  now=dt.datetime(2027,1,1,4,10,tzinfo=dt.timezone.utc)
  request={"schema":"zeref-006-overdue-resume-request/v1","mode":"normal-006-no-growth","parent_step":60784,"parent_sha256":"f7fac5cecba6506da70309f9b5140f1cd4e3b08a7325f87aa83705b7c4c2cfba","last_normal_run_id":53029337352,"issued_at":"2027-01-01T04:03:00Z","expires_at":"2027-01-02T04:03:00Z","growth":{"width":0,"vocab":0,"body":0},"purpose":"Owner requests continued native learning. Scheduled 00:17 UTC round overdue; one existing serialized CPU-only 006 restart, only if no newer normal round and same pin."}
  pin={"training_steps":60784,"checkpoint_sha256":request["parent_sha256"]}
  prior={"id":53029337352,"status":"completed","conclusion":"success","event":"schedule","created_at":"2026-12-31T19:57:59Z"}
  inventory={"workflow_runs":[prior]}
  self.assertEqual(validate(request,pin,inventory,53090000000,now)["status"],"PASS")
  for newer in [{"id":53029999999,"event":"schedule","status":"queued"},{"id":53029999999,"event":"schedule","status":"completed","conclusion":"success"}]:
   with self.assertRaises(ValueError):validate(request,pin,{"workflow_runs":[prior,newer]},53090000000,now)
  with self.assertRaises(ValueError):validate(request,{**pin,"training_steps":61104},inventory,53090000000,now)
  with self.assertRaises(ValueError):validate({**request,"growth":{"width":1,"vocab":0,"body":0}},pin,inventory,53090000000,now)
  with self.assertRaises(ValueError):validate(request,pin,inventory,53090000000,dt.datetime(2027,1,3,tzinfo=dt.timezone.utc))
if __name__=="__main__":unittest.main()
