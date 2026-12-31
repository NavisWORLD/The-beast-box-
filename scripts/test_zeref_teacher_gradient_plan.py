from zeref_teacher_gradient_plan import make_plan

class Tokenizer:
    vocab_size=256
    def decode(self,ids):
        n=ids[0];return " aaa"+chr(97+(n//26)%26)+chr(97+n%26)
    def encode(self,w):
        return [next(i for i in range(4,256) if self.decode([i])==w)]
src=[dict(user=f"source question {i}",assistant=f"source answer {i}") for i in range(96)]
p=make_plan(73103,Tokenizer(),src);q=make_plan(73103,Tokenizer(),src)
assert p==q and len(p['items'])==16 and len(p['schedule'])==128 and len(p['wash'])==64
assert all(j<8 and f in (0,1) for row in p['schedule'] for j,f in row['items'])
assert set(p['anchor_ids'][:16]).isdisjoint(p['anchor_ids'][16:])
assert all(set(row['anchors'])<=set(p['anchor_ids'][:16]) for row in p['schedule'])
assert all(set(row)<=set(p['anchor_ids'][16:]) for row in p['wash'])
assert all(not item['taught'] for item in p['items'][8:])
print("plan audit passed")
