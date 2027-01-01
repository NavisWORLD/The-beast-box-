"""Guard an explicitly reviewed one-shot overdue 006 restart.
No alternate training, model growth, pin mutation or provider jobs."""
import datetime as dt
import json
import sys
SCHEMA="zeref-006-overdue-resume-request/v1"
def timestamp(value):
 if not isinstance(value,str):raise ValueError("missing timestamp")
 return dt.datetime.fromisoformat(value.replace("Z","+00:00"))
def validate(request,pin,runs,current_id,now=None):
 now=now or dt.datetime.now(dt.timezone.utc)
 if request.get("schema")!=SCHEMA or request.get("mode")!="normal-006-no-growth" or request.get("growth")!={"width":0,"vocab":0,"body":0}:raise ValueError("not a normal restart")
 if request.get("parent_step")!=pin.get("training_steps") or request.get("parent_sha256")!=pin.get("checkpoint_sha256"):raise ValueError("reviewed parent pin moved")
 if not timestamp(request.get("issued_at"))<=now<=timestamp(request.get("expires_at")):raise ValueError("restart request expired or future")
 previous=request.get("last_normal_run_id")
 if not isinstance(previous,int) or not isinstance(current_id,int) or current_id<=previous:raise ValueError("unverified prior run")
 normal=[r for r in runs.get("workflow_runs",[]) if r.get("event") in ("schedule","workflow_dispatch","push") and r.get("id")!=current_id]
 if not normal:raise ValueError("normal run inventory unavailable")
 if any(not isinstance(r.get("id"),int) or r.get("id")>previous or r.get("status")!="completed" for r in normal):raise ValueError("another normal round started or is pending; no duplicate")
 prior=next((r for r in normal if r.get("id")==previous),None)
 if not prior or prior.get("status")!="completed" or prior.get("conclusion")!="success":raise ValueError("previous normal round not verified")
 if (now-timestamp(prior.get("created_at"))).total_seconds()<6*3600:raise ValueError("normal round is not overdue")
 return {"status":"PASS","mode":request["mode"],"parent_step":request["parent_step"],"parent_sha256":request["parent_sha256"],"last_normal_run_id":previous,"current_run_id":current_id,"growth":request["growth"],"duplicate_round":False}
if __name__=="__main__":
 r,p,w=[json.load(open(path,encoding="utf-8")) for path in sys.argv[1:4]]
 print("ZEREF_006_OVERDUE_RESUME="+json.dumps(validate(r,p,w,int(sys.argv[4])),sort_keys=True))
