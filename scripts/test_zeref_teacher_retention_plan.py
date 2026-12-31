from zeref_teacher_retention_plan import make_retention_plan

class Tokenizer:
    vocab_size=512
    def decode(self,ids):
        n=ids[0];return " aaa"+chr(97+(n//26)%26)+chr(97+n%26)
    def encode(self,w):
        return [next(i for i in range(4,512) if self.decode([i])==w)]
src=[dict(user=f"source question {i}",assistant=f"source answer {i}") for i in range(96)]
p=make_retention_plan(73141,Tokenizer(),src,[4,5,6]);assert p==make_retention_plan(73141,Tokenizer(),src,[4,5,6])
old=p["panels"]["old"]["items"];new=p["panels"]["new"]["items"]
assert len(old)==len(new)==16 and len({r["token"] for r in old+new})==32 and not {4,5,6}&{r["token"] for r in old+new}
assert all(not r["taught"] for r in old[8:]+new[8:])
assert len(p["acquisition"])==128 and len(p["interference"])==320
assert all(len(x["old"])==4 and all(j<8 for j,f in x["old"]) for x in p["acquisition"])
assert all(len(x["new"])==4 and len(x["replay"])==2 and all(j<8 for j,f in x["new"]+x["replay"]) for x in p["interference"])
print("disjoint retention panel passed")
