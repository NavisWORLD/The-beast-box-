"""Immutable C131 topological partitions for bounded sequential execution. Shadow only."""
import argparse,hashlib,pathlib,json,gc
import onnx
from onnx import helper,AttributeProto
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--root',type=pathlib.Path,required=True)
parser.add_argument('--storage',choices=('fp32','fp16-latecast'),default='fp32')
a=parser.parse_args();p=a.root
def digest(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  while block:=f.read(1024*1024):h.update(block)
 return h.hexdigest()
expected={'fp32':'b5895dfe48b1eb54951bab883771b6d01482adf2ced5db73a68794426ec80d57','fp16-latecast':'191a9b71591c8d3b218b6c99610b9401a73ed473f28930c24303cefc44d12252'}[a.storage]
assert digest(p/'full.onnx')==expected
m=onnx.load(p/'full.onnx')
g=onnx.shape_inference.infer_shapes(m,strict_mode=False).graph
types={v.name:v for v in [*g.value_info,*g.input,*g.output]};init={v.name:v for v in g.initializer}
def deps(node):
 refs=set(x for x in node.input if x)
 for attr in node.attribute:
  gs=[attr.g] if attr.type==AttributeProto.GRAPH else list(attr.graphs) if attr.type==AttributeProto.GRAPHS else []
  for sub in gs:
   local={i.name for i in [*sub.input,*sub.initializer]}|{x for n in sub.node for x in n.output if x}
   needs={x for n in sub.node for x in deps(n)}|{v.name for v in sub.output}
   refs|=needs-local
 return refs
outnames={v.name for v in g.output};groups=[list(g.node[a:b]) for a,b in zip([0,2000,4000,6000],[2000,4000,6000,len(g.node)])]
# WASM JS session boundary accepts tensors, not ONNX sequence values.
# This source has one independent empty sequence used only by the final Loop.
# Move only that pure constant creator to the consuming final stage.
for n in list(groups[0]):
 if n.op_type=='SequenceEmpty':
  assert not deps(n) and all(not(set(n.output)&{x for q in group for x in deps(q)}) for group in groups[:-1])
  groups[0].remove(n);groups[-1].insert(0,n)
outdir=p/'segments';outdir.mkdir(exist_ok=True);rows=[]
for index,nodes in enumerate(groups):
 produced={x for n in nodes for x in n.output if x}
 allneed={x for n in nodes for x in deps(n)}
 external=allneed-produced
 future={x for later in groups[index+1:] for n in later for x in deps(n)}|outnames
 inputs=sorted(external-set(init));outputs=sorted(produced&future)
 assert all(x in types and types[x].type.HasField('tensor_type') for x in inputs+outputs),(index,set(inputs+outputs)-types.keys())
 selected=[init[x] for x in sorted(external&init.keys())]
 graph=helper.make_graph(nodes,'cst-part-'+str(index),[types[x] for x in inputs],[types[x] for x in outputs],initializer=selected)
 part=helper.make_model(graph,opset_imports=m.opset_import,ir_version=m.ir_version,producer_name="CST bounded stage shadow")
 onnx.checker.check_model(part)
 path=outdir/f'stage{index}.onnx';onnx.save(part,path)
 row={'name':path.name,'bytes':path.stat().st_size,'sha256':digest(path),'inputs':inputs,'outputs':outputs,'init_bytes':sum(len(v.raw_data) for v in selected),'nodes':len(nodes)}
 rows.append(row);print({k:v for k,v in row.items() if k not in ('inputs','outputs')},'boundary',len(inputs),len(outputs),flush=True)
assert sum(r['nodes'] for r in rows)==len(g.node)
(outdir/'receipt.json').write_text(json.dumps(rows,indent=2)+'\n')
del m,g,types,init,groups,graph,part,selected,nodes;gc.collect()
