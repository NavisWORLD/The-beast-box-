"""An exact, owner-requested width-only round in the existing 006 lineage."""
import argparse, hashlib, json, math
from pathlib import Path

def plan(request,meta,config,pin,model_sha):
    if request.get("schema")!="zeref-one-shot-width/v1" or request.get("authorized_by")!="Cory Shane Davis":
        raise ValueError("invalid growth request provenance")
    sha=request["parent_checkpoint_sha256"]
    if not (sha==model_sha==meta["checkpoint_sha256"]==pin["checkpoint_sha256"]):
        raise ValueError("planned parent is no longer current; no duplicate growth")
    if meta["approved_cycle_count"]!=request["parent_cycle"] or meta["training_steps"]!=request["parent_step"]:
        raise ValueError("wrong parent cycle or step")
    if (config["n_layers"],config["d_model"],config["vocab_size"],config["body_dim"] if "body_dim" in config else 42,config["cond_extra_dim"],config["hebbian_dim"])!=(46,256,4096,42,8,32) or not (config["hebbian"] and config["cond54_direct"] and config["state_mode"]=="tri"):
        raise ValueError("wrong CST house")
    old=config.get("ffn_hidden") or int(config["d_model"]*((1+math.sqrt(5))/2))
    before=meta["parameter_count"];target=request["target_parameters"];step=config["n_layers"]*(2*config["d_model"]+1)
    extra=round((target-before)/step)
    if before!=request["parent_parameters"] or old!=request["parent_ffn_hidden"] or extra!=request["add_hidden"] or extra<=0:
        raise ValueError("growth parameter count or existing width disagrees")
    after=before+step*extra
    if after!=request["expected_parameters"] or abs(after-target)>target*.01:
        raise ValueError("width misses requested parameter budget")
    return {"add_hidden":extra,"ffn_hidden":old+extra,"parent_parameters":before,"expected_parameters":after,"parent_checkpoint_sha256":sha,"parent_cycle":meta["approved_cycle_count"],"parent_step":meta["training_steps"],"width_only":True}

def main():
    a=argparse.ArgumentParser();a.add_argument("--request",type=Path,required=True);a.add_argument("--parent",type=Path,required=True);a.add_argument("--pin",type=Path,required=True);a.add_argument("--github-output",type=Path,required=True);v=a.parse_args()
    read=lambda p:json.loads(p.read_text())
    sha=hashlib.file_digest((v.parent/"model.safetensors").open("rb"),"sha256").hexdigest()
    r=plan(read(v.request),read(v.parent/"metadata.json"),read(v.parent/"config.json"),read(v.pin),sha)
    with v.github_output.open("a") as f:f.write("add_hidden="+str(r["add_hidden"])+"\n")
    print("ZEREF_VERIFIED_ONE_SHOT_WIDTH="+json.dumps(r,sort_keys=True))
if __name__=="__main__":main()
