"""Explicit preparation only: fetch exact published HF sidecar to local scratch."""
from __future__ import annotations
import argparse,hashlib,os,tempfile,urllib.request
from pathlib import Path
try:
    from beastbox.zeref_hf_loop46 import HF_REVISION,PARTS,load_hf_sidecar
except ModuleNotFoundError:
    from zeref_hf_loop46 import HF_REVISION,PARTS,load_hf_sidecar

def fetch(directory):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    root=f"https://huggingface.co/spaces/phera-ra/zeref-loop-chat/resolve/{HF_REVISION}/weights/"
    for name,n,digest in PARTS:
        path=directory/name
        if path.exists():
            with path.open("rb") as f:existing=f.read(n+1)
            if len(existing)!=n or hashlib.sha256(existing).hexdigest()!=digest:
                raise ValueError("Existing chunk failed verification; preserve it and choose new scratch")
            continue
        req=urllib.request.Request(root+name,headers={"User-Agent":"NavisWORLD-HF-loop46"})
        with urllib.request.urlopen(req,timeout=45) as response:data=response.read(n+1)
        if len(data)!=n or hashlib.sha256(data).hexdigest()!=digest:raise ValueError("HF chunk failed hash/length")
        fd,temp=tempfile.mkstemp(dir=directory,prefix=".hf-loop46-")
        try:
            with os.fdopen(fd,"wb") as f:f.write(data)
            # No overwriting an existing chunk; concurrent fetch can fail cleanly.
            os.link(temp,path)
        finally:os.unlink(temp)
    return load_hf_sidecar(directory)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("directory");a=p.parse_args();s=fetch(a.directory)
    print("Verified",len(s),"tensors at",HF_REVISION)
